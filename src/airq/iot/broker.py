"""MQTT broker helpers: Mosquitto (preferred, reference broker) or pure-Python amqtt (fallback).

Run: python -m airq.iot.broker [--kind auto|mosquitto|amqtt] [--host 127.0.0.1] [--port 1883]
Local only. With AIRQ_MQTT_SECRET set (the demo does it) the broker accepts only the six role
logins of airq.iot.auth and enforces their topic rules; without it (tests, AIRQ_MQTT_ANONYMOUS=1)
it is anonymous. No TLS: loopback only, see SECURITY.md.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import logging
import os
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

from airq.iot import auth

WINDOWS_MOSQUITTO = Path(r"C:\Program Files\mosquitto\mosquitto.exe")


def broker_config(host: str, port: int, secured: bool = False) -> dict:
    """amqtt configuration; `secured` = role logins and topic rules (needs AIRQ_MQTT_SECRET)."""
    if secured:
        plugins = {"airq.iot.broker_plugins.RoleAuthPlugin": {},
                   "airq.iot.broker_plugins.RoleTopicPlugin": {}}  # fmt: skip
    else:
        plugins = {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True}}
    return {"listeners": {"default": {"type": "tcp", "bind": f"{host}:{port}"}}, "plugins": plugins}


def mosquitto_path() -> str | None:
    """Path of the Mosquitto executable if installed (preferred broker), else None."""
    found = shutil.which("mosquitto")
    if found:
        return found
    return str(WINDOWS_MOSQUITTO) if WINDOWS_MOSQUITTO.exists() else None


def passwd_tool() -> str | None:
    """mosquitto_passwd (hashes the broker's password file); it ships with Mosquitto."""
    found = shutil.which("mosquitto_passwd")
    if found:
        return found
    exe = mosquitto_path()
    if exe is None:
        return None
    for name in ("mosquitto_passwd.exe", "mosquitto_passwd"):
        candidate = Path(exe).with_name(name)
        if candidate.exists():
            return str(candidate)
    return None


def mosquitto_conf_text(host: str, port: int, files: tuple[Path, Path] | None = None) -> str:
    """Broker configuration; `files` = (password file, ACL file) turns the access control on."""
    head = f"listener {port} {host}\n"
    if files is None:
        head += "allow_anonymous true\n"
    else:
        pw, acl = files
        head += f"allow_anonymous false\npassword_file {pw.as_posix()}\nacl_file {acl.as_posix()}\n"
    # 256 KB: no message of this system is anywhere near it
    return head + "persistence false\nlog_type error\nmessage_size_limit 262144\n"


def broker_reachable(host: str, port: int, timeout_s: float = 1.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout_s):
            return True
    except OSError:
        return False


def resolve_kind(kind: str = "auto") -> str:
    kind = os.environ.get("AIRQ_BROKER", kind)
    if kind == "auto":
        return "mosquitto" if mosquitto_path() else "amqtt"
    if kind == "mosquitto" and not mosquitto_path():
        raise RuntimeError("Mosquitto is not installed")
    return kind


def start_broker(host: str, port: int, kind: str = "auto") -> subprocess.Popen:
    """Start a private broker process on host:port and return it (caller kills it)."""
    kind = resolve_kind(kind)
    quiet = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    key = auth.secret()
    if kind == "mosquitto":
        work = Path(tempfile.mkdtemp(prefix="airq-mosq-"))
        files = None
        if key is not None:
            tool = passwd_tool()
            if tool is None:
                raise RuntimeError("mosquitto_passwd not found (it ships with Mosquitto)")
            files = auth.write_mosquitto_files(work, key, tool)
        conf = work / "mosquitto.conf"
        conf.write_text(mosquitto_conf_text(host, port, files), encoding="utf-8")
        return subprocess.Popen([mosquitto_path(), "-c", str(conf)], **quiet)
    cmd = [sys.executable, "-m", "airq.iot.broker", "--kind", "amqtt", "--host", host]
    return subprocess.Popen([*cmd, "--port", str(port)], **quiet)


def probe_broker(host: str, port: int) -> str:
    """What is listening on host:port?  "none", "anonymous" (accepts a login-less client),
    "ours" (needs a login and accepts this run's role logins) or "foreign" (needs a login that
    this run's secret does not satisfy)."""
    from airq.iot.mqtt_client import ConnectError, connect_blocking, disconnect, make_client

    if not broker_reachable(host, port):
        return "none"
    for role, verdict in ((None, "anonymous"), ("control", "ours")):
        if role is not None and auth.credentials(role) is None:
            break
        client = make_client(f"probe-{os.getpid()}", role=role)
        try:
            connect_blocking(client, host, port, timeout_s=5)
        except (ConnectError, OSError):
            continue
        disconnect(client)
        return verdict
    return "foreign"


async def serve_amqtt(host: str, port: int) -> None:
    from amqtt.broker import Broker  # imported lazily: only needed for the fallback broker

    broker = Broker(broker_config(host, port, secured=auth.secret() is not None))
    await broker.start()
    try:
        await asyncio.Event().wait()  # run until cancelled (Ctrl+C)
    finally:
        await broker.shutdown()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", default="auto", choices=["auto", "mosquitto", "amqtt"])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=1883)
    args = ap.parse_args()
    kind = resolve_kind(args.kind)
    if kind == "mosquitto":
        proc = start_broker(args.host, args.port, "mosquitto")
        with contextlib.suppress(KeyboardInterrupt):
            proc.wait()
        proc.kill()
        return
    logging.getLogger("amqtt").setLevel(logging.WARNING)
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(serve_amqtt(args.host, args.port))


if __name__ == "__main__":
    main()
