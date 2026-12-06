"""Findings of the security audit (2026-12-06), each one reproduced first and now kept fixed.

Every case below was an attack against a live copy of the demo: one MQTT or API message that
stopped the data ingestion, hijacked the dashboard or blanked a page.
"""

import json
import threading
import tomllib
import zipfile
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from airq.dashboard import data as dash
from airq.data import download
from airq.edge.gateway import MAX_STATIONS, EdgeGateway
from airq.edge.quality import QualityParams
from airq.iot import broker
from airq.iot.mqtt_client import guarded
from airq.iot.schemas import (
    MAX_DURATION_H,
    Ack,
    Command,
    FleetControl,
    NetControl,
    Telemetry,
    parse_command,
)
from airq.pipelines import release
from airq.server import api, control_api, db
from airq.server.control import Controller
from airq.server.ingest import Ingest

REPO = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 12, 6, 12, 0, 0).isoformat()


def tele(**kw):
    d = {"device_id": "dongsi-01", "station": "Dongsi", "seq": 1, "ts": "2017-01-01T00:00:00",
         "sent_at": NOW, "pm25": 50.0}  # fmt: skip
    d.update(kw)
    return json.dumps(d)


def command(**kw):
    d = {"cmd_id": "c1", "issued_at": NOW, "target": "Dongsi", "mode": "manual",
         "params": {"value": 5}}  # fmt: skip
    d.update(kw)
    return json.dumps(d)


# --- A1: one bad message must not stop the data ingestion --------------------------------------
def test_deeply_nested_json_is_a_value_error_not_a_crash():
    for payload in (b"[" * 100_000, b'{"a":' * 50_000, b"x" * 70_000):
        with pytest.raises(ValueError):  # RecursionError used to escape and kill the writer thread
            parse_command(payload)


def test_numbers_that_overflowed_the_database_or_the_clock_are_refused_at_the_schema():
    with pytest.raises(ValidationError):
        Telemetry.from_json(tele(seq=10**30))  # SQLite integers stop at 2**63
    with pytest.raises(ValidationError):
        Command.from_json(command(duration_h=1e12))  # timedelta overflow in the ingest
    assert Command.from_json(command(duration_h=MAX_DURATION_H)).duration_h == MAX_DURATION_H
    with pytest.raises(ValidationError):
        Command.from_json(command(mode="ramp", params={"target": 100, "hold_h": "x"}, duration_h=5))
    with pytest.raises(ValidationError):
        FleetControl.from_json(
            json.dumps({"cmd_id": "f", "issued_at": NOW, "action": "speedup", "value": 1e30})
        )
    with pytest.raises(ValidationError):
        NetControl.from_json(json.dumps({"cmd_id": "n", "issued_at": NOW, "delay_ms": 1e12}))


def _ingest(tmp_path):
    ing = Ingest(tmp_path / "i.db")
    ing._thread.start()
    return ing


def _msg(topic, payload):
    return SimpleNamespace(topic=topic, payload=payload)


def _rows(tmp_path):
    con = db.connect(tmp_path / "i.db", read_only=True)
    try:
        return [tuple(r) for r in con.execute("SELECT station, ts FROM readings")]
    finally:
        con.close()


def test_the_ingest_keeps_writing_after_poisoned_messages(tmp_path):
    ing = _ingest(tmp_path)
    poison = [
        ("airq/edge/Evil/telemetry", tele(station="Evil", seq=10**30).encode()),
        ("airq/cmd/fleet", b"[" * 100_000),
        (
            "airq/cmd/ack/fleet",
            b'{"cmd_id": "c9", "source": "fleet", "ok": true,'
            b' "applied_at_ts": "9999-12-31T00:00:00"}',
        ),  # fmt: skip
        ("airq/cmd/ack/fleet", b"\xff\xfe\x00"),
        ("airq/edge/Big/telemetry", b"A" * 300_000),
        ("airq/status/Evil", b"x" * 5000),
    ]
    ing.on_message(None, None, _msg("airq/cmd/fleet", command(duration_h=100).encode()))
    for topic, payload in poison:
        ing.on_message(None, None, _msg(topic, payload))
    ing.on_message(None, None, _msg("airq/edge/Dongsi/telemetry", tele().encode()))
    assert ing.flush()
    assert _rows(tmp_path) == [("Dongsi", "2017-01-01T00:00:00")]
    assert ing._thread.is_alive()
    ing.stop()


def test_an_unexpected_exception_in_the_writer_is_counted_and_survived(tmp_path, monkeypatch):
    ing = _ingest(tmp_path)
    boom = {"n": 0}
    real = ing._write_telemetry

    def flaky(con, payload, now):
        boom["n"] += 1
        if boom["n"] == 1:
            raise OverflowError("simulated bug")
        real(con, payload, now)

    monkeypatch.setattr(ing, "_write_telemetry", flaky)
    ing.on_message(None, None, _msg("airq/edge/Dongsi/telemetry", tele().encode()))
    ing.on_message(
        None,
        None,
        _msg("airq/edge/Dongsi/telemetry", tele(seq=2, ts="2017-01-01T01:00:00").encode()),
    )
    assert ing.flush()
    assert ing.stats["errors"] == 1 and len(_rows(tmp_path)) == 1
    ing.stop()


def test_a_callback_that_raises_does_not_propagate():
    calls = []

    @guarded
    def callback(*_):
        calls.append(1)
        raise RuntimeError("bad message")

    assert callback(1, 2, 3) is None and calls == [1]  # paho would have stopped its thread


def test_the_control_client_subscribes_again_after_a_reconnect(monkeypatch):
    class FakeClient:
        def __init__(self):
            self.subs = []

        def subscribe(self, topic, qos=0):
            self.subs.append(topic)

    fake = FakeClient()
    monkeypatch.setattr("airq.server.control.make_client", lambda _id, **_kw: fake)
    monkeypatch.setattr("airq.server.control.connect_blocking", lambda *a, **k: None)
    Controller("127.0.0.1", 1).start()
    assert len(fake.subs) == 1
    fake.on_connect(
        fake, None, None, SimpleNamespace(is_failure=False), None
    )  # the broker came back
    assert len(fake.subs) == 2  # without this the control channel stayed deaf after a drop


# --- A2: Streamlit must refuse WebSockets from other sites ---------------------------------------
def test_streamlit_cors_protection_is_not_switched_off():
    cfg = tomllib.loads((REPO / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    assert cfg["server"].get("enableCORS", True) is True  # False let any web page drive the panel
    assert cfg["server"]["enableXsrfProtection"] is True
    assert cfg["server"]["address"] == "127.0.0.1"


# --- A3: station names are data, never markup or path ---------------------------------------------
@pytest.mark.parametrize(
    "name",
    ["a/b", "../x", "<img src=x onerror=alert(1)>", "[x](http://evil)", "x'; DROP TABLE r;--",
     "a b", "S" * 41, "Dön", "", "a?b=1", "a#b", "a%2Fb"],
)  # fmt: skip
def test_hostile_station_names_are_refused_by_the_schema(name):
    with pytest.raises(ValidationError):
        Telemetry.from_json(tele(station=name))
    with pytest.raises(ValidationError):
        Command.from_json(command(target=name))
    assert not dash.valid_station(name)


def test_real_station_names_and_ids_still_pass():
    for name in ("Dongsi", "Aotizhongxin", "Wanshouxigong", "S1", "all", "a_b-c"):
        assert Telemetry.from_json(tele(station=name)).station == name
        assert dash.valid_station(name)
    assert Ack.from_json('{"cmd_id": "demo-speedup-17", "source": "fleet", "ok": true}').ok


def test_markdown_in_error_text_and_names_is_shown_literally():
    nasty = "![x](http://evil.example/p.png) [click](http://evil.example) <b>x</b> `c`"
    shown = dash.md_escape(nasty)
    for pair in ("](", "![", "<b>", "`c`"):
        assert pair not in shown.replace("\\" + pair[0], "").replace("\\", "") or pair[0] == "]"
    assert "\\[click\\]\\(" in shown and "\\!\\[x\\]" in shown
    cards = [
        {"online": False, "station": "[CLICK](http://evil.example/)"},
        {"online": True, "station": "B"},
    ]
    text = " ".join(t for _, t in dash.status_messages(cards, {}, None))
    assert "[CLICK](" not in text and "\\[CLICK\\]" in text


def test_a_station_name_cannot_add_path_levels_or_a_query():
    assert dash.seg("Dongsi") == "Dongsi"
    assert dash.seg("../control/x?y=1#z") == "..%2Fcontrol%2Fx%3Fy%3D1%23z"


# --- B: API limits, headers, concurrency ----------------------------------------------------------
@pytest.fixture()
def client(tmp_path):
    con = db.connect(tmp_path / "t.db")
    db.set_device_status(con, "Dongsi", "online", "2016-03-05T03:00:00")
    con.commit()
    con.close()
    return TestClient(api.create_app(tmp_path / "t.db", tmp_path))


def test_oversized_request_bodies_are_refused(client):
    big = b'{"label": "' + b"A" * (api.MAX_BODY_BYTES + 10) + b'"}'
    r = client.post("/control/device", content=big, headers={"content-type": "application/json"})
    assert r.status_code == 413
    chunks = (b"A" * 4096 for _ in range(40))  # no Content-Length: counted while it streams
    r = client.post("/control/device", content=chunks, headers={"content-type": "application/json"})
    assert r.status_code == 413
    assert client.get("/health").status_code == 200


def test_the_api_docs_are_off_and_security_headers_are_on(client):
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404
    h = client.get("/health").headers
    assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"
    assert h["referrer-policy"] == "no-referrer" and h["cache-control"] == "no-store"


def test_a_flood_of_control_calls_is_answered_with_429_not_with_a_stalled_api(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(control_api, "CONTROL_SLOTS", 0)  # every slot taken, as during a flood
    app = api.create_app(tmp_path / "t.db", tmp_path, controller=object())
    r = TestClient(app).post("/control/fleet", json={"action": "pause"})
    assert r.status_code == 429


def test_a_target_that_is_not_a_station_is_a_client_error_not_a_500(client):
    r = client.post(
        "/control/device", json={"target": "a/b", "mode": "manual", "params": {"value": 5}}
    )
    assert r.status_code == 422


# --- B: bounded state and message sizes ---
def test_the_edge_keeps_state_for_a_bounded_number_of_stations():
    gw = EdgeGateway(QualityParams(), filter_on=True)
    accepted = 0
    for i in range(MAX_STATIONS + 25):
        out = gw.process(tele(station=f"F{i}", device_id=f"f{i}-01", seq=0))
        accepted += out is not None
    assert accepted == MAX_STATIONS and gw.counters.invalid == 25


def test_a_broker_started_by_the_demo_refuses_large_messages():
    assert "message_size_limit 262144" in broker.mosquitto_conf_text("127.0.0.1", 1883)
    assert "message_size_limit" in (REPO / "configs" / "mosquitto.conf").read_text(encoding="utf-8")


# --- C: archives ---
def _zip(path, names):
    with zipfile.ZipFile(path, "w") as z:
        for n in names:
            z.writestr(n, "x")


def test_a_sibling_folder_with_the_same_prefix_is_not_inside_the_target(tmp_path):
    target = tmp_path / "models"
    target.mkdir()
    _zip(tmp_path / "evil.zip", ["../models-evil/pwn.txt"])
    with pytest.raises(ValueError, match="unsafe path"):
        release.safe_unzip(tmp_path / "evil.zip", target)  # startswith() accepted this one
    assert not (tmp_path / "models-evil").exists()
    _zip(tmp_path / "ok.zip", ["models/a.txt"])
    assert release.safe_unzip(tmp_path / "ok.zip", tmp_path / "home") == ["models/a.txt"]


def test_the_dataset_archive_is_extracted_with_limits(tmp_path, monkeypatch):
    _zip(tmp_path / "evil.zip", ["../models-evil/pwn.txt"])
    with (
        zipfile.ZipFile(tmp_path / "evil.zip") as z,
        pytest.raises(ValueError, match="unsafe path"),
    ):
        download.safe_extract(z, tmp_path / "models")
    _zip(tmp_path / "many.zip", [f"f{i}.txt" for i in range(5)])
    monkeypatch.setattr(download, "MAX_ENTRIES", 3)
    with zipfile.ZipFile(tmp_path / "many.zip") as z, pytest.raises(ValueError, match="too many"):
        download.safe_extract(z, tmp_path / "out")
    monkeypatch.setattr(download, "MAX_ENTRIES", 100)
    with zipfile.ZipFile(tmp_path / "many.zip") as z:
        download.safe_extract(z, tmp_path / "out")
    assert (tmp_path / "out" / "f4.txt").exists()
    assert threading.active_count() >= 1
