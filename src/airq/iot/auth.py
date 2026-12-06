"""MQTT access control: one identity per component, each allowed only its own topics.

Every component of the stack connects with the role it plays (device, fleet, edge, ingest,
predictor, control). The broker (Mosquitto or the amqtt fallback) accepts only those six users and
lets each of them publish and subscribe to a short list of topics (`ROLES`). A process on the same
machine that does not know the secret cannot connect, and a component that is taken over cannot
do more than its role: only `control` may publish commands, only `edge` may publish the cleaned
telemetry, only `predictor` may publish warnings.

The password of a role is derived from one random secret per run (HMAC-SHA256), which the process
that starts the stack puts into the environment variable `AIRQ_MQTT_SECRET`; the child processes
inherit it. The secret never appears on a command line, in a log or in the repository.
`AIRQ_MQTT_ANONYMOUS=1` switches the whole mechanism off (development against a plain broker).

Limits (stated in SECURITY.md): the traffic is not encrypted (loopback only), and all virtual
devices share the `device` role, so one device could publish under another station's name.
"""

from __future__ import annotations

import hmac
import os
import secrets
import subprocess
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

SECRET_ENV = "AIRQ_MQTT_SECRET"  # pragma: allowlist secret
ANONYMOUS_ENV = "AIRQ_MQTT_ANONYMOUS"


@dataclass(frozen=True)
class Role:
    publish: tuple[str, ...]
    subscribe: tuple[str, ...]


# Topic filters follow MQTT rules ('+' = one level). Anything not listed is refused.
ROLES: dict[str, Role] = {
    # the 12 virtual sensors: telemetry, status (also the last will), heartbeat, command acks
    "device": Role(
        publish=(
            "airq/raw/+/telemetry",
            "airq/+/status",
            "airq/+/heartbeat",
            "airq/cmd/ack/+",
        ),
        subscribe=("airq/cmd/+",),
    ),
    # the fleet controller: fleet and network commands in, acks out
    "fleet": Role(
        publish=("airq/cmd/ack/+",),
        subscribe=("airq/cmd/fleet", "airq/cmd/net"),
    ),
    # the edge gateway: raw telemetry in, filtered telemetry and statistics out, edge commands
    "edge": Role(
        publish=("airq/edge/+/telemetry", "airq/edge/stats", "airq/cmd/ack/edge"),
        subscribe=("airq/raw/+/telemetry", "airq/cmd/edge"),
    ),
    # the ingest service: reads everything it stores, publishes nothing
    "ingest": Role(
        publish=(),
        subscribe=(
            "airq/edge/+/telemetry",
            "airq/+/status",
            "airq/edge/stats",
            "airq/cmd/+",
            "airq/cmd/ack/+",
        ),
    ),
    # the forecaster: edge telemetry and station status in, warnings out
    "predictor": Role(
        publish=("airq/warnings/+",),
        subscribe=("airq/edge/+/telemetry", "airq/+/status"),
    ),
    # the control API (Senaryo Kontrol): the only role that may send commands
    "control": Role(
        publish=("airq/cmd/+",),
        subscribe=("airq/cmd/ack/+",),
    ),
}


def anonymous() -> bool:
    return os.environ.get(ANONYMOUS_ENV, "") == "1"


def secret() -> str | None:
    value = os.environ.get(SECRET_ENV, "")
    return None if anonymous() or not value else value


def ensure_secret() -> str | None:
    """Make sure this run has a secret (the caller starts the broker and the children after it).

    Returns None when authentication is switched off with AIRQ_MQTT_ANONYMOUS=1."""
    if anonymous():
        return None
    if not os.environ.get(SECRET_ENV):
        os.environ[SECRET_ENV] = secrets.token_hex(16)
    return os.environ[SECRET_ENV]


def password_for(role: str, key: str) -> str:
    if role not in ROLES:
        raise KeyError(f"unknown MQTT role {role!r}")
    return hmac.new(key.encode(), f"airq-mqtt:{role}".encode(), sha256).hexdigest()[:32]


def credentials(role: str | None) -> tuple[str, str] | None:
    """(user name, password) of a role for this run, or None when no secret is in use."""
    key = secret()
    if role is None or key is None:
        return None
    return role, password_for(role, key)


def check_login(user: str | None, password: str | None, key: str) -> bool:
    """True if (user, password) is one of the roles' valid logins (constant-time comparison)."""
    if not user or user not in ROLES or password is None:
        return False
    return hmac.compare_digest(password_for(user, key), password)


def topic_matches(requested: str, allowed: str) -> bool:
    """MQTT filter containment for the patterns used here: is `requested` covered by `allowed`?

    `+` in `allowed` covers one level, also a `+` in `requested`; `#` covers the rest."""
    req, alw = requested.split("/"), allowed.split("/")
    for i, a in enumerate(alw):
        if a == "#":
            return True
        if i >= len(req):
            return False
        if a != "+" and a != req[i]:
            return False
    return len(req) == len(alw)


def allowed(role: str, topic: str, publish: bool) -> bool:
    rules = ROLES[role].publish if publish else ROLES[role].subscribe
    return any(topic_matches(topic, rule) for rule in rules)


def acl_text() -> str:
    """Mosquitto acl_file text for the roles."""
    lines = ["# generated by airq.iot.auth: one block per role, everything else is refused"]
    for name, role in ROLES.items():
        lines += ["", f"user {name}"]
        lines += [f"topic write {t}" for t in role.publish]
        lines += [f"topic read {t}" for t in role.subscribe]
    return "\n".join(lines) + "\n"


def write_mosquitto_files(directory: Path, key: str, passwd_tool: str) -> tuple[Path, Path]:
    """Write the password file (hashed by mosquitto_passwd) and the ACL file; return both paths."""
    directory.mkdir(parents=True, exist_ok=True)
    pw_file, acl_file = directory / "passwd", directory / "acl"
    pw_file.unlink(missing_ok=True)
    for i, name in enumerate(ROLES):
        cmd = [passwd_tool, "-b", *(["-c"] if i == 0 else []), str(pw_file), name]
        subprocess.run([*cmd, password_for(name, key)], check=True, capture_output=True)
    acl_file.write_text(acl_text(), encoding="utf-8")
    return pw_file, acl_file
