"""The live demo behaves as a presenter expects (QA findings, 2026-12-05)."""

import threading
import time

from airq.dashboard import control as ctl
from airq.dashboard import data as dash
from airq.devices.fleet import FleetState, _sleep_until
from airq.pipelines import demo


def test_a_speed_change_interrupts_the_wait_of_the_old_speed():
    state, stop = FleetState(60.0), threading.Event()
    threading.Timer(0.3, lambda: setattr(state, "speedup", 3600.0)).start()
    t0 = time.monotonic()
    assert _sleep_until(time.monotonic() + 30, stop, state) is False  # not 30 s later
    assert time.monotonic() - t0 < 3
    assert _sleep_until(time.monotonic() + 0.2, stop, state) is True  # unchanged: full wait


def test_after_the_warmup_the_demo_sets_the_speed_and_pauses_unless_told_not_to():
    cmds = demo.after_warmup_commands(3600, True, 1)
    assert [(c.action, c.value) for c in cmds] == [("speedup", 3600.0), ("pause", None)]
    assert len({c.cmd_id for c in cmds}) == 2
    assert [c.action for c in demo.after_warmup_commands(60, False, 1)] == ["speedup"]


def test_only_the_first_start_of_a_loop_waits_for_the_presenter():
    from types import SimpleNamespace

    from scripts.demo import run_loop

    codes = iter([demo.RESTART, 0])
    seen = []

    def fake(cfg, args):
        seen.append(getattr(args, "no_pause", False))
        return next(codes)

    assert run_loop({}, SimpleNamespace(no_browser=False), run=fake) == 0
    assert seen == [False, True]


def test_scenarios_are_listed_in_presentation_order_with_turkish_titles():
    names = ["ag_bozulmasi", "bolgesel_artis", "cihaz_kopmasi", "gercek_haze_replay", "yeni_x"]
    order = ctl.scenario_order(names)
    assert order[:3] == ["gercek_haze_replay", "cihaz_kopmasi", "ag_bozulmasi"]
    assert order[-1] == "yeni_x" and ctl.scenario_title("yeni_x") == "yeni_x"
    assert ctl.scenario_title("gercek_haze_replay").startswith("1 ·")
    assert ctl.haze_is_over("gercek_haze_replay", "2017-01-05T00:00:00")
    assert not ctl.haze_is_over("gercek_haze_replay", "2017-01-02T17:00:00")
    assert not ctl.haze_is_over("ag_bozulmasi", "2017-01-05T00:00:00")


def test_errors_are_short_turkish_and_not_repeated():
    err = (
        "pm25 would become 5000, outside the physical range [0, 999]; "
        "tick allow_invalid to test faulty input"
    )
    ok, text = ctl.result_text({"ok": False, "errors": [err] * 12})
    assert not ok and text.count("fiziksel sınırın dışında") == 1
    assert "[0, 999]" in text and "allow_invalid" not in text
    assert "yanıt" in ctl.friendly_error("504 no ack: is the fleet running with --control?")
    assert "sürüyor" in ctl.friendly_error("409 scenario 'x' is still running")


def _info(**kw):
    base = {"station": "Dongsi", "status": "online", "last_pm25": 20.0, "active_warnings": 0}
    return {**base, **kw}


def test_a_card_explains_a_missing_value_and_an_offline_device():
    refused = dash.card_html(dash.station_card(_info(last_pm25=None, quality_flags=["stuck"]), []))
    assert "Edge filtresi değeri reddetti" in refused and "takılı kalma" in refused
    gap = dash.card_html(dash.station_card(_info(last_pm25=None, quality_flags=["missing"]), []))
    assert "Ölçüm yok" in gap and "reddetti" not in gap
    off = dash.card_html(dash.station_card(_info(status="offline"), []))
    assert "ÇEVRİMDIŞI" in off and "dashed" in off


def test_the_warning_badge_is_quiet_when_the_records_are_history():
    row = {"horizon": 6, "yhat": 30.0, "made_at_ts": "2017-01-01T00:00:00", "n_neighbors": 8}
    calm = dash.card_html(dash.station_card(_info(active_warnings=3, last_pm25=3.0), [row]))
    assert "geçmiş UYARI" in calm and "3 kayıt" in calm and "tahminde 8 komşu" in calm
    high = dash.card_html(dash.station_card(_info(active_warnings=3, last_pm25=200.0), [row]))
    assert "⚠ UYARI" in high and "geçmiş" not in high


def test_the_status_banner_reports_network_offline_devices_and_lagging_forecasts():
    cards = [
        {"online": True, "station": "A", "forecast_lag_h": 9.0},
        {"online": False, "station": "B"},
    ]
    state = {"network": {"all": {"loss_rate": 0.15, "delay_ms": 300}}, "edge_filter": "off"}
    text = " ".join(t for _, t in dash.status_messages(cards, state, None))
    assert "1 cihaz çevrimdışı: B" in text and "%15" in text and "KAPALI" in text
    assert "9 simüle saat geride" in text
    row = {"horizon": 1, "yhat": 10.0, "made_at_ts": "2017-01-01T00:00:00", "n_neighbors": 11}
    card = dash.station_card(_info(last_ts="2017-01-01T05:00:00"), [row])
    assert card["forecast_lag_h"] == 5.0
