"""The broker only lets the six components in, and each one only its own topics (airq.iot.auth).

Runs on both brokers (Mosquitto with password and ACL files, amqtt with the role plugins)."""

from __future__ import annotations

import os
import socket
import threading
import time

import pytest

from airq.iot import auth
from airq.iot.broker import broker_reachable, mosquitto_path, probe_broker, start_broker
from airq.iot.mqtt_client import ConnectError, connect_blocking, disconnect, make_client

pytestmark = pytest.mark.broker


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


SECRETS: dict[int, str] = {}  # broker port -> the secret it was started with


@pytest.fixture(scope="module", params=["amqtt", "mosquitto"])
def secured(request):
    kind = request.param
    if kind == "mosquitto" and not mosquitto_path():
        pytest.skip("Mosquitto is not installed")
    saved = {k: os.environ.get(k) for k in (auth.SECRET_ENV, auth.ANONYMOUS_ENV)}
    os.environ.pop(auth.ANONYMOUS_ENV, None)
    os.environ[auth.SECRET_ENV] = "test-secret-" + kind  # pragma: allowlist secret
    port = _free_port()
    proc = start_broker("127.0.0.1", port, kind)
    try:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and not broker_reachable("127.0.0.1", port):
            time.sleep(0.2)
        if not broker_reachable("127.0.0.1", port):
            pytest.skip(f"{kind} broker did not become reachable")
        time.sleep(0.5)
        SECRETS[port] = os.environ[auth.SECRET_ENV]
        yield "127.0.0.1", port
    finally:
        proc.kill()
        proc.wait(timeout=10)
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


@pytest.fixture(autouse=True)
def _login(secured, _keep_run_secrets_out_of_other_tests, monkeypatch):
    """The suite-wide fixture clears the secret before every test; give this module's tests the
    secret of the broker they run against (the clients derive their logins from it)."""
    monkeypatch.setenv(auth.SECRET_ENV, SECRETS[secured[1]])


class Listener:
    """A client of a given role that records what it receives on its subscriptions."""

    def __init__(self, hostport, role: str, filters: list[str]):
        self.got: list[tuple[str, bytes]] = []
        self.client = make_client(f"t-{role}-{id(self)}", role=role)
        self.client.on_message = lambda _c, _u, m: self.got.append((m.topic, m.payload))
        acked = threading.Event()
        self.client.on_subscribe = lambda *_a, **_k: acked.set()
        connect_blocking(self.client, *hostport)
        for f in filters:
            acked.clear()
            self.client.subscribe(f, qos=1)
            assert acked.wait(5), f"no SUBACK for {f}"

    def topics(self) -> list[str]:
        return [t for t, _ in self.got]

    def close(self) -> None:
        disconnect(self.client)


def publish(hostport, role: str, topic: str, payload: bytes = b"x") -> None:
    client = make_client(f"p-{role}-{time.monotonic_ns()}", role=role)
    connect_blocking(client, *hostport)
    client.publish(topic, payload, qos=1).wait_for_publish(5)
    time.sleep(0.2)
    disconnect(client)


def wait_for(cond, seconds: float = 3.0) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.05)
    return False


# --- who gets in ---------------------------------------------------------------------------------
def test_probe_recognises_our_secured_broker(secured):
    assert probe_broker(*secured) == "ours"


def test_anonymous_client_is_refused(secured):
    client = make_client("anon-1")  # no role: no login
    with pytest.raises(ConnectError):
        connect_blocking(client, *secured, timeout_s=5)


def test_unknown_user_and_wrong_password_are_refused(secured):
    for user, password in (("admin", "admin"), ("edge", "wrong"), ("control", "")):
        client = make_client(f"bad-{user}")
        client.username_pw_set(user, password)
        with pytest.raises(ConnectError):
            connect_blocking(client, *secured, timeout_s=5)


def test_a_login_from_another_run_is_refused(secured, monkeypatch):
    monkeypatch.setenv(auth.SECRET_ENV, "some-other-run")
    client = make_client("other-run", role="control")
    with pytest.raises(ConnectError):
        connect_blocking(client, *secured, timeout_s=5)
    assert probe_broker(*secured) == "foreign"


# --- what each role may do -----------------------------------------------------------------------
def test_the_normal_data_and_command_flow_works(secured):
    edge_in = Listener(secured, "edge", ["airq/raw/+/telemetry", "airq/cmd/edge"])
    ingest = Listener(secured, "ingest", ["airq/edge/+/telemetry", "airq/cmd/+", "airq/cmd/ack/+"])
    device = Listener(secured, "device", ["airq/cmd/+"])
    try:
        publish(secured, "device", "airq/raw/Dongsi/telemetry")
        assert wait_for(lambda: "airq/raw/Dongsi/telemetry" in edge_in.topics())
        publish(secured, "edge", "airq/edge/Dongsi/telemetry")
        assert wait_for(lambda: "airq/edge/Dongsi/telemetry" in ingest.topics())
        publish(secured, "control", "airq/cmd/Dongsi")
        assert wait_for(lambda: "airq/cmd/Dongsi" in device.topics())
        assert wait_for(lambda: "airq/cmd/Dongsi" in ingest.topics())
        publish(secured, "device", "airq/cmd/ack/Dongsi")
        assert wait_for(lambda: "airq/cmd/ack/Dongsi" in ingest.topics())
    finally:
        for c in (edge_in, ingest, device):
            c.close()


def test_a_device_cannot_send_commands_or_fake_edge_data(secured):
    ingest = Listener(secured, "ingest", ["airq/cmd/+", "airq/edge/+/telemetry", "airq/edge/stats"])
    try:
        publish(secured, "device", "airq/cmd/fleet")
        publish(secured, "device", "airq/cmd/Dongsi")
        publish(secured, "device", "airq/edge/Dongsi/telemetry")
        publish(secured, "device", "airq/edge/stats")
        time.sleep(1.0)
        assert ingest.got == []
    finally:
        ingest.close()


def test_only_the_predictor_can_publish_warnings(secured):
    watcher = Listener(secured, "ingest", ["airq/+/status"])  # ingest may not read warnings
    pred_view = Listener(secured, "predictor", ["airq/+/status"])
    try:
        publish(secured, "ingest", "airq/warnings/Dongsi")
        publish(secured, "edge", "airq/warnings/Dongsi")
        publish(secured, "device", "airq/warnings/Dongsi")
        time.sleep(1.0)
        assert watcher.got == [] and pred_view.got == []
    finally:
        watcher.close()
        pred_view.close()


def test_a_component_cannot_listen_outside_its_role(secured):
    """A device that subscribes to everything still receives only what its role may read."""
    spy = Listener(secured, "device", ["airq/#", "airq/edge/+/telemetry", "airq/raw/+/telemetry"])
    try:
        publish(secured, "edge", "airq/edge/Dongsi/telemetry")
        publish(secured, "device", "airq/raw/Dongsi/telemetry")
        publish(secured, "control", "airq/cmd/fleet")  # this one a device may read
        wait_for(lambda: "airq/cmd/fleet" in spy.topics())
        time.sleep(0.5)
        assert "airq/edge/Dongsi/telemetry" not in spy.topics()
        assert "airq/raw/Dongsi/telemetry" not in spy.topics()
    finally:
        spy.close()


def test_the_last_will_of_a_device_is_delivered(secured):
    """A device's `offline` last will uses its status topic, which the device role may write."""
    watcher = Listener(secured, "predictor", ["airq/+/status"])
    try:
        client = make_client(
            "dev-will", lwt=("airq/Dongsi/status", "offline", 1, False), role="device"
        )
        connect_blocking(client, *secured)
        client.loop_stop()
        client._sock.close()  # the connection dies without a DISCONNECT: the broker sends the will
        assert wait_for(lambda: ("airq/Dongsi/status", b"offline") in watcher.got, 6.0)
    finally:
        watcher.close()
