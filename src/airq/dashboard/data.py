"""Dashboard logic without Streamlit: AQI bands, station cards, figures (unit-testable)."""

from __future__ import annotations

import html
import re
from datetime import datetime, timedelta
from urllib.parse import quote

import pandas as pd
import plotly.graph_objects as go

AQI_BOUNDS = (35, 75, 115, 150, 250)  # HJ 633-2012 PM2.5 bands (configs: aqi_bands_pm25)
# colour-blind-safe, sequential from clean to severe; text colour keeps the contrast readable
AQI_BANDS = [
    {"label": "Mükemmel", "color": "#56B4E9", "text": "#000000"},
    {"label": "İyi", "color": "#009E73", "text": "#FFFFFF"},
    {"label": "Hafif kirli", "color": "#F0E442", "text": "#000000"},
    {"label": "Orta kirli", "color": "#E69F00", "text": "#000000"},
    {"label": "Ağır kirli", "color": "#D55E00", "text": "#FFFFFF"},
    {"label": "Çok ağır kirli", "color": "#4B0F6B", "text": "#FFFFFF"},
]
UNKNOWN_BAND = {"label": "Veri yok", "color": "#BBBBBB", "text": "#000000", "index": None}
THRESHOLDS = (75, 150)
HORIZONS = (1, 6, 24)
FLAG_LABELS = {
    "missing": "eksik değer", "out_of_range": "aralık dışı", "rate_jump": "ani sıçrama",
    "stuck": "takılı kalma", "pm_inconsistent": "PM2.5 > PM10",
    "seq_gap": "arada kayıp mesaj", "duplicate": "tekrar mesaj",
}  # fmt: skip
# the flags that make the edge filter drop a value (the others only describe the message)
REJECT_FLAGS = ("out_of_range", "rate_jump", "stuck", "pm_inconsistent")
LAG_WARNING_H = 3  # forecasts this many simulated hours behind the readings are reported


def aqi_band(pm25: float | None, bounds: tuple[float, ...] = AQI_BOUNDS) -> dict:
    """Band (label, colours, index) for a PM2.5 value in µg/m³; unknown when missing."""
    if pm25 is None or pm25 != pm25:  # None or NaN
        return dict(UNKNOWN_BAND)
    idx = sum(pm25 > b for b in bounds)
    return {**AQI_BANDS[idx], "index": idx}


def latest_forecasts(rows: list[dict]) -> dict[int, dict]:
    """The most recent forecast per horizon (largest made_at_ts)."""
    out: dict[int, dict] = {}
    for r in rows:
        cur = out.get(r["horizon"])
        if cur is None or r["made_at_ts"] > cur["made_at_ts"]:
            out[r["horizon"]] = r
    return out


def warmup_left_hours(until: str | None, sim_now: str | None) -> float | None:
    """Simulated hours until the forecaster has its history (None: not warming up / unknown)."""
    if not until or not sim_now:
        return None
    try:
        left = (_dt(until) - _dt(sim_now)).total_seconds() / 3600
    except ValueError:
        return None
    return left if left > 0 else None


def station_card(info: dict, forecast_rows: list[dict], warmup_left: float | None = None) -> dict:
    """Everything one network card shows: status, last value, band, forecasts, warning badge."""
    latest = latest_forecasts(forecast_rows)
    f6 = latest.get(6)
    last = info.get("last_pm25")
    lag = None
    if latest and info.get("last_ts"):
        newest = max(r["made_at_ts"] for r in latest.values())
        lag = (_dt(info["last_ts"]) - _dt(newest)).total_seconds() / 3600
    return {
        "station": info["station"],
        "online": info.get("status") == "online",
        "last_ts": info.get("last_ts"),
        "last_pm25": last,
        "band": aqi_band(last),
        "forecast6": f6["yhat"] if f6 else None,
        "forecast6_band": aqi_band(f6["yhat"]) if f6 else dict(UNKNOWN_BAND),
        "forecasts": {h: latest[h]["yhat"] for h in HORIZONS if h in latest},
        "warmup_left": None if f6 else warmup_left,
        "n_neighbors": f6["n_neighbors"] if f6 else None,
        "warning": info.get("active_warnings", 0) > 0,
        "n_warnings": info.get("active_warnings", 0),
        "flags": info.get("quality_flags", []),
        "forecast_lag_h": lag,
    }


WARNING_HELP = (
    "Son 24 simüle saatte bu istasyon için üretilen uyarı kayıtlarının sayısı. Her kayıt bir ufuk "
    "(1, 6 ya da 24 saat) ve bir eşik (75 ya da 150 µg/m³) çiftidir; bu yüzden tek bir kirlilik "
    "dalgası birden çok kayıt üretir. Ayrı ayrı görmek için Uyarılar sayfasına bak."
)


def legend_html() -> str:
    """The colour key of the cards: PM2.5 ranges (µg/m³) and the class name, text beside colour."""
    edges = [0, *AQI_BOUNDS]
    parts = []
    for i, band in enumerate(AQI_BANDS):
        lo = edges[i]
        rng = (
            f"≤ {AQI_BOUNDS[0]}"
            if i == 0
            else (f"> {AQI_BOUNDS[-1]}" if i == len(AQI_BANDS) - 1 else f"{lo + 1}–{AQI_BOUNDS[i]}")
        )
        parts.append(
            f"<span style='background:{band['color']};color:{band['text']};padding:2px 8px;"
            f"border-radius:4px;margin:0 6px 4px 0;display:inline-block;white-space:nowrap'>"
            f"{html.escape(band['label'])} <b>{rng}</b></span>"
        )
    return "<div style='font-size:0.8em'>PM2.5 (µg/m³) sınıfları: " + "".join(parts) + "</div>"


def _missing_reason(card: dict) -> str:
    """Why a card has no current value: refused by the edge filter, or nothing arrived."""
    rejected = [f for f in card["flags"] if f in REJECT_FLAGS]
    if rejected:
        return "Edge filtresi değeri reddetti: " + ", ".join(FLAG_LABELS[f] for f in rejected)
    if "missing" in card["flags"]:
        return "Ölçüm yok (kayıtta ya da sensörde eksik)"
    return "Veri yok"


def card_html(card: dict) -> str:
    """HTML of one card (large font, high contrast, status in text as well as colour)."""
    # station names, flags and labels travel through MQTT: they are DATA, never markup
    esc = html.escape
    b = card["band"]
    missing = card["last_pm25"] is None
    last = "—" if missing else f"{card['last_pm25']:.0f}"
    label = _missing_reason(card) if missing else b["label"]
    dot = "● çevrimiçi" if card["online"] else "○ çevrimdışı"
    chips = ""
    values = []
    for h in HORIZONS:
        v = card.get("forecasts", {}).get(h)
        if v is None and h == 6 and card.get("forecast6") is not None:
            v = card["forecast6"]
        if v is None:
            continue
        values.append(v)
        fb = aqi_band(v)
        chips += (
            f"<span title='{h} saat sonrası için tahmin ({esc(fb['label'])})' "
            f"style='background:{fb['color']};color:{fb['text']};padding:1px 6px;"
            "border-radius:3px;margin:0 4px 3px 0;white-space:nowrap;display:inline-block'>"
            f"+{h} sa <b>{v:.0f}</b></span>"
        )
    if not chips:
        if card.get("warmup_left"):
            chips = (
                "<i>ısınıyor</i> <span style='font-size:0.8em'>"
                f"(tahmin ≈{card['warmup_left']:.0f} simüle saat sonra)</span>"
            )
        else:
            chips = "—"
    badge = ""
    if card["warning"]:
        # loud while something is high now or forecast; quiet when the records are history
        high = [v for v in [card["last_pm25"], *values] if v is not None and v > THRESHOLDS[0]]
        style = "background:#000;color:#fff" if high else "background:#e4e4e4;color:#333"
        title = "⚠ UYARI" if high else "geçmiş UYARI (şu an düşük)"
        badge = (
            f"<div title='{esc(WARNING_HELP)}' style='{style};padding:2px 8px;"
            "margin-top:6px;display:inline-block;border-radius:4px'>"
            f"<b>{title}</b> <span style='font-size:0.8em'>{card['n_warnings']} kayıt · "
            "son 24 sa</span></div>"
        )
    notes = []
    if card.get("n_neighbors") is not None:
        notes.append(f"tahminde {card['n_neighbors']} komşu")
    if card["flags"] and not missing:
        notes.append("kalite: " + ", ".join(FLAG_LABELS.get(f, f) for f in card["flags"]))
    extra = f"<div style='font-size:0.75em'>{esc(' · '.join(notes))}</div>" if notes else ""
    if card["online"]:
        frame, offline = f"border:3px solid {b['color']}", ""
    else:
        frame = "border:3px dashed #777;background:#efefef;color:#555"
        offline = (
            "<div style='background:#555;color:#fff;font-weight:800;text-align:center;"
            "border-radius:4px;margin-top:4px'>ÇEVRİMDIŞI · değer eski</div>"
        )
    return (
        f"<div style='{frame};border-radius:8px;padding:8px 10px'>"
        "<div style='font-size:1em;font-weight:700;white-space:nowrap;overflow:hidden;"
        f"text-overflow:ellipsis' title='{esc(str(card['station']))}'>"
        f"{esc(str(card['station']))}</div>"
        f"<div style='font-size:0.75em'>{dot}</div>{offline}"
        f"<div style='background:{b['color']};color:{b['text']};padding:4px 8px;"
        f"border-radius:4px;margin-top:4px'><span style='font-size:1.8em;font-weight:800'>{last}"
        f"</span> <span style='font-size:0.8em'>µg/m³</span><br>"
        f"<span style='font-size:0.85em'>{esc(label)}</span></div>"
        f"<div style='margin-top:6px;font-size:0.85em'>Tahmin (µg/m³): {chips}</div>"
        f"{badge}{extra}</div>"
    )


def cards_html(cards: list[dict]) -> str:
    """All cards in a grid that adapts to the width (projector or wide screen)."""
    return (
        "<div style='display:grid;grid-template-columns:repeat(auto-fill,minmax(175px,1fr));"
        "gap:10px;margin-bottom:12px'>" + "".join(card_html(c) for c in cards) + "</div>"
    )


def status_messages(
    cards: list[dict], state: dict | None, warmup_left: float | None
) -> list[tuple[str, str]]:
    """What the operator must know right now, as (level, text) with level info|warning|success."""
    out: list[tuple[str, str]] = []
    state = state or {}
    fleet = state.get("fleet") or {}
    online = sum(c["online"] for c in cards)
    if cards and online == 0:
        out.append(
            (
                "warning",
                "Hiçbir cihaz çevrimiçi değil: veri tekrarı bitmiş ya da filo durmuş olabilir. "
                "Yeniden başlatmak için fullbaslat.ps1 dosyasını tekrar çalıştır.",
            )
        )
    elif fleet.get("paused"):
        out.append(
            ("warning", "Demo duraklatılmış: yeni ölçüm gelmiyor. Hazır olunca ▶ Devam'a bas.")
        )
    if warmup_left:
        out.append(
            (
                "info",
                "Tahmin modeli ısınıyor: 240 simüle saatlik geçmiş gerekir, "
                f"≈{warmup_left:.0f} saat kaldı. Bu sürede tahmin görünmez; senaryo ve hız "
                "düğmeleri ısınma bitince açılır.",
            )
        )
    if cards and 0 < online < len(cards):
        names = ", ".join(md_escape(c.get("station", "?")) for c in cards if not c["online"])
        out.append(("info", f"{len(cards) - online} cihaz çevrimdışı: {names}."))
    network = state.get("network") or {}
    if network:
        parts = "; ".join(
            f"{'tümü' if k == 'all' else k}: kayıp %{v.get('loss_rate', 0) * 100:.0f}, "
            f"gecikme {v.get('delay_ms', 0):.0f} ms"
            for k, v in network.items()
        )
        out.append(("info", f"Ağ bozulması açık ({parts})."))
    if state.get("edge_filter") == "off":
        out.append(("info", "Edge filtresi KAPALI: bozuk değerler olduğu gibi geçiyor."))
    lag = max((c.get("forecast_lag_h") or 0 for c in cards), default=0)
    if lag >= LAG_WARNING_H and not warmup_left:
        out.append(
            (
                "warning",
                f"Tahminler ≈{lag:.0f} simüle saat geride (bilgisayar yoğun olabilir). "
                "Diğer programları kapat ya da gerçekçi hıza geç.",
            )
        )
    if not out and cards:
        speed = fleet.get("speedup")
        what = "1 sn = 1 simüle saat" if speed and speed >= 1000 else "yavaş, gerçekçi hız"
        pace = f" Hız {speed:g}× ({what})." if speed else ""
        out.append(("success", f"Çalışıyor: {online} / {len(cards)} cihaz çevrimiçi.{pace}"))
    return out


_STATION_OK = re.compile(r"^[A-Za-z0-9_-]{1,40}$")  # the same rule the devices' schema enforces


def valid_station(name: object) -> bool:
    """False for names that no device of this system can have (hostile or corrupted rows)."""
    return isinstance(name, str) and _STATION_OK.match(name) is not None


_MD_SPECIAL = "\\`*_{}[]()<>#+-.!|~$"


def md_escape(text: object) -> str:
    """Text that Streamlit shows literally.

    Station names and error messages come from the network and must not turn into links, images
    or formatting (st.error and st.info render Markdown)."""
    return "".join("\\" + ch if ch in _MD_SPECIAL else ch for ch in str(text))


def seg(value: object) -> str:
    """One URL path segment: a station name must not add path levels or a query string."""
    return quote(str(value), safe="")


def _dt(s: str) -> datetime:
    return datetime.fromisoformat(s)


def display_offset(sim_now: str | None, now: datetime | None = None) -> timedelta | None:
    """Shift that makes the newest replayed timestamp read as the current date and time.

    The data is a recorded 2016-2017 Beijing series played back as if live; for display the
    timeline is moved so that "now" is today. Differences between points stay exactly as recorded.
    None when the simulated clock is unknown (nothing is shifted)."""
    if not sim_now:
        return None
    try:
        return (now or datetime.now()).replace(microsecond=0) - _dt(sim_now)
    except ValueError:
        return None


def shift_iso(ts: str | None, offset: timedelta | None) -> str | None:
    """An ISO timestamp moved by `offset` (unchanged without an offset or if not a time)."""
    if not ts or offset is None:
        return ts
    try:
        return (_dt(ts) + offset).isoformat(timespec="seconds")
    except ValueError:
        return ts


def shift_rows(rows: list[dict], keys: tuple[str, ...], offset: timedelta | None) -> list[dict]:
    """Copies of `rows` with the timestamp fields `keys` shifted for display."""
    if offset is None:
        return rows
    return [{**r, **{k: shift_iso(r.get(k), offset) for k in keys if k in r}} for r in rows]


def station_figure(
    readings: list[dict], forecast: list[dict], warnings: list[dict], title: str = ""
) -> go.Figure:
    """Observed PM2.5, the latest forecast points (h=1/6/24), past 6 h forecasts, thresholds,
    and warning markers. Units on the axes; sizes meant for a projector."""
    fig = go.Figure()
    obs = [(_dt(r["ts"]), r["pm25"]) for r in readings]
    fig.add_trace(go.Scatter(x=[t for t, _ in obs], y=[v for _, v in obs], mode="lines",
                             name="Ölçüm", line={"color": "#000000", "width": 3}))  # fmt: skip
    past6 = sorted((r for r in forecast if r["horizon"] == 6), key=lambda r: r["target_ts"])
    if past6:
        fig.add_trace(
            go.Scatter(
                x=[_dt(r["target_ts"]) for r in past6],
                y=[r["yhat"] for r in past6],
                mode="lines",
                name="6 saatlik tahmin (geçmiş)",
                line={"color": "#0072B2", "width": 2, "dash": "dot"},
            )
        )
    band = [r for r in past6 if r.get("q10") is not None and r.get("q90") is not None]
    if (
        band
    ):  # q10-q90 interval of the 6 h forecast (RQ4); absent when the predictor runs without it
        xs = [_dt(r["target_ts"]) for r in band]
        fig.add_trace(go.Scatter(x=xs, y=[r["q90"] for r in band], mode="lines", line={"width": 0},
                                 hoverinfo="skip", showlegend=False))  # fmt: skip
        fig.add_trace(go.Scatter(
            x=xs, y=[r["q10"] for r in band], mode="lines", line={"width": 0}, fill="tonexty",
            fillcolor="rgba(0, 114, 178, 0.18)", name="q10-q90 aralığı (6 sa)", hoverinfo="skip",
        ))  # fmt: skip
    colors = {1: "#009E73", 6: "#0072B2", 24: "#D55E00"}
    for h, r in sorted(latest_forecasts(forecast).items()):
        fig.add_trace(go.Scatter(
            x=[_dt(r["target_ts"])], y=[r["yhat"]], mode="markers+text", text=[f"{h} sa"],
            textposition="top center", name=f"Tahmin +{h} sa",
            marker={"size": 16, "color": colors[h], "symbol": "diamond"},
        ))  # fmt: skip
    if warnings:
        fig.add_trace(go.Scatter(
            x=[_dt(w["made_at_ts"]) + timedelta(hours=w["horizon"]) for w in warnings],
            y=[w["yhat"] for w in warnings], mode="markers", name="Uyarı",
            marker={"size": 13, "color": "#CC79A7", "symbol": "triangle-up",
                    "line": {"width": 1, "color": "#000"}},
        ))  # fmt: skip
    for th in THRESHOLDS:
        fig.add_hline(y=th, line={"color": "#555555", "dash": "dash", "width": 1.5},
                      annotation_text=f"{th} µg/m³", annotation_position="top left")  # fmt: skip
    fig.update_layout(
        title=title, xaxis_title="Zaman (benzetim saati)", yaxis_title="PM2.5 (µg/m³)",
        font={"size": 16}, template="plotly_white", height=560, uirevision=title or "chart",
        margin={"l": 60, "r": 20, "t": 50, "b": 170},
        legend={"orientation": "h", "y": -0.3, "yanchor": "top", "x": 0},
    )  # fmt: skip
    # numeric dates: no English month names on a Turkish screen
    fig.update_xaxes(tickformat="%d.%m<br>%H:%M", hoverformat="%d.%m.%Y %H:%M")
    return fig


def warnings_table(warnings: list[dict], readings_by_station: dict[str, list[dict]]) -> list[dict]:
    """Warning rows with 'did it happen?' (observed PM2.5 at the target hour vs the threshold)."""
    obs = {s: {_dt(r["ts"]): r["pm25"] for r in rows} for s, rows in readings_by_station.items()}
    out = []
    for w in warnings:
        target = _dt(w["made_at_ts"]) + timedelta(hours=w["horizon"])
        series = obs.get(w["station"], {})
        seen = series.get(target)
        if seen is not None:
            happened = "evet" if seen > w["threshold"] else "hayır"
        elif not series or target > max(series):
            happened = "henüz zamanı gelmedi"
        else:
            happened = "ölçüm yok"
        out.append({
            "İstasyon": w["station"], "Uyarı zamanı": w["made_at_ts"], "Ufuk (sa)": w["horizon"],
            "Eşik (µg/m³)": w["threshold"], "Tahmin (µg/m³)": round(w["yhat"], 1),
            "Gerçekleşti mi": happened,
        })  # fmt: skip
    return out


def system_summary(stats: dict) -> list[tuple[str, str]]:
    """(label, value) pairs for the System page."""
    lat = stats.get("latency_ms") or {}
    edge = stats.get("edge") or {}
    rows = [
        ("Çevrimiçi cihaz", str(stats.get("online_devices", 0))),
        ("Benzersiz mesaj", str(stats.get("unique_messages", 0))),
        ("Tekrar oranı (QoS 1)", f"%{100 * stats.get('duplicate_rate', 0):.2f}"),
        (
            "Gecikme p50 / p95 / p99 (ms)",
            " / ".join(str(lat.get(k, "—")) for k in ("p50", "p95", "p99")),
        ),
    ]
    for key, label in (("received", "Edge: alınan"), ("invalid", "Edge: geçersiz"),
                       ("seq_lost", "Edge: kayıp (seq)"), ("duplicates", "Edge: tekrar"),
                       ("values_filtered", "Edge: filtrelenen değer")):  # fmt: skip
        if key in edge:
            rows.append((label, str(edge[key])))
    if "filter_on" in edge:
        rows.append(("Edge filtresi", "açık" if edge["filter_on"] else "kapalı"))
    return rows


def numeric_where_possible(df: pd.DataFrame) -> pd.DataFrame:
    """Convert string columns that are entirely numeric (or empty) to numbers, keep the rest.

    API tables arrive as strings (CSV); `errors="ignore"` no longer exists in current pandas.
    """
    out = df.copy()
    for col in out.columns:
        converted = pd.to_numeric(out[col].replace("", pd.NA), errors="coerce")
        if converted.notna().sum() == out[col].replace("", pd.NA).notna().sum():
            out[col] = converted
    return out
