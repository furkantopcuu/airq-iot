"""The role table of airq.iot.auth must cover every topic the components really use."""

from __future__ import annotations

import pytest

from airq.iot import auth, topics


def test_every_role_has_a_distinct_password():
    pws = {r: auth.password_for(r, "k") for r in auth.ROLES}
    assert len(set(pws.values())) == len(auth.ROLES)
    assert auth.password_for("edge", "k") != auth.password_for("edge", "k2")


def test_check_login():
    key = "secret"
    for role in auth.ROLES:
        assert auth.check_login(role, auth.password_for(role, key), key)
        assert not auth.check_login(role, auth.password_for(role, "other"), key)
    assert not auth.check_login("admin", "x", key)
    assert not auth.check_login(None, None, key)
    assert not auth.check_login("edge", None, key)


def test_unknown_role_has_no_password():
    with pytest.raises(KeyError):
        auth.password_for("root", "k")


@pytest.mark.parametrize(
    ("requested", "allowed", "expected"),
    [
        ("airq/cmd/Dongsi", "airq/cmd/+", True),
        ("airq/cmd/+", "airq/cmd/+", True),
        ("airq/cmd/ack/Dongsi", "airq/cmd/+", False),  # one level more
        ("airq/#", "airq/cmd/+", False),
        ("#", "airq/cmd/+", False),
        ("+/cmd/fleet", "airq/cmd/fleet", False),
        ("airq/cmd/fleet", "airq/cmd/net", False),
        ("airq/a/b", "airq/#", True),
        ("airq/cmd", "airq/cmd/+", False),
    ],
)
def test_topic_matches(requested, allowed, expected):
    assert auth.topic_matches(requested, allowed) is expected


# What each component does on the wire (publish, then subscribe), written out from the code.
USAGE = {
    "device": (
        [
            topics.topic(topics.RAW_TELEMETRY, "Dongsi"),
            topics.topic(topics.STATUS, "Dongsi"),  # also the last will
            topics.topic(topics.HEARTBEAT, "Dongsi"),
            topics.topic(topics.CMD_ACK, "Dongsi"),
        ],
        [topics.topic(topics.CMD_STATION, "Dongsi"), topics.topic(topics.CMD_FLEET)],
    ),
    "fleet": (
        [topics.topic(topics.CMD_ACK, "fleet"), topics.topic(topics.CMD_ACK, "net")],
        [topics.topic(topics.CMD_FLEET), topics.topic(topics.CMD_NET)],
    ),
    "edge": (
        [
            topics.topic(topics.EDGE_TELEMETRY, "Dongsi"),
            topics.topic(topics.EDGE_STATS),
            topics.topic(topics.CMD_ACK, "edge"),
        ],
        [topics.RAW_ALL, topics.topic(topics.CMD_EDGE)],
    ),
    "ingest": (
        [],
        [
            topics.EDGE_ALL,
            topics.STATUS_ALL,
            topics.topic(topics.EDGE_STATS),
            "airq/cmd/+",
            topics.CMD_ACK_ALL,
        ],
    ),
    "predictor": (
        [topics.topic(topics.WARNINGS, "Dongsi")],
        [topics.EDGE_ALL, topics.STATUS_ALL],
    ),
    "control": (
        [
            topics.topic(topics.CMD_STATION, "Dongsi"),
            topics.topic(topics.CMD_FLEET),
            topics.topic(topics.CMD_NET),
            topics.topic(topics.CMD_EDGE),
        ],
        [topics.CMD_ACK_ALL],
    ),
}


@pytest.mark.parametrize("role", sorted(auth.ROLES))
def test_each_role_covers_what_its_component_does(role):
    pub, sub = USAGE[role]
    assert all(auth.allowed(role, t, publish=True) for t in pub), (role, pub)
    assert all(auth.allowed(role, t, publish=False) for t in sub), (role, sub)


def test_the_role_table_has_no_unused_extras():
    """Least privilege: a rule that no component needs is a hole."""
    for role, (pub, sub) in USAGE.items():
        rules = auth.ROLES[role]
        for rule in rules.publish:
            assert any(auth.topic_matches(t, rule) for t in pub), (role, "publish", rule)
        for rule in rules.subscribe:
            assert any(auth.topic_matches(t, rule) for t in sub), (role, "subscribe", rule)


def test_only_control_can_publish_commands_and_only_predictor_warnings():
    for role in auth.ROLES:
        cmd = auth.allowed(role, "airq/cmd/fleet", publish=True)
        warn = auth.allowed(role, "airq/warnings/Dongsi", publish=True)
        assert cmd is (role == "control")
        assert warn is (role == "predictor")


def test_secret_handling(monkeypatch):
    monkeypatch.delenv(auth.SECRET_ENV, raising=False)
    monkeypatch.delenv(auth.ANONYMOUS_ENV, raising=False)
    assert auth.secret() is None and auth.credentials("edge") is None
    key = auth.ensure_secret()
    assert key and auth.secret() == key
    assert auth.credentials("edge") == ("edge", auth.password_for("edge", key))
    assert auth.credentials(None) is None
    assert auth.ensure_secret() == key  # a second call keeps it (the children must share it)
    monkeypatch.setenv(auth.ANONYMOUS_ENV, "1")
    assert auth.secret() is None and auth.ensure_secret() is None


def test_acl_text_lists_every_role():
    text = auth.acl_text()
    for role in auth.ROLES:
        assert f"user {role}\n" in text
    assert "topic write airq/warnings/+" in text and "topic read airq/cmd/ack/+" in text
