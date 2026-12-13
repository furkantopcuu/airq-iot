"""Build the presentation deck slides/airq_iot_sunum.pptx (TALIMAT 12).

    python -m scripts.make_pptx                 # write the deck
    python -m scripts.make_pptx --preview DIR   # also render PNG previews (Pillow) for a visual check
    python -m scripts.make_pptx --check         # fail on unresolved numbers, missing files, overflowing text

Every number on a slide is a `{{nName}}` placeholder replaced by the macro of the same name in
paper/numbers.tex (generated from reports/), exactly as for slides/outline.md. Figures are the
PNG files in reports/figures. Speaker notes are the sections of slides/notes.md.

The slides are described once as a small list of elements (rectangles, text, pictures, tables) with
positions in inches. One function writes them with python-pptx, another draws the same layout with
Pillow so the result can be inspected without PowerPoint; both use the same text measuring, which is
also what the overflow check relies on.
"""

# ruff: noqa: E501
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import make_slides  # noqa: E402

OUT = ROOT / "slides" / "airq_iot_sunum.pptx"
FIG = ROOT / "reports" / "figures"
SHOTS = ROOT / "slides" / "demo_screens"
W, H = 13.333, 7.5
MARGIN = 0.6

# palette: deep teal-navy ground, amber (haze) accent, the figures' own colour-blind-safe hues
INK, INK2 = "0F2A36", "1B4452"
TEXT, MUTED = "1E2B32", "5E6E76"
BG, CARD, LINE = "F3F6F7", "FFFFFF", "D6DEE2"
AMBER, AMBER_BG, AMBER_DK = "E69F00", "FFF4DC", "8A5A00"
TEAL, TEAL_DK, BLUE, RED, PURPLE, SKY = "009E73", "00704F", "0072B2", "D55E00", "CC79A7", "56B4E9"
ON_DARK_MUTED = "A9C3CC"
FONT, MONO = "Calibri", "Consolas"
WIN_FONTS = Path("C:/Windows/Fonts")
LINE_SPACING = 1.22

_VALUES: dict[str, str] | None = None


def num(text: str) -> str:
    """Replace {{nName}} placeholders with the paper's numbers; an unknown name is an error."""
    global _VALUES
    if _VALUES is None:
        _VALUES = make_slides.macros()

    def sub(m: re.Match) -> str:
        if m.group(1) not in _VALUES:  # type: ignore[operator]
            raise KeyError(f"unknown number placeholder {{{{{m.group(1)}}}}}")
        return _VALUES[m.group(1)]  # type: ignore[index]

    return re.sub(r"\{\{(\w+)\}\}", sub, text)


# ---------------------------------------------------------------- text model and measuring


@dataclass
class P:
    """One paragraph. `**bold**` and `code` markup inside the text."""

    text: str
    size: float = 16
    color: str = TEXT
    bold: bool = False
    italic: bool = False
    bullet: bool = False
    align: str = "l"
    after: float = 6  # points
    font: str = FONT


def runs(text: str) -> list[tuple[str, bool, bool]]:
    out = []
    for part in re.split(r"(\*\*.+?\*\*|`.+?`)", text):
        if not part:
            continue
        if part.startswith("**"):
            out.append((part[2:-2], True, False))
        elif part.startswith("`"):
            out.append((part[1:-1], False, True))
        else:
            out.append((part, False, False))
    return out


def font_file(bold: bool, italic: bool, mono: bool) -> str:
    if mono:
        return str(WIN_FONTS / ("consolab.ttf" if bold else "consola.ttf"))
    name = {
        (False, False): "calibri",
        (True, False): "calibrib",
        (False, True): "calibrii",
        (True, True): "calibriz",
    }
    return str(WIN_FONTS / f"{name[(bold, italic)]}.ttf")


_FONT_CACHE: dict[tuple, ImageFont.FreeTypeFont] = {}


def pil_font(px: float, bold: bool, italic: bool, mono: bool) -> ImageFont.FreeTypeFont:
    key = (round(px, 2), bold, italic, mono)
    if key not in _FONT_CACHE:
        try:
            _FONT_CACHE[key] = ImageFont.truetype(font_file(bold, italic, mono), px)
        except OSError:
            _FONT_CACHE[key] = ImageFont.truetype("DejaVuSans.ttf", px)
    return _FONT_CACHE[key]


BULLET_INDENT = 0.24  # inches


def wrap(p: P, width_in: float) -> list[list[tuple[str, bool, bool]]]:
    """Greedy word wrap with real glyph widths. Returns lines of (word, bold, mono) pieces."""
    avail = (width_in - (BULLET_INDENT if p.bullet else 0)) * 72  # points
    scale = 10  # measure at 10x for precision
    lines: list[list[tuple[str, bool, bool]]] = [[]]
    used = 0.0
    for text, bold, mono in runs(num(p.text)):
        bold = bold or p.bold
        f = pil_font(p.size * scale, bold, p.italic, mono)
        for tok in re.findall(r"[ 	]+|[^ 	]+", text):
            wlen = f.getlength(tok) / scale
            if tok.strip(" 	") == "":
                if lines[-1]:
                    lines[-1].append((tok, bold, mono))
                    used += wlen
                continue
            if used + wlen > avail and lines[-1]:
                while lines[-1] and lines[-1][-1][0].strip(" 	") == "":
                    lines[-1].pop()
                lines.append([])
                used = 0.0
            lines[-1].append((tok, bold, mono))
            used += wlen
    return lines


def text_height(paras: list[P], width_in: float) -> float:
    h = 0.0
    for i, p in enumerate(paras):
        n = len(wrap(p, width_in))
        h += n * p.size * LINE_SPACING / 72
        if i < len(paras) - 1:
            h += p.after / 72
    return h


# ---------------------------------------------------------------- slide elements


@dataclass
class Rect:
    x: float
    y: float
    w: float
    h: float
    fill: str | None = CARD
    line: str | None = None
    radius: float = 0.0
    oval: bool = False


@dataclass
class Text:
    x: float
    y: float
    w: float
    h: float
    paras: list[P]
    anchor: str = "t"  # t | m | b
    name: str = ""


@dataclass
class Pic:
    path: Path
    x: float
    y: float
    w: float
    h: float
    alt: str = ""


@dataclass
class Table:
    x: float
    y: float
    col_w: list[float]
    rows: list[list[str]]  # first row is the header
    size: float = 14
    row_h: list[float] = field(default_factory=list)


@dataclass
class Slide:
    key: str  # id used for notes lookup and messages
    dark: bool = False
    els: list = field(default_factory=list)
    notes: str = ""
    problems: list[str] = field(default_factory=list)

    # --- primitives
    def rect(self, *a, **k):
        self.els.append(Rect(*a, **k))

    def text(self, x, y, w, h, paras, anchor="t", name=""):
        if isinstance(paras, P):
            paras = [paras]
        need = text_height(paras, w)
        if need > h + 0.02:
            self.problems.append(
                f"{self.key}: text needs {need:.2f} in but the box is {h:.2f} in: {num(paras[0].text)[:50]!r}"
            )
        if x < 0 or y < 0 or x + w > W + 0.001 or y + h > H + 0.001:
            self.problems.append(
                f"{self.key}: text box outside the slide: {num(paras[0].text)[:40]!r}"
            )
        self.els.append(Text(x, y, w, h, paras, anchor, name))

    def pic(self, path: Path, x, y, w, h, alt="") -> tuple[float, float, float, float]:
        """Place the picture inside the box (x, y, w, h), keeping its aspect ratio, centred."""
        if not path.exists():
            self.problems.append(f"{self.key}: missing picture {path}")
            return x, y, w, h
        iw, ih = Image.open(path).size
        s = min(w / iw, h / ih)
        pw, ph = iw * s, ih * s
        px, py = x + (w - pw) / 2, y + (h - ph) / 2
        self.els.append(Pic(path, px, py, pw, ph, alt))
        return px, py, pw, ph

    def table(self, x, y, col_w, rows, size=14):
        t = Table(x, y, col_w, rows, size)
        for r in rows:
            cells = [[P(c, size=size, after=0)] for c in r]
            t.row_h.append(
                max(text_height(c, cw - 0.24) for c, cw in zip(cells, col_w, strict=True)) + 0.2
            )
        if y + sum(t.row_h) > 6.95:
            self.problems.append(
                f"{self.key}: table ends at {y + sum(t.row_h):.2f} in (limit 6.95)"
            )
        self.els.append(t)
        return sum(t.row_h)


# ---------------------------------------------------------------- reusable pieces


def frame(key: str, title: str, tag: str | None = None, dark: bool = False) -> Slide:
    s = Slide(key, dark=dark)
    color = "FFFFFF" if dark else INK
    if tag:
        s.rect(
            MARGIN,
            0.38,
            0.35 + 0.095 * len(tag),
            0.3,
            fill=AMBER_BG if not dark else INK2,
            radius=0.15,
        )
        s.text(
            MARGIN,
            0.38,
            0.35 + 0.095 * len(tag),
            0.3,
            P(tag, 12, AMBER_DK if not dark else AMBER, True, align="c", after=0),
            "m",
        )
        top = 0.78
    else:
        top = 0.5
    s.text(MARGIN, top, W - 2 * MARGIN, 0.95, P(title, 26, color, True, after=0), "t", name="title")
    return s


def footer(s: Slide, n: int, total: int) -> None:
    s.text(
        MARGIN,
        7.08,
        6,
        0.25,
        P(
            f"airq-iot · {SECTIONS.get(s.key, 'Yedek')}",
            11,
            ON_DARK_MUTED if s.dark else MUTED,
            after=0,
        ),
    )
    s.text(
        W - MARGIN - 1.5,
        7.08,
        1.5,
        0.25,
        P(f"{n} / {total}", 11, ON_DARK_MUTED if s.dark else MUTED, align="r", after=0),
    )


def card(s: Slide, x, y, w, h, fill=CARD, line=LINE) -> None:
    s.rect(x, y, w, h, fill=fill, line=line, radius=0.12)


def why_box(s: Slide, x, y, w, h, body: str, size: float = 14) -> None:
    """The 'Neden?' box of TALIMAT 12.1: one or two sentences, a number when there is one."""
    card(s, x, y, w, h, fill=AMBER_BG, line="F2D9A0")
    s.text(x + 0.2, y + 0.14, w - 0.4, 0.28, P("NEDEN?", 12, AMBER_DK, True, after=0))
    s.text(x + 0.2, y + 0.44, w - 0.4, h - 0.56, P(body, size, TEXT, after=0))


def stat(
    s: Slide,
    x,
    y,
    w,
    h,
    value: str,
    label: str,
    color: str = BLUE,
    vsize: float = 34,
    dark: bool = False,
    lsize: float = 13,
) -> None:
    card(s, x, y, w, h, fill=INK2 if dark else CARD, line=INK2 if dark else LINE)
    s.text(
        x + 0.12,
        y + 0.12,
        w - 0.24,
        vsize * 1.25 / 72 + 0.02,
        P(value, vsize, color, True, align="l", after=0),
        "t",
    )
    top = y + 0.12 + vsize * 1.25 / 72 + 0.04
    s.text(
        x + 0.12,
        top,
        w - 0.24,
        y + h - top - 0.08,
        P(label, lsize, ON_DARK_MUTED if dark else MUTED, after=0),
        "t",
    )


def chip(
    s: Slide,
    x,
    y,
    label: str,
    fill: str,
    color: str = "FFFFFF",
    w: float | None = None,
    h: float = 0.32,
    size=12,
) -> float:
    w = w or (0.3 + 0.1 * len(label))
    s.rect(x, y, w, h, fill=fill, radius=h / 2)
    s.text(x, y, w, h, P(label, size, color, True, align="c", after=0), "m")
    return w


def figure(s: Slide, path: Path, x, y, w, h, alt: str, caption: str | None = None) -> None:
    card(s, x, y, w, h)
    ch = 0.3 if caption else 0
    s.pic(path, x + 0.12, y + 0.12, w - 0.24, h - 0.24 - ch, alt)
    if caption:
        s.text(x + 0.2, y + h - 0.36, w - 0.4, 0.26, P(caption, 11, MUTED, italic=True, after=0))


# ---------------------------------------------------------------- the "whole project" slides
# (dataset, MQTT topics, a measurement's journey, model inputs, warning rule, demo, command path)


def flow(s: Slide, y: float, h: float, items: list[tuple[str, str, str]], size: float = 13) -> None:
    """A left-to-right row of cards joined by arrows: (head, body, colour)."""
    n = len(items)
    gap = 0.3
    bw = (W - 2 * MARGIN - gap * (n - 1)) / n
    for i, (head, body, col) in enumerate(items):
        x = MARGIN + i * (bw + gap)
        card(s, x, y, bw, h)
        chip(s, x + 0.12, y + 0.12, head, col, w=min(bw - 0.24, 0.3 + 0.105 * len(head)), h=0.3)
        s.text(x + 0.12, y + 0.5, bw - 0.24, h - 0.58, P(body, size, TEXT, after=0))
        if i < n - 1:
            s.text(
                x + bw, y + h / 2 - 0.2, gap, 0.4, P("›", 22, MUTED, True, align="c", after=0), "m"
            )


def slide_dataset() -> Slide:
    s = frame(
        "3a",
        "Veri seti: {{nDataStations}} istasyon, 4 yıl, saatlik; her satır bir istasyonun bir saati ({{nDataRows}} satır)",
    )
    hdr = ["Sütun", "Birim", "Ne ölçer", "Eksik", "Projede rolü"]
    rows = [
        ["**PM2.5**", "µg/m³", "İnce partikül", "{{nMissPmTwoFive}} %", "**hedef** ve geçmişi"],
        ["PM10", "µg/m³", "Kaba partikül", "{{nMissPmTen}} %", "girdi (yalnızca ≤ t)"],
        ["SO₂", "µg/m³", "Kükürt dioksit", "{{nMissSoTwo}} %", "girdi"],
        ["NO₂", "µg/m³", "Azot dioksit", "{{nMissNoTwo}} %", "girdi"],
        ["CO", "µg/m³", "Karbon monoksit", "{{nMissCo}} %", "girdi"],
        ["O₃", "µg/m³", "Ozon", "{{nMissOThree}} %", "girdi"],
        ["TEMP", "°C", "Sıcaklık", "{{nMissTemp}} %", "meteoroloji girdisi"],
        ["PRES", "hPa", "Basınç", "{{nMissPres}} %", "meteoroloji girdisi"],
        ["DEWP", "°C", "Çiy noktası (nem)", "{{nMissDewp}} %", "meteoroloji girdisi"],
        ["RAIN", "mm", "Yağış", "{{nMissRain}} %", "meteoroloji girdisi"],
        ["WSPM", "m/s", "Rüzgâr hızı", "{{nMissWspm}} %", "meteoroloji girdisi"],
        ["wd", "16 yön", "Rüzgâr yönü", "—", "sin ve cos olarak"],
    ]
    s.table(MARGIN, 1.62, [1.05, 0.95, 2.35, 0.95, 2.45], [hdr, *rows], size=12)
    x = 9.55
    stat(
        s,
        x,
        1.62,
        3.18,
        1.2,
        "{{nDataRows}}",
        "satır: {{nDataStations}} istasyon × {{nDataHours}} saat",
        BLUE,
        30,
    )
    stat(
        s,
        x,
        2.95,
        3.18,
        1.2,
        "{{nDataMissingPct}} %",
        "PM2.5 eksik; diğer sütunlar tabloda",
        AMBER_DK,
        30,
    )
    s.text(
        x,
        4.3,
        3.18,
        0.95,
        P(
            "Her satır ayrıca zaman damgası (yıl, ay, gün, saat) ve istasyon adı taşır. Kaynak: UCI #501 [R8d][R8]",
            12,
            MUTED,
            after=0,
        ),
    )
    why_box(
        s,
        x,
        5.3,
        3.18,
        1.62,
        "Fiziksel sensörümüz yok; gerçek ölçüm, 12 istasyon (komşu ablasyonu) ve gerçek haze olayları var. Sentetik veri bunları taşımaz.",
        12,
    )
    return s


def slide_topics() -> Slide:
    s = frame("5a", "MQTT konu ağacı: her mesajın kendi konusu, güvence düzeyi ve sahibi var")
    hdr = ["Konu", "Yayınlayan", "Abone", "QoS", "Retained", "İçerik"]
    rows = [
        ["`airq/raw/{istasyon}/telemetry`", "cihaz", "edge", "1", "hayır", "ham ölçüm (JSON)"],
        [
            "`airq/edge/{istasyon}/telemetry`",
            "edge",
            "ingest, tahminci",
            "1",
            "hayır",
            "doğrulanmış ölçüm + kalite bayrakları",
        ],
        [
            "`airq/{istasyon}/status`",
            "cihaz (LWT)",
            "ingest, tahminci",
            "1",
            "**evet**",
            "online / offline",
        ],
        [
            "`airq/{istasyon}/heartbeat`",
            "cihaz",
            "izleyen yok",
            "0",
            "hayır",
            "“yaşıyorum” (kopmayı LWT bildirir)",
        ],
        [
            "`airq/warnings/{istasyon}`",
            "tahminci",
            "dış abone",
            "1",
            "hayır",
            "uyarı: ufuk, eşik, tahmin, δ",
        ],
        [
            "`airq/cmd/{hedef}`",
            "kontrol (API)",
            "cihaz, filo, edge",
            "1",
            "hayır",
            "senaryo komutu",
        ],
        [
            "`airq/cmd/ack/{hedef}`",
            "cihaz, filo, edge",
            "API, ingest",
            "1",
            "hayır",
            "komutun onayı",
        ],
        ["`airq/edge/stats`", "edge", "ingest", "0", "hayır", "süzme istatistiği"],
    ]
    s.table(MARGIN, 1.6, [3.45, 1.75, 1.95, 0.6, 1.0, 3.38], [hdr, *rows], size=12)
    why_box(
        s,
        MARGIN,
        5.6,
        W - 2 * MARGIN,
        1.3,
        "QoS ve retained her konu için tek dosyada tanımlı. Durum mesajı retained: yeni abone son durumu hemen görür. Her bileşen kendi MQTT kullanıcısıyla girer ve yalnızca kendi konularına yazıp okuyabilir (6 rol).",
        14,
    )
    return s


def slide_journey() -> Slide:
    s = frame("5b", "Bir ölçümün yolculuğu: cihazdan panodaki uyarıya, 6 durak")
    card(s, MARGIN, 1.6, 5.15, 3.05)
    s.text(
        MARGIN + 0.18,
        1.7,
        4.8,
        0.3,
        P("Cihazın yayınladığı mesaj (biçim örneği)", 13, INK, True, after=0),
    )
    js = (
        '{"device_id": "dev-Dongsi", "station": "Dongsi",\n'
        ' "seq": 18, "schema_version": 1,\n'
        ' "ts": "2016-12-20T08:00:00",\n'
        ' "sent_at": "2026-12-06T22:08:11.512",\n'
        ' "pm25": 325.0, "pm10": 371.0, "so2": 13.0,\n'
        ' "no2": 99.0, "co": 7600.0, "o3": 2.0,\n'
        ' "temp": -3.2, "pres": 1025.0, "dewp": -3.7,\n'
        ' "rain": 0.0, "wd": "E", "wspm": 1.0}'
    )
    s.text(
        MARGIN + 0.18,
        2.05,
        4.85,
        2.0,
        [P(line, 12, TEXT, font=MONO, after=0) for line in js.split("\n")],
    )
    s.text(
        MARGIN + 0.18,
        4.1,
        4.85,
        0.5,
        P(
            "Ölçümler gerçek bir satırdan; `seq` ve `sent_at` örnektir.",
            11,
            MUTED,
            italic=True,
            after=0,
        ),
    )
    stat(
        s,
        MARGIN,
        4.8,
        5.15,
        1.0,
        "{{nLatDbMedian}} ms",
        "cihazdan veritabanına medyan gecikme",
        TEAL_DK,
        28,
        lsize=12,
    )
    steps = [
        (
            "Cihaz",
            "Satırı JSON yapar; `seq` ve `sent_at` ekler; `airq/raw/...`'a QoS 1 ile yayınlar",
            BLUE,
        ),
        (
            "Edge",
            "5 kuralla denetler; bozuk değer `null` olur, `quality_flags` eklenir; `airq/edge/...`",
            TEAL_DK,
        ),
        ("Ingest", "`(istasyon, ts)` anahtarıyla SQLite'a yazar; tekrar satır eklemez", RED),
        (
            "Tahminci",
            "Komşuların aynı saat ölçümünü en çok 500 ms bekler; `build_features` ile 1/6/24 saat tahmin eder",
            PURPLE,
        ),
        (
            "Uyarı",
            "Tahmin > eşik − δ ise uyarı üretir, kaydeder, `airq/warnings/...`'e yayınlar",
            AMBER_DK,
        ),
        ("API ve pano", "Pano yalnızca API'den okur; kartta tahmin ve UYARI rozeti görünür", INK2),
    ]
    for i, (head, body, col) in enumerate(steps):
        y = 1.6 + i * 0.7
        card(s, 6.0, y, 6.73, 0.62)
        s.rect(6.12, y + 0.1, 0.42, 0.42, fill=col, oval=True)
        s.text(
            6.12, y + 0.1, 0.42, 0.42, P(str(i + 1), 14, "FFFFFF", True, align="c", after=0), "m"
        )
        s.text(6.65, y + 0.03, 1.3, 0.56, P(head, 13, INK, True, after=0), "m")
        s.text(7.9, y + 0.03, 4.75, 0.56, P(body, 12, TEXT, after=0), "m")
    why_box(
        s,
        MARGIN,
        5.95,
        W - 2 * MARGIN,
        1.0,
        "Her durak ayrı süreç ve MQTT ile bağlı: biri çökerse diğerleri sürer; mesaj kaybolmaz (QoS 1), tekrar zararsız (idempotent kayıt).",
        13,
    )
    return s


def slide_model() -> Slide:
    s = frame(
        "6b",
        "Tahmin modeli: {{nFeatTotal}} girdi, 3 ufuk (1, 6, 24 saat), her ufuk için ayrı LightGBM",
    )
    hdr = ["Girdi grubu", "Adet", "İçeriği"]
    rows = [
        [
            "PM2.5 geçmişi",
            "{{nFeatLags}}",
            "0, 1, 2, 3, 6, 12, 24, 48, 72, 168 saat önceki değerler",
        ],
        ["Diğer kirleticiler", "{{nFeatCopoll}}", "PM10, NO₂, CO, O₃, SO₂; 0, 1, 3, 24 saat önce"],
        [
            "Kayan pencere",
            "{{nFeatRolling}}",
            "son 3, 6, 24, 72 saatin ortalama, std, min, maks; değişim",
        ],
        ["Meteoroloji", "{{nFeatMeteo}}", "sıcaklık, basınç, nem, yağış, rüzgâr; gecikmeli"],
        ["Takvim", "{{nFeatCalendar}}", "saat, hafta günü, ay (sin/cos), hafta sonu"],
        ["Veri kalitesi", "{{nFeatQuality}}", "“bu değer eksikti” bayrakları"],
        [
            "Komşu istasyonlar",
            "{{nFeatNeighbors}}",
            "diğer 11 istasyonun PM2.5 ortalaması, medyanı, min, maks, eğimi",
        ],
        ["İstasyon kimliği", "1", "kategorik"],
    ]
    s.table(MARGIN, 1.6, [2.3, 0.75, 5.1], [hdr, *rows], size=12)
    x = 9.0
    cards = [
        ("Çıkış", "t+1, t+6, t+24 saat sonrasının PM2.5 değeri (µg/m³)", BLUE),
        (
            "Model",
            "LightGBM: öğrenme hızı 0,05, 63 yaprak, erken durdurma; Optuna ile {{nOptunaTrials}} deneme",
            TEAL_DK,
        ),
        (
            "Karşılaştırma",
            "persistence (ŷ = PM2.5(t)), tek istasyon LightGBM, komşulu LightGBM",
            PURPLE,
        ),
        ("Belirsizlik", "q10, q50 ve q90 kuantil modelleri (RQ4)", AMBER_DK),
    ]
    for i, (head, body, col) in enumerate(cards):
        y = 1.6 + i * 1.02
        card(s, x, y, 3.73, 0.94)
        chip(s, x + 0.12, y + 0.1, head, col, w=min(3.4, 0.3 + 0.105 * len(head)), h=0.28)
        s.text(x + 0.12, y + 0.42, 3.5, 0.5, P(body, 12, TEXT, after=0))
    why_box(
        s,
        MARGIN,
        5.85,
        W - 2 * MARGIN,
        1.1,
        "Özellikler tek fonksiyonda (`build_features`); eğitimde ve canlı sistemde aynı kod çalışır (parite testi). Hiçbir girdi t anından sonrasına bakmaz: sızıntı yok.",
        13,
    )
    return s


def slide_warning() -> Slide:
    s = frame(
        "6c", "Erken uyarı kuralı: tahmin eşiğin δ altına inince uyar; δ'yı doğrulama verisi seçer"
    )
    flow(
        s,
        1.6,
        1.25,
        [
            ("1 · Tahmin", "ŷ(t+h) her saat, h = 1, 6, 24", BLUE),
            ("2 · Kural", "ŷ > eşik − δ ise uyar (eşik 75 ve 150 µg/m³)", TEAL_DK),
            ("3 · Uyarı", "kaydedilir ve yayınlanır; {{nCooldownH}} saat soğuma", RED),
        ],
        16,
    )
    blocks = [
        (
            "δ nasıl seçilir",
            "0, 5, 10, 15, 20, 30, 40 ızgarasından doğrulamada F2'yi en yükseği yapan; test'e bakılmaz",
        ),
        (
            "Neden F2 (β = {{nBeta}})",
            "Olay kaçırmak (sağlık riski) yanlış alarmdan pahalı; F2 duyarlılığa ağırlık verir",
        ),
        (
            "Neyi olay sayarız",
            "Haze: en az {{nHazeMinStations}} istasyonda 150 µg/m³ üstü, en az {{nHazeMinHours}} saat; test yılında {{nEventsHaze}} epizot",
        ),
        (
            "Belirsizlik",
            "q90 tabanlı uyarı duyarlılığı artırır, yanlış alarmı da artırır (RQ4); hedef kapsama {{nTargetCoverage}}",
        ),
    ]
    for i, (head, body) in enumerate(blocks):
        x = MARGIN + (i % 2) * 6.15
        y = 3.05 + (i // 2) * 1.35
        card(s, x, y, 5.98, 1.25)
        s.text(x + 0.2, y + 0.1, 5.6, 0.3, P(head, 14, INK, True, after=0))
        s.text(x + 0.2, y + 0.45, 5.6, 0.78, P(body, 14, TEXT, after=0))
    why_box(
        s,
        MARGIN,
        5.85,
        W - 2 * MARGIN,
        1.1,
        "δ payı, modelin tepeleri küçük tahmin etmesini telafi eder; yalnızca doğrulamada seçilir. Demoda uyarı gerçek haze'den {{nScnHazeLead}} saat önce çıkar.",
        13,
    )
    return s


def slide_demo_arch() -> Slide:
    s = frame(
        "7a", "Demo nasıl çalışıyor: tek komutla 7 süreç; veriyi MQTT taşır, pano API'den okur"
    )
    procs = [
        ("1 · Broker", "Mosquitto; 6 rol, konu başına izin", INK2),
        ("2 · Filo", "12 sanal cihaz, gerçek kaydı oynatır", BLUE),
        ("3 · Edge", "5 kuralla veri kalitesi", TEAL_DK),
        ("4 · Ingest", "SQLite'a idempotent kayıt", RED),
        ("5 · Tahminci", "1/6/24 saat tahmin ve uyarı", PURPLE),
        ("6 · API", "FastAPI; okuma serbest, komut anahtarlı", AMBER_DK),
        ("7 · Pano", "Streamlit; yalnızca API'den okur", INK2),
    ]
    for i, (head, body, col) in enumerate(procs):
        col_i, row_i = (i % 4, i // 4)
        bw = (W - 2 * MARGIN - 3 * 0.2) / 4
        x = MARGIN + col_i * (bw + 0.2)
        y = 1.6 + row_i * 1.45
        card(s, x, y, bw, 1.3)
        chip(s, x + 0.15, y + 0.14, head, col, w=min(bw - 0.3, 0.3 + 0.115 * len(head)), h=0.32)
        s.text(x + 0.15, y + 0.58, bw - 0.3, 0.68, P(body, 13, TEXT, after=0))
    bx = MARGIN + 3 * ((W - 2 * MARGIN - 0.6) / 4 + 0.2)
    bw = (W - 2 * MARGIN - 0.6) / 4
    card(s, bx, 1.6 + 1.45, bw, 1.3, fill=AMBER_BG, line="F2D9A0")
    s.text(
        bx + 0.15,
        1.6 + 1.45 + 0.12,
        bw - 0.3,
        1.1,
        [
            P("Başlatma", 12, AMBER_DK, True, after=2),
            P(
                "`fullbaslat.ps1`: ortamı kurar, veriyi ve modeli indirir, hepsini açar",
                12,
                TEXT,
                after=0,
            ),
        ],
    )
    s.text(
        MARGIN,
        4.6,
        W - 2 * MARGIN,
        1.2,
        [
            P(
                "**Veri:** Aralık 2016'dan test yılının sonuna kadar gerçek kayıt, saniyede bir saat hızıyla (3600×); sonunda başa sarar",
                14,
                bullet=True,
            ),
            P(
                "**Isınma:** tahmin için geçmiş gerekir; yaklaşık 1 dakika sonra demo duraklar; Devam ya da Planlı akışı başlat düğmesi",
                14,
                bullet=True,
            ),
            P(
                "**Pano:** 12 istasyon kartı (ölçüm, tahmin, uyarı rozeti), ağ görünümü, uyarılar, sistem sağlığı, Senaryo Kontrol",
                14,
                bullet=True,
                after=0,
            ),
        ],
    )
    why_box(
        s,
        MARGIN,
        5.85,
        W - 2 * MARGIN,
        1.1,
        "Fiziksel sensörümüz yok ama gerçek haze kayıtları var: ölçümleri sanal cihazlarla aynı protokolle yeniden oynatırız. Süreçler ayrı olduğu için gerçek dağıtımdaki gibi davranır.",
        13,
    )
    return s


def slide_command() -> Slide:
    s = frame(
        "7b",
        "Senaryo Kontrol: komut da MQTT'den geçer; cihaz uygular, ack ile yanıtlar",
    )
    flow(
        s,
        1.6,
        1.5,
        [
            ("Pano", "düğme ya da form", INK2),
            ("API", "`POST /control/...`; API anahtarı ister", AMBER_DK),
            ("Broker", "`airq/cmd/...`; yalnızca `control` rolü yazar", TEAL_DK),
            ("Cihaz / edge", "komutu uygular", BLUE),
            ("Onay", "`airq/cmd/ack/...` ile yanıt, panoya döner", RED),
        ],
        12,
    )
    hdr = ["Ne yapılabilir", "Seçenekler"]
    rows = [
        [
            "**Müdahale** (bir istasyon ya da hepsi)",
            "sabitle, ekle, çarp, rampa, sensör hatası (sıçrama, takılma, kesinti), cihazı düşür, kayıtlı veriye dön",
        ],
        ["**Ağ bozulması**", "mesaj kaybı, gecikme, jitter, sıra bozma"],
        ["**Edge filtresi**", "açık ya da kapalı: farkı aynı koşuda ölçer"],
        ["**Hız**", "duraklat, devam, 3600× ya da 60× (gerçekçi)"],
        ["**Hazır senaryolar**", "4 planlı akış + 3 ek; her birinin hipotezi önceden yazılı"],
    ]
    s.table(MARGIN, 3.3, [3.6, 8.53], [hdr, *rows], size=12)
    why_box(
        s,
        MARGIN,
        5.85,
        W - 2 * MARGIN,
        1.1,
        "Kontrol yolu da IoT'nin kendi kanalı: ayrı bir yan kapı yok. Fiziksel sınır dışı değer reddedilir; denemek için “Hatalı girdi testi” açıkça işaretlenir.",
        13,
    )
    return s


def slide_overview() -> Slide:
    s = frame(
        "1a",
        "Projemiz: hava kalitesini izleyen, PM2.5'i önceden tahmin edip uyaran bir IoT sistemi",
    )
    flow(
        s,
        1.75,
        1.75,
        [
            ("Ölçüm", "12 sanal cihaz, gerçek Pekin ölçümlerini yayınlar", BLUE),
            ("İletim", "MQTT ile saat saat akar", TEAL_DK),
            ("Denetim", "Edge bozuk değeri yakalar; SQLite'a yazılır", RED),
            ("Tahmin", "LightGBM 1, 6 ve 24 saat sonrasını tahmin eder", PURPLE),
            ("Uyarı", "Eşik aşılacaksa önceden uyarır; panoda görünür", AMBER_DK),
        ],
        14,
    )
    s.text(MARGIN, 3.85, 8, 0.35, P("Sunumun sırası", 18, INK, True, after=0))
    parts = [
        ("1", "Veri seti ve ön işleme", "sütunlar, satırlar, neyi nasıl kullandık", BLUE),
        ("2", "IoT", "hangi teknoloji, ne işe yarıyor", TEAL_DK),
        ("3", "Makine öğrenmesi", "ne kullandık, neden, ne sonuç aldık", PURPLE),
        ("4", "Canlı demo", "sistem çalışırken", RED),
        ("5", "Ağ testleri ve sonuç", "ağ bozulunca ne oldu, neyi yapamadık", AMBER_DK),
    ]
    for i, (n, head, body, col) in enumerate(parts):
        y = 4.3 + i * 0.5
        s.rect(MARGIN, y, 0.4, 0.4, fill=col, oval=True)
        s.text(MARGIN, y, 0.4, 0.4, P(n, 14, "FFFFFF", True, align="c", after=0), "m")
        s.text(MARGIN + 0.55, y, 2.7, 0.4, P(head, 15, INK, True, after=0), "m")
        s.text(MARGIN + 3.3, y, 4.3, 0.4, P(body, 14, MUTED, after=0), "m")
    why_box(
        s,
        8.6,
        3.85,
        4.13,
        2.95,
        "Fiziksel sensörümüz yok; gerçek kayıtlı ölçümleri sanal cihazlarla yeniden oynatıyoruz (emülasyon). Asıl soru: sensör ağı bozulursa tahmin ve uyarı hâlâ çalışır mı?",
        16,
    )
    return s


def slide_preprocessing() -> Slide:
    s = frame(
        "3b",
        "Veri ön işleme: yalnızca geçmişe bakan 6 adım; verinin tamamı zaman sırasıyla kullanılır",
    )
    steps = [
        (
            "Birleştirme",
            "12 dosya tek tabloya; yıl, ay, gün, saat tek zaman damgası; sıra no atılır",
            BLUE,
        ),
        ("Tam saatlik takvim", "Her istasyonda eksik saat boş satır olarak eklenir", TEAL_DK),
        ("Rüzgâr yönü", "16 yön harfi sin ve cos sayılarına çevrilir", PURPLE),
        ("Eksik bayrağı", "Doldurmadan önce “bu değer eksikti” sütunu tutulur", RED),
        (
            "Doldurma",
            "Yalnızca önceki saatten ileriye, en çok {{nFfillLimit}} saat; uzun boşluk boş kalır",
            AMBER_DK,
        ),
        (
            "Hedef",
            "Ölçülen PM2.5 hiç doldurulmaz; hedefi olmayan satır eğitim ve testten çıkar",
            INK2,
        ),
    ]
    for i, (head, body, col) in enumerate(steps):
        y = 1.65 + i * 0.69
        card(s, MARGIN, y, 8.1, 0.62)
        s.rect(MARGIN + 0.12, y + 0.1, 0.42, 0.42, fill=col, oval=True)
        s.text(
            MARGIN + 0.12,
            y + 0.1,
            0.42,
            0.42,
            P(str(i + 1), 14, "FFFFFF", True, align="c", after=0),
            "m",
        )
        s.text(MARGIN + 0.68, y + 0.03, 2.0, 0.56, P(head, 14, INK, True, after=0), "m")
        s.text(MARGIN + 2.75, y + 0.03, 5.25, 0.56, P(body, 13, TEXT, after=0), "m")
    x = 8.95
    s.text(x, 1.65, 3.78, 0.3, P("Verinin neresini kullandık", 15, INK, True, after=0))
    for i, (value, label, col) in enumerate(
        [
            ("{{nRowsTrain}}", "eğitim satırı (%{{nShareTrain}}): model öğrenir", BLUE),
            ("{{nRowsVal}}", "doğrulama satırı (%{{nShareVal}}): ayar ve eşik seçimi", AMBER_DK),
            ("{{nRowsTest}}", "test satırı (%{{nShareTest}}): yalnızca son ölçüm", TEAL_DK),
        ]
    ):
        stat(s, x, 2.05 + i * 1.25, 3.78, 1.15, value, label, col, 28, lsize=12)
    why_box(
        s,
        MARGIN,
        5.95,
        W - 2 * MARGIN,
        1.0,
        "Gerçek sistem geleceği bilmez: ileriye bakan doldurma ya da tüm veride ölçekleme sızıntıdır. Ağaç modeli ölçekleme istemez; satır silmedik, aykırı değer atmadık.",
        13,
    )
    return s


def slide_results() -> Slide:
    s = frame(
        "8a",
        "Sonuç: LightGBM, persistence'tan 1, 6, 24 saatte %{{nImprMtwobHOne}}, %{{nImprMtwobHSix}}, %{{nImprMtwobHTwentyFour}} daha az hata yapıyor",
    )
    hdr = [
        "Model (test yılı)",
        "RMSE 1 sa",
        "RMSE 6 sa",
        "RMSE 24 sa",
        "R² 1 sa",
        "R² 6 sa",
        "R² 24 sa",
    ]
    models = [
        ("Persistence (ŷ = şimdiki değer)", "Persist"),
        ("Mevsimsel naif", "Seasonal"),
        ("Ridge regresyon", "Ridge"),
        ("LightGBM, tek istasyon", "Mone"),
        ("LightGBM, 3 komşu", "Mtwoa"),
        ("**LightGBM, 11 komşu (demodaki)**", "Mtwob"),
    ]
    rows = [
        [name]
        + [f"{{{{nRmse{k}{h}}}}}" for h in ("HOne", "HSix", "HTwentyFour")]
        + [f"{{{{nRTwo{k}{h}}}}}" for h in ("HOne", "HSix", "HTwentyFour")]
        for name, k in models
    ]
    s.table(MARGIN, 1.75, [4.05, 1.4, 1.4, 1.4, 1.29, 1.29, 1.3], [hdr, *rows], size=15)
    s.text(
        MARGIN,
        5.2,
        W - 2 * MARGIN,
        0.6,
        P(
            "RMSE: tipik hata büyüklüğü (µg/m³), küçük olan iyi. R²: 1'e yakın iyi, 0'ın altı ortalamayı söylemekten kötü. 1 saatte 3 komşu, 11 komşudan çok az iyi.",
            13,
            MUTED,
            after=0,
        ),
    )
    why_box(
        s,
        MARGIN,
        5.95,
        W - 2 * MARGIN,
        1.0,
        "Persistence güçlü bir rakip: onu geçmeyen model işe yaramaz. Her ufukta geçtik, ama 24 saatte R² düşük: uzun ufuk zor ve bunu olduğu gibi raporluyoruz.",
        13,
    )
    return s


# footer label of each slide, and the order of the talk
SECTIONS = {
    **dict.fromkeys(["1", "1a"], "Proje"),
    **dict.fromkeys(["3a", "3b"], "1 · Veri seti ve ön işleme"),
    **dict.fromkeys(["4", "6a-1"], "2 · IoT"),
    **dict.fromkeys(["6b", "6c", "6a-2", "8a", "9"], "3 · Makine öğrenmesi"),
    **dict.fromkeys(["7"], "4 · Canlı demo"),
    **dict.fromkeys(["10", "12", "13"], "5 · Ağ testleri ve sonuç"),
}
ORDER = [
    # the short talk (15 slides): project, data, IoT, ML and its results, demo, network, result
    "1", "1a", "3a", "3b", "4", "6a-1", "6b", "6c", "6a-2", "8a", "9", "7", "10", "12", "13",
    # backups, opened only when asked
    "2", "3", "6", "5", "5a", "5b", "7a", "7b", "8", "10a", "11",
    "B1", "B2", "B3", "B4", "B5", "B6", "B7",
]  # fmt: skip


# ---------------------------------------------------------------- the deck


def build() -> list[Slide]:
    sl: list[Slide] = []

    # 1 ----------------------------------------------------------- title
    s = Slide("1", dark=True)
    s.text(
        0.8,
        0.8,
        8,
        0.35,
        P("Nesnelerin İnterneti · İstanbul Medeniyet Üniversitesi", 15, AMBER, True, after=0),
    )
    s.text(
        0.8,
        1.55,
        7.6,
        1.9,
        P("IoT tabanlı hava kalitesi izleme", 46, "FFFFFF", True, after=0),
        name="title",
    )
    s.text(
        0.8,
        3.55,
        7.4,
        1.2,
        P(
            "PM2.5 tahmini ve erken uyarı: ağ ve veri kalitesi bozulduğunda ne olur?",
            22,
            "CFE3EA",
            after=0,
        ),
    )
    s.text(0.8, 5.3, 7, 0.4, P("Orhan Akbaba · Furkan Topçu", 20, "FFFFFF", True, after=0))
    s.text(0.8, 5.75, 7, 0.35, P("Bilgisayar Mühendisliği", 15, ON_DARK_MUTED, after=0))
    s.text(0.8, 6.6, 7, 0.3, P("github.com/furkantopcuu/airq-iot", 14, ON_DARK_MUTED, after=0))
    for i, (v, lab) in enumerate(
        [
            ("{{nDataStations}}", "istasyon, sanal cihaz olarak"),
            ("{{nDataHours}}", "saatlik gerçek ölçüm (Pekin)"),
            ("4", "araştırma sorusu"),
        ]
    ):
        stat(s, 9.0, 1.15 + i * 1.95, 3.7, 1.7, v, lab, AMBER, 44, dark=True, lsize=16)
    sl.append(s)

    # 2 ----------------------------------------------------------- problem
    s = frame("2", "PM2.5'i önceden bilmek, ölçümün ağdan sağlıklı gelmesine bağlıdır")
    rows = [
        (
            "1",
            BLUE,
            "Düşük maliyetli sensör ağları",
            "PM2.5 izlemesi giderek bu ağlara dayanıyor [R4][R1]",
        ),
        ("2", TEAL_DK, "Tahmin ve erken uyarı", "Maruziyeti azaltan kararlar için gerekli [R3]"),
        (
            "3",
            RED,
            "Hat bozulur",
            "Sensörler kayar, takılır, sıçrar [R22][R21]; mesajlar kaybolur, gecikir, bir cihaz susar",
        ),
        (
            "4",
            PURPLE,
            "Ölçülmeyen halka",
            "Çoğu çalışma temiz, arşivlenmiş veride model karşılaştırır; ölçümü taşıyan IoT hattı ölçülmez",
        ),
    ]
    for i, (n, col, head, body) in enumerate(rows):
        y = 1.8 + i * 1.28
        card(s, MARGIN, y, 7.5, 1.12)
        s.rect(MARGIN + 0.22, y + 0.26, 0.6, 0.6, fill=col, oval=True)
        s.text(MARGIN + 0.22, y + 0.26, 0.6, 0.6, P(n, 22, "FFFFFF", True, align="c", after=0), "m")
        s.text(MARGIN + 1.05, y + 0.12, 6.3, 0.34, P(head, 18, INK, True, after=0))
        s.text(MARGIN + 1.05, y + 0.48, 6.3, 0.6, P(body, 14, TEXT, after=0))
    s.rect(8.5, 1.8, 4.23, 4.96, fill=INK, radius=0.12)
    s.text(
        8.85,
        2.1,
        3.55,
        2.6,
        P("Model iyi olsa bile hat bozulursa uyarı çalışır mı?", 30, "FFFFFF", True, after=0),
        "t",
    )
    s.text(
        8.85,
        5.0,
        3.55,
        1.5,
        P(
            "Taramamızda bunu tahmin metrikleriyle aynı düzenekte ölçen bir hava kalitesi çalışması bulamadık.",
            14,
            ON_DARK_MUTED,
            after=0,
        ),
    )
    sl.append(s)

    # 3 ----------------------------------------------------------- RQ and contributions
    s = frame("3", "Dört soru, üç katkı: tahmini ve IoT hattını aynı düzenekte ölçtük")
    rqs = [
        (
            "RQ1",
            "Tahmin",
            BLUE,
            "Komşu istasyonlar 1, 6 ve 24 saatte tahmine ne kadar yardım eder?",
        ),
        ("RQ2", "Erken uyarı", TEAL_DK, "Uyarı ne kadar önceden ve ne doğrulukla çalışır?"),
        (
            "RQ3",
            "Dayanıklılık",
            RED,
            "Kayıp, gecikme, kopan cihaz ve hatalı girdi tahmini ne kadar bozar? Edge filtresi ne kadar engeller?",
        ),
        ("RQ4", "Belirsizlik", PURPLE, "Tahmin aralıkları kalibre mi?"),
    ]
    for i, (tag, head, col, body) in enumerate(rqs):
        x = MARGIN + (i % 2) * 3.95
        y = 1.8 + (i // 2) * 2.5
        card(s, x, y, 3.75, 2.3)
        chip(s, x + 0.2, y + 0.2, tag, col)
        s.text(x + 1.15, y + 0.2, 2.4, 0.32, P(head, 18, INK, True, after=0), "m")
        s.text(x + 0.2, y + 0.7, 3.35, 1.5, P(body, 17, TEXT, after=0))
    s.rect(8.65, 1.8, 4.08, 4.8, fill=INK, radius=0.12)
    s.text(8.95, 2.0, 3.5, 0.4, P("Katkılar", 20, AMBER, True, after=0))
    ks = [
        ("K1", "Sızıntısız çok ufuklu tahmin ve komşu ablasyonu"),
        ("K2", "Tahmin tabanlı erken uyarı ve öncül süre"),
        ("K3", "Ağ ve veri kalitesinin tahmine etkisi"),
    ]
    for i, (k, body) in enumerate(ks):
        y = 2.65 + i * 1.3
        chip(s, 8.95, y, k, AMBER, INK, w=0.6)
        s.text(9.75, y - 0.02, 2.8, 1.15, P(body, 16, "FFFFFF", after=0))
    sl.append(s)

    sl.append(slide_overview())
    sl.append(slide_dataset())
    sl.append(slide_preprocessing())
    sl.append(slide_results())

    # 4 ----------------------------------------------------------- architecture
    s = frame(
        "4",
        "{{nDataStations}} sanal cihaz gerçek ölçümleri MQTT ile akıtır; kenarda doğrulanır, tahmine ve uyarıya dönüşür",
    )
    figure(
        s,
        FIG / "architecture.png",
        MARGIN,
        1.75,
        7.9,
        4.95,
        "Sistem mimarisi: sanal sensörler, edge, MQTT broker, ingest, tahmin, SQLite, API ve pano",
    )
    s.text(
        8.8,
        1.75,
        3.93,
        2.7,
        [
            P(
                "**Veri yolu:** cihaz → broker → edge doğrulama → ingest (SQLite) → tahmin + uyarı → API → pano",
                14,
                bullet=True,
            ),
            P(
                "**Kontrol yolu:** `cmd`/`ack` aynı MQTT hattından cihazı, ağı ve edge filtresini canlı değiştirir",
                14,
                bullet=True,
            ),
            P("Her bileşen ayrı bir süreç", 14, bullet=True, after=0),
        ],
    )
    why_box(
        s,
        8.8,
        4.55,
        3.93,
        2.15,
        "Fiziksel sensörümüz yok ama gerçek haze olayları var: gerçek kayıtlı ölçümleri sanal cihazlarla yeniden oynatıyoruz. Bu saha çalışması değil, iz sürümlü emülasyon.",
        14,
    )
    sl.append(s)

    # 5 ----------------------------------------------------------- MQTT, QoS, edge
    s = frame(
        "5",
        "QoS 1 ve idempotent kayıt: mesaj kaybolmaz, tekrar zararsız (ölçülen tekrar oranı {{nDupRateMax}})",
    )
    cards5 = [
        (
            "MQTT",
            BLUE,
            "Sensör için hafif yayın-abone protokolü; yayıncı ile abone birbirini tanımaz [R7]",
        ),
        ("QoS 1", TEAL_DK, "“En az bir kez” teslim: kayıpta mesaj gitmez, tekrar gelebilir"),
        ("Idempotent kayıt", RED, "`(istasyon, ts)` anahtarı: aynı mesaj ikinci satır eklemez"),
        (
            "LWT + retained",
            PURPLE,
            "Cihaz çökerse broker `offline` duyurur; yeni abone son durumu görür",
        ),
    ]
    for i, (head, col, body) in enumerate(cards5):
        x = MARGIN + i * 3.06
        card(s, x, 1.75, 2.9, 2.1)
        chip(s, x + 0.18, 1.93, head, col, w=min(2.55, 0.35 + 0.105 * len(head)))
        s.text(x + 0.18, 2.4, 2.55, 1.4, P(body, 15, TEXT, after=0))
    card(s, MARGIN, 4.03, 8.9, 1.3)
    s.text(MARGIN + 0.2, 4.1, 4, 0.3, P("Edge: 5 kural", 16, INK, True, after=0))
    for i, lab in enumerate(
        ["eksik değer", "aralık dışı", "ani sıçrama", "takılı kalma", "PM2.5 ≤ PM10"]
    ):
        chip(s, MARGIN + 0.2 + i * 1.7, 4.48, lab, INK2, w=1.58, h=0.34)
    s.text(
        MARGIN + 0.2,
        4.95,
        8.5,
        0.28,
        P("Filtre açıkken güvenilmez değer `null` olur [R21][R22]", 12, MUTED, after=0),
    )
    stat(s, 9.7, 4.03, 3.03, 1.3, "{{nDupRateMax}}", "ölçülen tekrar oranı", TEAL_DK, 32)
    why_box(
        s,
        MARGIN,
        5.5,
        W - 2 * MARGIN,
        1.35,
        "QoS 0'da ağ kaybında mesaj sessizce gider ve tahmin eksik veriyle çalışır. QoS 1'in bedeli olan tekrar, kayıt anında zararsız: tüm koşularda tekrar oranı {{nDupRateMax}}.",
        15,
    )
    sl.append(s)

    sl.append(slide_topics())
    sl.append(slide_journey())

    # 6 ----------------------------------------------------------- data, leakage
    s = frame(
        "6",
        "Verinin bölünmesi zaman sırasıyla: son {{nRowsTest}} satırlık test yılını model hiç görmez",
    )
    total_w = W - 2 * MARGIN
    seg = [
        (29, "Eğitim", "{{nTrainStart}} → {{nTrainEnd}}", BLUE),
        (6, "Doğrulama", "{{nValStart}} → {{nValEnd}}", AMBER),
        (12, "Test", "{{nTestStart}} → {{nTestEnd}}", TEAL_DK),
    ]
    x = MARGIN
    for months, name, dates, col in seg:
        w = total_w * months / 47
        s.rect(x, 1.8, w - 0.04, 0.62, fill=col, radius=0.08)
        s.text(
            x,
            1.8,
            w - 0.04,
            0.62,
            P(name, 16, "FFFFFF" if col != AMBER else INK, True, align="c", after=0),
            "m",
        )
        s.text(x, 2.47, w - 0.04, 0.28, P(dates, 12, MUTED, align="c", after=0))
        x += w
    s.text(
        MARGIN,
        2.95,
        7.3,
        2.6,
        [
            P(
                "“R² = 0,99” şüphelidir: rastgele bölme ve tüm veride ölçekleme sızıntısı sonucu şişirir [R13][R17][R16]",
                16,
                bullet=True,
            ),
            P(
                "Uydurma ve ölçekleme yalnızca eğitimde; model ve eşik seçimi yalnızca doğrulamada",
                16,
                bullet=True,
            ),
            P(
                "Eksik doldurma yalnızca geçmişe bakar (en çok {{nFfillLimit}} saat); gelecekteki PM10 kullanılmaz",
                16,
                bullet=True,
            ),
            P("Önlemler birim testleriyle denetlenir", 16, bullet=True, after=0),
        ],
    )
    stat(s, 8.35, 2.95, 2.1, 1.5, "{{nObservedTrain}}", "eğitimde ölçülmüş PM2.5", BLUE, 28)
    stat(s, 10.63, 2.95, 2.1, 1.5, "{{nObservedTest}}", "testte ölçülmüş PM2.5", TEAL_DK, 28)
    s.text(
        8.35,
        4.58,
        4.38,
        0.9,
        P(
            "Test dönemine yalnızca en sonda bakılır; önce bakılsaydı sonuç olduğundan iyi görünürdü.",
            13,
            MUTED,
            after=0,
        ),
    )
    why_box(
        s,
        MARGIN,
        5.6,
        W - 2 * MARGIN,
        1.25,
        "Gerçek sistem geleceği bilmez. Test dönemi her protokol için bir kez değerlendirildi; tek istisna makalede açıkça yazılı (yeniden üretilebilirlik düzeltmesi).",
        15,
    )
    sl.append(s)

    sl.append(slide_model())
    sl.append(slide_warning())

    # 7, 8 --------------------------------------------------------- what and why
    hdr = ["Bileşen", "Neden seçtik", "Alternatif ve neden seçmedik"]
    cw = [2.35, 5.2, 4.58]
    tsize = 16
    s = frame("6a-1", "Neyi neden kullandık (1/2): IoT katmanı", "Neyi neden")
    s.table(
        MARGIN,
        1.7,
        cw,
        [
            hdr,
            [
                "**MQTT**",
                "Sensör için hafif yayın-abone; QoS, LWT ve retained hazır; cihaz kopmasını kendisi bildirir [R7]",
                "HTTP: istek-yanıt, kopmayı bildirmez. CoAP: UDP tabanlı, ekosistemi dar",
            ],
            [
                "**QoS 1 + idempotent kayıt**",
                "Kayıpta mesaj gitmez; tekrar `(istasyon, ts)` anahtarıyla zararsız. Ölçülen tekrar oranı {{nDupRateMax}}",
                "QoS 0: kayıp sessiz. QoS 2: saatlik veri için gereksiz yük",
            ],
            [
                "**LWT + retained durum**",
                "Çöken cihazı broker duyurur; yeni abone son durumu hemen görür",
                "Yalnızca heartbeat zaman aşımı: yavaş ve belirsiz",
            ],
            [
                "**Edge veri kalitesi**",
                "Bozuk değer tahmini bozar; kaynakta 5 kuralla işaretle [R21][R22]",
                "Yalnızca sunucuda doğrulama: hatalı veri ağdan geçer",
            ],
            [
                "**SQLite (WAL)**",
                "Saatte {{nDataStations}} satırlık yük; kurulum yok, tek yazıcı yeter",
                "PostgreSQL/TimescaleDB: bu ölçekte fayda yok; binlerce cihazda gerekir",
            ],
        ],
        size=tsize,
    )
    sl.append(s)
    s = frame("6a-2", "Neyi neden kullandık (2/2): tahmin ve değerlendirme", "Neyi neden")
    s.table(
        MARGIN,
        1.7,
        cw,
        [
            hdr,
            [
                "**LightGBM**",
                "Tabloda hızlı, eksik değeri işler, SHAP ile açıklanabilir; ağaç modelleri güçlü [R13][R14]",
                "LSTM/GNN: daha çok ayar, koordinat yok; karşılaştırmayı yapmadık",
            ],
            [
                "**Komşu özellikleri**",
                "Kirlilik şehirde yayılır; varsaymadık, ablasyonla ölçtük (1 sa %{{nAblKelevenHOne}}, 6 sa %{{nAblKelevenHSix}})",
                "GNN: koordinat ve süre maliyeti",
            ],
            [
                "**Kronolojik bölme**",
                "Gelecek sızıntısı olmasın; gerçek kullanımı taklit eder",
                "Rastgele K-fold: sonucu şişirir [R13][R17]",
            ],
            [
                "**F2 ve δ payı**",
                "Olay kaçırmak (sağlık riski) yanlış alarmdan pahalı; δ, tepelerin küçük tahminini telafi eder",
                "F1: iki hatayı eşit sayar. Sabit eşik (δ=0): telafi yok",
            ],
            [
                "**Optuna (TPE)**",
                "Az denemede iyi ayar; {{nOptunaTrials}} deneme yeterli (10→20 kazanç %{{nTuneGainTenTwenty}})",
                "Izgara: pahalı. Elle ayar: tekrar edilemez",
            ],
        ],
        size=tsize,
    )
    sl.append(s)

    sl.append(slide_demo_arch())
    sl.append(slide_command())

    # 9 ----------------------------------------------------------- live demo
    s = frame("7", "Canlı demo: tek komut, planlı akış yaklaşık 3 dakika")
    s.rect(MARGIN, 1.75, 4.4, 0.5, fill=INK, radius=0.1)
    s.text(
        MARGIN + 0.2,
        1.75,
        4.1,
        0.5,
        P("`fullbaslat.ps1`", 16, "FFFFFF", True, font=MONO, after=0),
        "m",
    )
    s.text(
        MARGIN + 4.6,
        1.75,
        2.3,
        0.5,
        P("sağ tık > Run with PowerShell; ısınma sonrası Devam düğmesi", 12, MUTED, after=0),
        "m",
    )
    steps = [
        ("1", "gercek_haze_replay", "Uyarı haze epizodundan {{nScnHazeLead}} saat önce çıkar"),
        ("2", "sensor_takilmasi", "Edge önce kapalı, sonra açık: filtrenin farkı"),
        ("3", "cihaz_kopmasi", "LWT devreye girer, kartlar offline olur"),
        ("4", "ag_bozulmasi", "Teslim oranı {{nScnDelivery}}, p95 gecikme {{nScnLatencyP}} ms"),
    ]
    for i, (n, name, body) in enumerate(steps):
        y = 2.4 + i * 0.78
        card(s, MARGIN, y, 6.9, 0.68)
        s.rect(MARGIN + 0.15, y + 0.11, 0.46, 0.46, fill=[BLUE, TEAL_DK, RED, PURPLE][i], oval=True)
        s.text(
            MARGIN + 0.15, y + 0.11, 0.46, 0.46, P(n, 16, "FFFFFF", True, align="c", after=0), "m"
        )
        s.text(
            MARGIN + 0.8,
            y + 0.04,
            2.75,
            0.6,
            P(f"`{name}`", 14, INK, True, font=MONO, after=0),
            "m",
        )
        s.text(MARGIN + 3.5, y + 0.04, 3.3, 0.6, P(body, 14, TEXT, after=0), "m")
    s.text(
        MARGIN,
        5.45,
        6.9,
        0.5,
        P(
            "**Serbest test:** jüri istasyon ve değer seçer; geçersiz değer reddedilir; “Sıfırla” temiz duruma döner.",
            14,
            after=0,
        ),
    )
    figure(
        s,
        SHOTS / "01_canli_izleme.jpg",
        7.75,
        1.75,
        4.98,
        2.4,
        "Canlı izleme panosu: 12 istasyon kartı",
    )
    card(s, 7.75, 4.3, 4.98, 1.4)
    s.text(7.95, 4.4, 4.6, 0.3, P("Yedek plan", 14, INK, True, after=0))
    s.text(
        7.95,
        4.75,
        4.6,
        0.9,
        P(
            "`--offline` kayıtlı koşu · demo GIF · ekran görüntüleri · yedek video",
            14,
            MUTED,
            after=0,
        ),
    )
    why_box(
        s,
        MARGIN,
        6.05,
        W - 2 * MARGIN,
        0.92,
        "Komut MQTT'den gider: kontrol yolu da IoT'nin kendi kanalı; her senaryonun hipotezi önceden yazıldı.",
        13,
    )
    sl.append(s)

    # 10 ---------------------------------------------------------- RQ1
    s = frame(
        "8",
        "Komşu istasyonlar 1 ve 6 saatte RMSE'yi %{{nAblKelevenHOne}} ve %{{nAblKelevenHSix}} düşürür, 24 saatte işe yaramaz",
        "RQ1",
    )
    figure(
        s,
        FIG / "rq1_horizon.png",
        MARGIN,
        1.95,
        7.9,
        3.45,
        "RMSE ufuğa göre ve persistence'a göre kazanç",
    )
    card(s, MARGIN, 5.55, 7.9, 1.3, fill="FBE9DF", line="F0C9B3")
    s.text(MARGIN + 0.2, 5.63, 7.5, 0.28, P("OLUMSUZ SONUÇ", 12, RED, True, after=0))
    s.text(
        MARGIN + 0.2,
        5.93,
        7.5,
        0.9,
        P(
            "Aşırı olaylarda (> {{nExtPNinetyFive}} µg/m³) model düşük tahmin eder ve 24 saatte persistence'ın gerisinde kalır: RMSE {{nExtRmseMtwobHTwentyFour}} karşı {{nExtRmsePersistHTwentyFour}}.",
            14,
            after=0,
        ),
    )
    s.text(
        8.8,
        1.95,
        3.93,
        0.3,
        P("Persistence'a göre RMSE iyileşmesi (M2b)", 12, MUTED, True, after=0),
    )
    for i, (v, lab, col) in enumerate(
        [
            ("%{{nImprMtwobHOne}}", "1 sa", BLUE),
            ("%{{nImprMtwobHSix}}", "6 sa", TEAL_DK),
            ("%{{nImprMtwobHTwentyFour}}", "24 sa", RED),
        ]
    ):
        stat(s, 8.8 + i * 1.34, 2.3, 1.25, 1.25, v, lab, col, 24)
    s.text(
        8.8,
        3.7,
        3.93,
        0.8,
        P(
            "Görülmemiş istasyonda (LOSO) iyileşme %{{nLosoMeanHOne}}; istasyon eğitimdeyken %{{nLosoInSampleHOne}}: genelleme korunuyor.",
            13,
            after=0,
        ),
    )
    why_box(
        s,
        8.8,
        4.62,
        3.93,
        2.23,
        "Kirlilik dalgası şehirde istasyondan istasyona yayılır. Bunu iddia etmedik, ablasyonla ölçtük: kısa ufukta anlamlı kazanç, 24 saatte yok.",
        14,
    )
    sl.append(s)

    # 11 ---------------------------------------------------------- RQ2
    s = frame(
        "9",
        "Uyarı 1 ve 6 saatte işe yarar (F2 {{nWarnFtwoMtwobHOne}} ve {{nWarnFtwoMtwobHSix}}), 24 saatte persistence'ın gerisinde",
        "RQ2",
    )
    figure(
        s,
        FIG / "rq2_haze_example.png",
        MARGIN,
        1.95,
        7.9,
        3.55,
        "Gerçek bir haze epizodunda tahmin ve uyarı zamanı",
    )
    card(s, MARGIN, 5.65, 7.9, 1.2)
    s.text(
        MARGIN + 0.2,
        5.75,
        7.5,
        1.05,
        [
            P(
                "**Kural:** tahmin > eşik − δ; δ doğrulamada F2'yi (β={{nBeta}}) en büyük yapacak şekilde seçilir; uyarı sonrası {{nCooldownH}} saat soğuma.",
                14,
                after=4,
            ),
            P(
                "**q90 ile uyarı** (24 sa): recall {{nQwRecMtwobHTwentyFour}} → {{nQwRecQnineHTwentyFour}}, yanlış alarm {{nQwFaMtwobHTwentyFour}} → {{nQwFaQnineHTwentyFour}}.",
                14,
                after=0,
            ),
        ],
    )
    stat(s, 8.8, 1.95, 1.9, 1.3, "{{nWarnFtwoMtwobHOne}}", "F2, 1 saat", BLUE, 28)
    stat(s, 10.83, 1.95, 1.9, 1.3, "{{nWarnFtwoMtwobHSix}}", "F2, 6 saat", TEAL_DK, 28)
    s.text(
        8.8,
        3.4,
        3.93,
        1.1,
        P(
            "Test yılında {{nEventsHundred}} aşım olayı ve {{nEventsHaze}} bölgesel haze epizodu; 24 saatte M2b {{nHazeCaughtMtwobHTwentyFour}}, persistence {{nHazeCaughtPersistHTwentyFour}} epizodu yakalar.",
            13,
            after=0,
        ),
    )
    why_box(
        s,
        8.8,
        4.62,
        3.93,
        2.23,
        "Olay kaçırmak (sağlık riski) yanlış alarmdan pahalı: F2 duyarlılığa ağırlık verir. δ payı, modelin tepeleri küçük tahmin etmesini telafi eder ve yalnızca doğrulamada seçilir.",
        14,
    )
    sl.append(s)

    # 12 ---------------------------------------------------------- RQ3
    s = frame(
        "10",
        "%20 kayıpta 1 saatlik hata +{{nDmgTwenty}} µg/m³; edge filtresi hatalı girdinin zararının %{{nRobRecPersistHOne}} ve %{{nRobRecMtwobHOne}}'ini geri alır",
        "RQ3",
    )
    figure(
        s,
        FIG / "rq3a_system.png",
        MARGIN,
        1.95,
        6.0,
        2.55,
        "Mesaj kaybının tahmine ve sisteme etkisi",
    )
    figure(
        s,
        FIG / "rq3b_damage.png",
        MARGIN + 6.13,
        1.95,
        6.0,
        2.55,
        "Hatalı girdinin zararı ve edge filtresinin geri aldığı kısım",
    )
    stat(
        s,
        MARGIN,
        4.65,
        3.9,
        1.2,
        "+{{nDmgTwenty}} µg/m³",
        "%20 kayıpta 1 saatlik hata artışı; teslim oranı {{nPdrTwenty}}",
        RED,
        26,
    )
    stat(
        s,
        MARGIN + 4.12,
        4.65,
        3.9,
        1.2,
        "{{nBehindTwenty}} / {{nRunsTwenty}}",
        "koşuda {{nSpeedSlow}}× hızda servis geride (medyan gecikme {{nWarnLatBehind}} s)",
        BLUE,
        26,
    )
    stat(
        s,
        MARGIN + 8.24,
        4.65,
        3.89,
        1.2,
        "%{{nRobRecPersistHOne}} / %{{nRobRecMtwobHOne}}",
        "edge filtresinin geri aldığı zarar (persistence / M2b)",
        TEAL_DK,
        26,
    )
    why_box(
        s,
        MARGIN,
        5.98,
        W - 2 * MARGIN,
        0.9,
        "Ağ bozulması uygulama katmanında emüle edildi (kontrollü, tohumlu, tekrarlanabilir); tüm {{nRunsTotal}} koşu ayrı süreçlerle ve ayrı Mosquitto ile alındı.",
        14,
    )
    sl.append(s)

    # 13 ---------------------------------------------------------- measurement found a flaw
    s = frame(
        "10a",
        "Ölçüm bir tasarım kusurunu buldu: çevrimdışı cihaz beklemesi {{nOffLatOneBefore}} s'den {{nOffLatOneAfter}} s'ye indi",
        "K3",
    )
    stat(
        s,
        MARGIN,
        1.95,
        3.6,
        1.9,
        "{{nOffLatOneBefore}} s",
        "ÖNCE: kalıcı çevrimdışı cihaz her saat boşa bekletiyordu",
        RED,
        48,
    )
    s.text(4.35, 2.5, 0.8, 0.8, P("→", 44, MUTED, True, align="c", after=0), "m")
    stat(
        s,
        5.3,
        1.95,
        3.6,
        1.9,
        "{{nOffLatOneAfter}} s",
        "SONRA: retained `offline` görülünce bekleme biter",
        TEAL_DK,
        48,
    )
    card(s, 9.2, 1.95, 3.53, 1.9)
    s.text(
        9.4,
        2.07,
        3.15,
        1.7,
        [
            P(
                "**Neden:** tahmin servisi eksik bir istasyonu {{nWaitMs}} ms bekliyordu",
                13,
                after=4,
            ),
            P("Tam ağda gecikme {{nOffLatFullAfter}} s: değişmedi", 13, after=0),
        ],
    )
    rows13 = [
        (
            "Düzeltme",
            "Servis retained `offline` durumunu görünce kısa bir ek süreden sonra beklemeyi bırakır; hiçbir koşu geride kalmadı.",
        ),
        ("Sınır", "Düzeltme mesaj kaybında yardımcı olmaz: kaybolan mesaj hiçbir şey duyurmaz."),
    ]
    for i, (head, body) in enumerate(rows13):
        y = 4.05 + i * 0.85
        card(s, MARGIN, y, 12.13, 0.72)
        s.text(MARGIN + 0.2, y, 1.4, 0.72, P(head, 15, INK, True, after=0), "m")
        s.text(MARGIN + 1.7, y, 10.2, 0.72, P(body, 14, TEXT, after=0), "m")
    why_box(
        s,
        MARGIN,
        5.85,
        W - 2 * MARGIN,
        1.0,
        "Sistemi ağ koşullarıyla birlikte ölçmeden bu kusur görünmezdi: bu çalışmanın K3 katkısının somut örneği.",
        15,
    )
    sl.append(s)

    # 14 ---------------------------------------------------------- limitations
    s = frame(
        "11", "Sınırlamalar: emülasyon, referans veri, sentetik hata, tek şehir, şifresiz trafik"
    )
    lims = [
        (
            "İz sürümlü emülasyon",
            "Saha çalışması değil; ağ bozulması uygulama katmanında, tek makinede emüle edildi.",
            BLUE,
        ),
        (
            "Referans veri",
            "Referans istasyon verisi kullandık; düşük maliyetli sensör verisi değil.",
            TEAL_DK,
        ),
        ("Sentetik hata", "Hatalı girdi sentetik; hata tespiti başarısı iddia edilmiyor.", RED),
        (
            "Tek şehir, tek test yılı",
            "Pekin, {{nDataStations}} istasyon; başka şehre genelleme ölçülmedi.",
            PURPLE,
        ),
        (
            "Güvenlik",
            "MQTT ve API giriş ister (bileşen rolleri); trafik şifresiz, cihazlar tek rolde; gerçek dağıtım TLS ister.",
            AMBER_DK,
        ),
        (
            "Küçük örneklem",
            "Canlı senaryolar birer kez, eşleştirilmiş koşular {{nAbSpikeWindows}} pencere: istatistik değil, gösterim.",
            INK2,
        ),
    ]
    for i, (head, body, col) in enumerate(lims):
        x = MARGIN + (i % 3) * 4.1
        y = 1.85 + (i // 3) * 2.55
        card(s, x, y, 3.93, 2.35)
        s.rect(x + 0.22, y + 0.22, 0.42, 0.42, fill=col, oval=True)
        s.text(x + 0.22, y + 0.22, 0.42, 0.42, P("!", 18, "FFFFFF", True, align="c", after=0), "m")
        s.text(x + 0.8, y + 0.2, 3.0, 0.5, P(head, 17, INK, True, after=0), "m")
        s.text(x + 0.22, y + 0.9, 3.5, 1.35, P(body, 17, TEXT, after=0))
    sl.append(s)

    # 15 ---------------------------------------------------------- conclusion
    s = frame(
        "12",
        "Sonuç: tahmin ve uyarı IoT hattıyla birlikte ölçülür; 1-6 saatte işe yarar, uzun ufukta ve aşırı olaylarda yetersizdir",
        dark=True,
    )
    big = [
        (
            "%{{nImprMtwobHOne}} · %{{nImprMtwobHSix}} · %{{nImprMtwobHTwentyFour}}",
            "LightGBM + komşu: persistence'a göre RMSE iyileşmesi (1/6/24 sa)",
        ),
        (
            "F2 {{nWarnFtwoMtwobHOne}} · {{nWarnFtwoMtwobHSix}}",
            "Erken uyarı 1 ve 6 saatte işe yarar; 24 saatte yetersiz",
        ),
        (
            "{{nOffLatOneBefore}} → {{nOffLatOneAfter}} s",
            "Ölçüm bir kusuru buldu ve düzelttirdi: kayıp ve çevrimdışı cihaz gerçek zaman davranışını belirler",
        ),
    ]
    for i, (v, lab) in enumerate(big):
        stat(s, MARGIN + i * 4.1, 2.0, 3.93, 2.1, v, lab, AMBER, 24, dark=True, lsize=16)
    s.text(
        MARGIN,
        4.4,
        7.6,
        2.4,
        [
            P("Gelecek çalışma", 18, AMBER, True, after=6),
            P(
                "Gerçek düşük maliyetli sensörlerle saha testi (PMS5003 + ESP32) [R20][R1]",
                14,
                "FFFFFF",
                bullet=True,
            ),
            P("TLS ve erişim denetimi; GNN karşılaştırması [R12]", 14, "FFFFFF", bullet=True),
            P(
                "Aşırı olaylar için asimetrik amaç; anomali tespiti",
                14,
                "FFFFFF",
                bullet=True,
                after=0,
            ),
        ],
    )
    s.rect(8.6, 4.4, 4.13, 1.9, fill=INK2, radius=0.12)
    s.text(8.8, 4.55, 3.75, 0.3, P("Kod, sonuçlar, makale", 14, ON_DARK_MUTED, True, after=0))
    s.text(8.8, 4.95, 3.75, 0.7, P("github.com/furkantopcuu/airq-iot", 16, "FFFFFF", True, after=0))
    s.text(8.8, 5.65, 3.75, 0.5, P("sürüm v0.3.0", 13, ON_DARK_MUTED, after=0))
    sl.append(s)

    # 16 ---------------------------------------------------------- questions
    s = Slide("13", dark=True)
    s.text(0.8, 2.2, 8, 1.3, P("Sorular", 54, "FFFFFF", True, after=0), name="title")
    s.text(0.8, 3.6, 7.2, 0.5, P("Teşekkürler", 22, AMBER, True, after=0))
    s.rect(8.6, 1.3, 4.13, 5.0, fill=INK2, radius=0.12)
    s.text(8.85, 1.5, 3.6, 0.4, P("Yedek slaytlar", 18, AMBER, True, after=0))

    def pages(first: str, last: str) -> str:
        return f"{ORDER.index(first) + 1}-{ORDER.index(last) + 1}"

    s.text(
        8.85,
        2.05,
        3.65,
        4.1,
        [
            P(t, 13, "FFFFFF", after=5)
            for t in [
                f"{pages('2', '3')} · Problem ve sorular",
                f"{ORDER.index('6') + 1} · Veri bölme",
                f"{pages('5', '5b')} · MQTT ayrıntıları",
                f"{pages('7a', '7b')} · Demo nasıl çalışıyor",
                f"{pages('8', '11')} · Komşular, kusur, sınırlar",
                "B1 · Hiperparametreler",
                "B2 · Aşırı olaylar",
                "B3 · LOSO",
                "B4 · RQ4 belirsizlik",
                "B5 · Literatür",
                "B6 · Senaryo Kontrol",
                "B7 · Güvenlik",
            ]
        ],
    )
    s.text(0.8, 6.6, 7, 0.3, P("github.com/furkantopcuu/airq-iot", 14, ON_DARK_MUTED, after=0))
    sl.append(s)

    # ---------------------------------------------------------- backups
    s = frame(
        "B1",
        "Hiperparametreler: {{nOptunaTrials}} Optuna denemesi yeterli (10. ile 20. deneme arası ortalama kazanç %{{nTuneGainTenTwenty}})",
        "Yedek B1",
    )
    stat(s, MARGIN, 1.95, 3.9, 1.7, "{{nOptunaTrials}}", "deneme: Optuna (TPE) bütçesi", BLUE, 44)
    stat(
        s,
        MARGIN + 4.12,
        1.95,
        3.9,
        1.7,
        "%{{nTuneGainTenTwenty}}",
        "10. ile 20. deneme arası ortalama kazanç",
        TEAL_DK,
        44,
    )
    stat(
        s,
        MARGIN + 8.24,
        1.95,
        3.89,
        1.7,
        "yalnızca doğrulama",
        "seçim doğrulamada; test'e bakılmadı",
        AMBER_DK,
        26,
    )
    s.text(
        MARGIN,
        4.0,
        12.1,
        1.6,
        [
            P(
                "Tablolar: `reports/tables/rq1_tuning.csv`, `reports/tables/rq1_tuning_convergence.csv`",
                17,
                bullet=True,
            ),
            P(
                "20 deneme sonrası ek kazanç küçük: daha fazla deneme maliyeti haklı çıkarmaz",
                17,
                bullet=True,
                after=0,
            ),
        ],
    )
    sl.append(s)

    s = frame(
        "B2",
        "Aşırı olay tablosu: hedef > {{nExtPNinetyFive}} µg/m³ iken model düşük tahmin eder",
        "Yedek B2",
    )
    stat(
        s,
        MARGIN,
        1.95,
        3.9,
        1.7,
        "{{nExtRmseMtwobHTwentyFour}}",
        "M2b RMSE, 24 saat, aşırı olaylar",
        RED,
        44,
    )
    stat(
        s,
        MARGIN + 4.12,
        1.95,
        3.9,
        1.7,
        "{{nExtRmsePersistHTwentyFour}}",
        "persistence RMSE, aynı olaylar",
        TEAL_DK,
        44,
    )
    stat(
        s,
        MARGIN + 8.24,
        1.95,
        3.89,
        1.7,
        "{{nExtBiasMtwobHTwentyFour}} µg/m³",
        "ortalama hata (gerçek eksi tahmin): düşük tahmin",
        BLUE,
        32,
    )
    s.text(
        MARGIN,
        4.0,
        12.1,
        2.4,
        [
            P(
                "Karesel hata amacı ortalamaya çeker; eğitimde aşırı değerler azdır. Nedenini ayrıca izole etmedik.",
                17,
                bullet=True,
            ),
            P(
                "Hafifletme: q90 tabanlı uyarı recall'u {{nQwRecMtwobHTwentyFour}}'den {{nQwRecQnineHTwentyFour}}'e çıkarır; bedeli yanlış alarm.",
                17,
                bullet=True,
            ),
            P("Tablo: `paper/tables/rq1_extreme.md`", 17, bullet=True, after=0),
        ],
    )
    sl.append(s)

    s = frame(
        "B3",
        "LOSO: model {{nLosoStations}} istasyonun {{nLosoBetterHOne}} / {{nLosoBetterHSix}} / {{nLosoBetterHTwentyFour}}'inde görülmeden de persistence'ı geçer (1/6/24 sa)",
        "Yedek B3",
    )
    figure(
        s,
        FIG / "rq1_ablation_loso.png",
        MARGIN,
        1.95,
        8.2,
        3.5,
        "Komşu ablasyonu ve LOSO sonuçları",
    )
    stat(
        s,
        9.1,
        1.95,
        3.63,
        1.6,
        "%{{nLosoMeanHOne}}",
        "görülmemiş istasyonda 1 saatlik iyileşme",
        BLUE,
        34,
    )
    stat(s, 9.1, 3.75, 3.63, 1.6, "%{{nLosoInSampleHOne}}", "istasyon eğitimdeyken", TEAL_DK, 34)
    s.text(
        MARGIN,
        5.7,
        12.1,
        0.8,
        P(
            "Leave-one-station-out: bir istasyon eğitimden çıkarılır, o istasyonda test edilir. Tablo: `paper/tables/rq1_loso.md`",
            14,
            after=0,
        ),
    )
    sl.append(s)

    s = frame(
        "B4",
        "RQ4: ham aralık kapsaması {{nCovRawHOne}}, kalibre {{nCovCalHOne}} (1 sa); aşırı hedeflerde 24 saatte yalnızca {{nCovExtCalHTwentyFour}}",
        "Yedek B4",
    )
    figure(s, FIG / "rq4_uncertainty.png", MARGIN, 1.95, 8.2, 3.5, "Tahmin aralıklarının kapsaması")
    stat(
        s,
        9.1,
        1.95,
        3.63,
        1.6,
        "{{nCovRawHOne}} → {{nCovCalHOne}}",
        "ham → kalibre kapsama (1 saat; hedef 0.80)",
        BLUE,
        28,
    )
    stat(
        s,
        9.1,
        3.75,
        3.63,
        1.6,
        "{{nCovExtCalHTwentyFour}}",
        "aşırı hedeflerde kalibre kapsama (24 saat)",
        RED,
        34,
    )
    s.text(
        MARGIN,
        5.7,
        12.1,
        0.8,
        P(
            "Aralıklar ortalama durumda kalibre edilebilir; aşırı olaylarda güvenilmez. Tablo: `paper/tables/rq4_coverage.md`",
            14,
            after=0,
        ),
    )
    sl.append(s)

    s = frame(
        "B5",
        "Literatür karşılaştırması: ağ ve veri kalitesi etkisini tahminle birlikte ölçen çalışma bulamadık (taramamızda)",
        "Yedek B5",
    )
    s.table(
        MARGIN,
        1.95,
        [1.0, 3.5, 2.4, 2.3, 2.93],
        [
            ["Çalışma", "Mimari / protokol", "Yöntem", "Görev", "Ağ / veri kalitesi → tahmin"],
            ["[R5]", "Kenar-IoT, EC sensör", "Kenarda işleme", "İzleme", "Yok"],
            ["[R6]", "RPi4 kenar, MQTT", "Kenarda ML", "AQI tahmini", "Yok"],
            ["[R18]", "MQTT, kenar broker, InfluxDB/Grafana", "İzleme", "İzleme", "Yok"],
            ["[R13]", "—", "Ridge/EN/XGB, persistence", "0/1/6/24 sa", "Yok"],
            ["[R14]", "—", "RF/XGB/LGBM/CatBoost", "1/6/24 sa", "Yok"],
            [
                "**Bu çalışma**",
                "Sanal cihaz, MQTT QoS 1/LWT, edge, FastAPI",
                "LightGBM, erken uyarı",
                "1/6/24 sa + uyarı",
                "**Var (RQ3)**",
            ],
        ],
        size=15,
    )
    s.text(
        MARGIN,
        6.35,
        12.1,
        0.5,
        P(
            "Çalışmaların bildirdiği özelliklere göre; tam tablo makalede (Tablo I).",
            12,
            MUTED,
            italic=True,
            after=0,
        ),
    )
    sl.append(s)

    s = frame(
        "B6",
        "Senaryo Kontrol: {{nScnConfirmed}} / {{nScnTotal}} hipotez doğrulandı, {{nScnRefuted}} çürütüldü",
        "Yedek B6",
    )
    figure(s, FIG / "scenarios_ab.png", MARGIN, 1.95, 6.0, 2.6, "Senaryo A/B sonuçları")
    figure(
        s, FIG / "scenarios_edge.png", MARGIN + 6.13, 1.95, 6.0, 2.6, "Edge filtresi senaryoları"
    )
    stat(
        s,
        MARGIN,
        4.75,
        3.9,
        1.3,
        "{{nScnConfirmed}} / {{nScnTotal}}",
        "hipotez doğrulandı",
        TEAL_DK,
        34,
    )
    stat(
        s,
        MARGIN + 4.12,
        4.75,
        3.9,
        1.3,
        "{{nScnRefuted}}",
        "hipotez çürütüldü ve olduğu gibi raporlandı",
        RED,
        34,
    )
    s.text(
        MARGIN + 8.3,
        4.8,
        3.8,
        1.3,
        P(
            "Her senaryonun hipotezi çalıştırmadan önce yazıldı. Tablo: `paper/tables/scenarios.md`",
            13,
            after=0,
        ),
    )
    sl.append(s)

    s = frame(
        "B7",
        "Güvenlik: iki denetimde açıklar düzeltildi, MQTT ve API artık giriş istiyor",
        "Yedek B7",
    )
    two = [
        (
            "İlk tarama",
            BLUE,
            [
                "Panoda HTML enjeksiyonu: kaçışlama eklendi",
                "Pano ağa açıktı: yalnızca yerel makineye açıldı",
                "API'de Host/Origin denetimi yoktu: eklendi",
            ],
        ),
        (
            "İkinci denetim: canlı saldırı testi",
            RED,
            [
                "Tek mesaj veri girişini durduruyordu: her mesaj ayrı hata korumasında, alanlar sınırlı",
                "Yabancı site panoyu sürebiliyordu (CORS kapalıydı): açıldı",
                "İstasyon adı doğrulanmıyordu: katı alfabe, panoda düz yazı",
                "İstek boyutu sınırsızdı: 64 KB sınır, eşzamanlı çağrı sınırı",
            ],
        ),
    ]
    for i, (head, col, items) in enumerate(two):
        x = MARGIN + i * 6.2
        card(s, x, 1.95, 5.93, 3.3)
        chip(s, x + 0.2, 2.15, head, col, w=min(5.5, 0.4 + 0.1 * len(head)))
        s.text(x + 0.2, 2.7, 5.55, 2.5, [P(t, 15, bullet=True) for t in items])
    s.text(
        MARGIN,
        5.5,
        12.1,
        1.2,
        [
            P(
                "Her bulgu canlıda yeniden üretildi, düzeltildi, saldırı tekrarlandı; testle korunuyor (`test_security_hardening.py`)",
                15,
                bullet=True,
            ),
            P(
                "Erişim denetimi: 6 rol, rol başına konu listesi (komutu yalnızca kontrol API'si gönderir), API'de Bearer anahtarı (`test_mqtt_auth.py`)",
                15,
                bullet=True,
            ),
            P(
                "Kalan sınır: trafik şifresiz (yalnızca yerel), 12 cihaz tek rolü paylaşır; gerçekte TLS ve cihaz başına kimlik gerekir (`SECURITY.md`)",
                15,
                bullet=True,
                after=0,
            ),
        ],
    )
    sl.append(s)

    by_key = {s.key: s for s in sl}
    assert sorted(by_key) == sorted(ORDER) and len(sl) == len(ORDER)
    return [by_key[k] for k in ORDER]


# ---------------------------------------------------------------- notes


def load_notes() -> dict[str, str]:
    text = (ROOT / "slides" / "notes.md").read_text(encoding="utf-8")
    out: dict[str, str] = {}
    for part in re.split(r"^## ", text, flags=re.M)[1:]:
        head, _, body = part.partition("\n")
        m = re.match(r"(\w+a?)\.", head)
        key = m.group(1) if m else ("backups" if head.startswith("Yedek") else head)
        out[key] = (head + "\n" + body).strip()
    return out


def attach(slides: list[Slide]) -> None:
    notes = load_notes()
    alias = {"6a-1": "6a", "6a-2": "6a"}
    for s in slides:
        key = alias.get(s.key, s.key)
        s.notes = notes.get(key, notes["backups"] if s.key.startswith("B") else "")
        if not s.notes:
            s.problems.append(f"{s.key}: no speaker notes")


# ---------------------------------------------------------------- writers


def emu(v: float) -> int:
    return int(round(v * 914400))


def rgb(hexstr: str):
    from pptx.dml.color import RGBColor

    return RGBColor.from_string(hexstr)


def write_pptx(slides: list[Slide], path: Path) -> None:
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.oxml.ns import qn
    from pptx.util import Pt

    prs = Presentation()
    prs.slide_width, prs.slide_height = emu(W), emu(H)
    prs.core_properties.title = "IoT tabanlı hava kalitesi izleme: tahmin ve erken uyarı"
    prs.core_properties.author = "Orhan Akbaba, Furkan Topçu"
    prs.core_properties.subject = "Nesnelerin İnterneti dersi sunumu"
    blank = prs.slide_layouts[6]
    anchors = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE, "b": MSO_ANCHOR.BOTTOM}
    aligns = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER, "r": PP_ALIGN.RIGHT}

    def fill_runs(par, p: P) -> None:
        for text, bold, mono in runs(num(p.text)):
            r = par.add_run()
            r.text = text
            f = r.font
            f.name = MONO if (mono or p.font == MONO) else p.font
            f.size = Pt(p.size)
            f.bold = bold or p.bold
            f.italic = p.italic
            f.color.rgb = rgb(p.color)

    def style_par(par, p: P, last: bool) -> None:
        par.alignment = aligns[p.align]
        par.space_after = Pt(0 if last else p.after)
        par.space_before = Pt(0)
        par.line_spacing = 1.0
        if p.bullet:
            ppr = par._p.get_or_add_pPr()
            ppr.set("marL", str(emu(BULLET_INDENT)))
            ppr.set("indent", str(-emu(BULLET_INDENT)))
            from lxml import etree

            clr = etree.SubElement(ppr, qn("a:buClr"))
            etree.SubElement(clr, qn("a:srgbClr")).set(
                "val", AMBER if p.color.upper() in ("FFFFFF", "CFE3EA") else BLUE
            )
            etree.SubElement(ppr, qn("a:buFont")).set("typeface", "Arial")
            etree.SubElement(ppr, qn("a:buChar")).set("char", "•")

    for s in slides:
        sld = prs.slides.add_slide(blank)
        bgfill = sld.background.fill
        bgfill.solid()
        bgfill.fore_color.rgb = rgb(INK if s.dark else BG)
        for el in s.els:
            if isinstance(el, Rect):
                shape = sld.shapes.add_shape(
                    MSO_SHAPE.OVAL
                    if el.oval
                    else (MSO_SHAPE.ROUNDED_RECTANGLE if el.radius else MSO_SHAPE.RECTANGLE),
                    emu(el.x),
                    emu(el.y),
                    emu(el.w),
                    emu(el.h),
                )
                if el.radius and not el.oval:
                    shape.adjustments[0] = min(0.5, el.radius / min(el.w, el.h))
                if el.fill:
                    shape.fill.solid()
                    shape.fill.fore_color.rgb = rgb(el.fill)
                else:
                    shape.fill.background()
                if el.line:
                    shape.line.color.rgb = rgb(el.line)
                    shape.line.width = Pt(0.75)
                else:
                    shape.line.fill.background()
                sp = shape._element.spPr
                from lxml import etree

                etree.SubElement(sp, qn("a:effectLst"))  # no theme shadow
                shape._element.nvSpPr.cNvPr.set("name", "Kart" if el.radius else "Şekil")
            elif isinstance(el, Text):
                tb = sld.shapes.add_textbox(emu(el.x), emu(el.y), emu(el.w), emu(el.h))
                tb.name = el.name or "Metin"
                tf = tb.text_frame
                tf.word_wrap = True
                tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
                tf.vertical_anchor = anchors[el.anchor]
                for i, p in enumerate(el.paras):
                    par = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                    style_par(par, p, i == len(el.paras) - 1)
                    fill_runs(par, p)
            elif isinstance(el, Pic):
                pic = sld.shapes.add_picture(
                    str(el.path), emu(el.x), emu(el.y), emu(el.w), emu(el.h)
                )
                pic._element.nvPicPr.cNvPr.set("descr", el.alt or el.path.stem)
                pic._element.nvPicPr.cNvPr.set("name", el.path.stem)
            elif isinstance(el, Table):
                gf = sld.shapes.add_table(
                    len(el.rows),
                    len(el.col_w),
                    emu(el.x),
                    emu(el.y),
                    emu(sum(el.col_w)),
                    emu(sum(el.row_h)),
                )
                tbl = gf.table
                tbl_pr = tbl._tbl.tblPr
                tbl_pr.set("firstRow", "0")
                tbl_pr.set("bandRow", "0")
                for child in list(tbl_pr):
                    tbl_pr.remove(child)  # no built-in style: fills are explicit
                for j, cwid in enumerate(el.col_w):
                    tbl.columns[j].width = emu(cwid)
                for i, row in enumerate(el.rows):
                    tbl.rows[i].height = emu(el.row_h[i])
                    for j, txt in enumerate(row):
                        cell = tbl.cell(i, j)
                        cell.margin_left = cell.margin_right = emu(0.12)
                        cell.margin_top = cell.margin_bottom = emu(0.1)
                        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                        cell.fill.solid()
                        cell.fill.fore_color.rgb = rgb(
                            INK if i == 0 else (CARD if i % 2 else "E9EFF1")
                        )
                        p = P(txt, el.size, "FFFFFF" if i == 0 else TEXT, bold=(i == 0), after=0)
                        par = cell.text_frame.paragraphs[0]
                        cell.text_frame.word_wrap = True
                        style_par(par, p, True)
                        fill_runs(par, p)
        sld.notes_slide.notes_text_frame.text = s.notes
    path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(path)


def draw_preview(s: Slide, path: Path, ppi: int = 100) -> None:
    img = Image.new("RGB", (int(W * ppi), int(H * ppi)), "#" + (INK if s.dark else BG))
    d = ImageDraw.Draw(img)

    def px(v):
        return int(round(v * ppi))

    def draw_text(x, y, w, h, paras, anchor):
        total = text_height(paras, w)
        cy = y + (0 if anchor == "t" else (h - total) / 2 if anchor == "m" else h - total)
        for pi, p in enumerate(paras):
            lines = wrap(p, w)
            for line in lines:
                lh = p.size * LINE_SPACING / 72
                indent = BULLET_INDENT if p.bullet else 0
                width = sum(
                    pil_font(
                        p.size * ppi / 72, b or p.bold, p.italic, m or p.font == MONO
                    ).getlength(t)
                    for t, b, m in line
                )
                lx = x + indent
                if p.align == "c":
                    lx = x + indent + (w - indent) / 2 - width / ppi / 2
                elif p.align == "r":
                    lx = x + w - width / ppi
                if p.bullet and line is lines[0]:
                    d.text(
                        (px(x + 0.02), px(cy)),
                        "•",
                        font=pil_font(p.size * ppi / 72, True, False, False),
                        fill="#" + (AMBER if p.color.upper() in ("FFFFFF", "CFE3EA") else BLUE),
                    )
                cx = px(lx)
                for t, b, m in line:
                    f = pil_font(p.size * ppi / 72, b or p.bold, p.italic, m or p.font == MONO)
                    d.text(
                        (cx, px(cy) + int(p.size * ppi / 72 * 0.08)), t, font=f, fill="#" + p.color
                    )
                    cx += f.getlength(t)
                cy += lh
            if pi < len(paras) - 1:
                cy += p.after / 72

    for el in s.els:
        if isinstance(el, Rect):
            box = [px(el.x), px(el.y), px(el.x + el.w), px(el.y + el.h)]
            fill = "#" + el.fill if el.fill else None
            outline = "#" + el.line if el.line else None
            if el.oval:
                d.ellipse(box, fill=fill, outline=outline)
            elif el.radius:
                d.rounded_rectangle(
                    box, radius=px(min(el.radius, el.h / 2, el.w / 2)), fill=fill, outline=outline
                )
            else:
                d.rectangle(box, fill=fill, outline=outline)
        elif isinstance(el, Text):
            draw_text(el.x, el.y, el.w, el.h, el.paras, el.anchor)
        elif isinstance(el, Pic):
            im = Image.open(el.path).convert("RGB").resize((px(el.w), px(el.h)))
            img.paste(im, (px(el.x), px(el.y)))
        elif isinstance(el, Table):
            y = el.y
            for i, row in enumerate(el.rows):
                x = el.x
                for j, txt in enumerate(row):
                    cw = el.col_w[j]
                    d.rectangle(
                        [px(x), px(y), px(x + cw), px(y + el.row_h[i])],
                        fill="#" + (INK if i == 0 else (CARD if i % 2 else "E9EFF1")),
                    )
                    p = P(txt, el.size, "FFFFFF" if i == 0 else TEXT, bold=(i == 0), after=0)
                    draw_text(x + 0.12, y + 0.1, cw - 0.24, el.row_h[i] - 0.2, [p], "m")
                    x += cw
                y += el.row_h[i]
    img.save(path)


def contact_sheets(dirpath: Path, files: list[Path], per: int = 4) -> list[Path]:
    out = []
    for k in range(0, len(files), per):
        chunk = files[k : k + per]
        ims = [Image.open(f) for f in chunk]
        w, h = ims[0].size
        sheet = Image.new("RGB", (w * 2 + 10, h * 2 + 10), "#888888")
        for i, im in enumerate(ims):
            sheet.paste(im, ((i % 2) * (w + 10), (i // 2) * (h + 10)))
        p = dirpath / f"sheet_{k // per + 1}.png"
        sheet.save(p)
        out.append(p)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--preview", metavar="DIR", help="also render PNG previews and contact sheets into DIR"
    )
    ap.add_argument(
        "--check",
        action="store_true",
        help="build in memory and fail on any problem; write nothing",
    )
    args = ap.parse_args()
    slides = build()
    attach(slides)
    # the footer needs the final count, so it is added last
    for i, s in enumerate(slides, 1):
        if s.key not in ("1", "13"):
            footer(s, i, len(slides))
    problems = [p for s in slides for p in s.problems]
    for p in problems:
        print("PROBLEM:", p)
    if args.check:
        print("deck check: OK" if not problems else f"deck check: {len(problems)} problem(s)")
        return 1 if problems else 0
    write_pptx(slides, OUT)
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size // 1024} KB, {len(slides)} slides)")
    if args.preview:
        d = Path(args.preview)
        d.mkdir(parents=True, exist_ok=True)
        files = []
        for i, s in enumerate(slides, 1):
            f = d / f"slide_{i:02d}.png"
            draw_preview(s, f)
            files.append(f)
        print("sheets:", *[str(p) for p in contact_sheets(d, files)], sep="\n  ")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
