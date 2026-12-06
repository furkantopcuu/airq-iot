"""One-command demo stack (spec 12.2): broker check, edge, ingest, predictor, fleet, API, dashboard.

python -m scripts.demo                 full live demo (real data, trained models)
python -m scripts.demo --offline       dashboard + API on a recorded SQLite file, no broker needed
python -m scripts.demo --smoke         10-second end-to-end self test (used by the tests)

Everything runs as separate processes (as in a real deployment); Ctrl+C stops all of them.
"""

from __future__ import annotations

import contextlib
import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime
from pathlib import Path

import httpx
import pandas as pd
import psutil

from airq.devices.modes import HOUR
from airq.env import repo_root, resolve_paths
from airq.iot import auth
from airq.iot.broker import broker_reachable, probe_broker, start_broker
from airq.iot.schemas import FleetControl
from airq.pipelines.scenarios import sim_clock
from airq.server.control import Controller
from airq.server.control_api import ensure_token

RESTART = 75  # run_demo returns this when the replay ended and --loop asks for a fresh start

GUIDE = """
Demo hazır. Tarayıcıda Senaryo Kontrol + Canlı izleme sayfasını aç: {dash}
 Isınma (~1 dk) bitince demo duraklar; hazır olunca "▶ Planlı akışı başlat" düğmesine bas
 (haze senaryosunu başlatır ve demoyu devam ettirir).
 A) Planlı akış (~3 dk): önce o düğme, sonra "1 · Hazır senaryolar" -> sırayla
{flow}
 B) Serbest test: "2 · Müdahale" bölümünden istasyon ve değer seç, "Müdahaleyi gönder".
 "Her şeyi sıfırla" her zaman temiz duruma döner. Ctrl+C her şeyi kapatır.
"""
OFFLINE_NOTE = (
    "Çevrimdışı kip: kayıtlı veritabanı gösteriliyor; broker yok, bu yüzden kontrol paneli komut "
    "gönderemez (503). Grafikler, kartlar ve puan tablosu çalışır."
)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def port_open(host: str, port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex((host, port)) == 0


def wait_for(cond, timeout_s: float, every_s: float = 0.25) -> bool:
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        try:
            if cond():
                return True
        except Exception:  # noqa: BLE001 - not ready yet
            pass
        time.sleep(every_s)
    return False


def pick_recorded_db(explicit: str | None, cfg: dict) -> Path | None:
    """The database for --offline: the given one, the last demo run, the release recording, ..."""
    if explicit:
        return Path(explicit)
    paths = resolve_paths(cfg["paths"])
    candidates = [
        paths["db"].parent / "demo.db",  # the last live demo run
        paths["db"].parent / "demo_recorded.db",  # the recording from the GitHub Release
        paths["db"],
    ]
    work = paths["reports"] / "scenarios" / "work"
    if work.exists():
        candidates += sorted(work.glob("gercek_haze_replay.db")) + sorted(work.glob("*.db"))
    return next((c for c in candidates if c.exists() and c.stat().st_size > 0), None)


class Stack:
    """Subprocess group with log files and a clean (tree-wide) shutdown."""

    def __init__(self, log_dir: Path, env: dict | None = None):
        self.log_dir = log_dir
        log_dir.mkdir(parents=True, exist_ok=True)
        self.env = {**os.environ, "PYTHONUNBUFFERED": "1", **(env or {})}
        self.procs: dict[str, subprocess.Popen] = {}
        self._logs: list = []

    def spawn(self, name: str, args: list[str], env: dict | None = None) -> subprocess.Popen:
        log = open(self.log_dir / f"{name}.log", "w", encoding="utf-8")  # noqa: SIM115
        self._logs.append(log)
        proc = subprocess.Popen(
            [sys.executable, "-m", *args], cwd=repo_root(), env={**self.env, **(env or {})},
            stdout=log, stderr=subprocess.STDOUT,
        )  # fmt: skip
        self.procs[name] = proc
        return proc

    def alive(self, name: str) -> bool:
        return self.procs[name].poll() is None

    def stop(self) -> None:
        for proc in self.procs.values():
            tree = []
            with contextlib.suppress(psutil.Error):
                tree = psutil.Process(proc.pid).children(recursive=True)
            proc.terminate()
            for child in tree:
                with contextlib.suppress(psutil.Error):
                    child.terminate()
        deadline = time.monotonic() + 10
        for proc in self.procs.values():
            try:
                proc.wait(timeout=max(0.1, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                proc.kill()
        for log in self._logs:
            log.close()


def api_args(port: int) -> list[str]:
    host = os.environ.get("AIRQ_API_HOST", "127.0.0.1")  # 0.0.0.0 only inside the Docker container
    return ["uvicorn", "airq.server.api:app", "--host", host, "--port", str(port),
            "--log-level", "warning", "--no-server-header"]  # fmt: skip


def dashboard_args(port: int) -> list[str]:
    app = repo_root() / "src" / "airq" / "dashboard" / "app.py"
    return [
        "streamlit", "run", str(app),
        "--server.port", str(port),
        # the control panel has no login: loopback only (inside the Docker container 0.0.0.0, and
        # docker-compose.yml publishes the port on the host's loopback only)
        "--server.address", os.environ.get("AIRQ_DASHBOARD_ADDRESS", "127.0.0.1"),
        "--server.headless", "true",
        "--browser.gatherUsageStats", "false",
    ]  # fmt: skip


def fleet_args(
    start: str, end: str, speedup: float, broker: str, stations: str = "all"
) -> list[str]:
    return ["airq.devices.fleet", "--start", start, "--end", end, "--speedup", str(speedup),
            "--stations", stations, "--broker", broker, "--control"]  # fmt: skip


def flow_text(names: list[str]) -> str:
    return "\n".join(f"    {i}. {n}" for i, n in enumerate(names, 1))


def ensure_broker(host: str, port: int, stack_cleanup: list) -> str:
    """Return host:port of a broker that enforces this run's logins (starts one if needed).

    A broker already on the port is used only if it is ours (it accepts this run's role logins and
    refuses anonymous clients). An anonymous or someone else's broker would let any local process
    send commands, so then a private broker starts on a free port instead."""
    state = (
        probe_broker(host, port)
        if auth.secret() is not None
        else ("anonymous" if broker_reachable(host, port) else "none")
    )
    if state == "ours" or (state == "anonymous" and auth.secret() is None):
        print(f"MQTT broker bulundu: {host}:{port} (hazır olan kullanılıyor)")
        return f"{host}:{port}"
    if state in ("anonymous", "foreign"):
        old, port = port, free_port()
        why = (
            "kimliksiz erişime açık" if state == "anonymous" else "başka bir kimlik bilgisi istiyor"
        )
        print(
            f"{host}:{old} üzerindeki MQTT broker {why}; "
            "bu demo kendi korumalı brokerını başlatıyor."
        )
    proc = start_broker(host, port, "auto")
    stack_cleanup.append(proc)
    if not wait_for(lambda: broker_reachable(host, port), 20):
        raise SystemExit("MQTT broker başlatılamadı (Mosquitto kurulu mu? bkz. README).")
    print(f"MQTT broker başlatıldı: {host}:{port}" + (" (korumalı)" if auth.secret() else ""))
    return f"{host}:{port}"


def missing_inputs(cfg: dict, models: bool) -> list[str]:
    """What the live stack needs that is not there yet, each with the command that provides it.

    The fleet and the predictor fail inside their own process when data or models are missing, so
    the caller only sees "stations never appeared": check first and say what to run."""
    paths = resolve_paths(cfg["paths"])
    out = []
    if not sorted((paths["raw"] / "beijing").rglob("PRSA_Data_*.csv")):
        out.append(
            "ham veri yok: `python -m scripts.download_data` (ya da `python -m scripts.run_all`)"
        )
    if models and not (paths["models"] / "manifest.json").exists():
        out.append(
            "eğitilmiş model yok: `python -m scripts.fetch_release --only models` "
            "(ya da `python -m scripts.run_all`)"
        )
    return out


def explain_missing(items: list[str]) -> str:
    return (
        "Canlı demo için eksik: " + "; ".join(items) + ". Veri ve model olmadan kayıtlı bir koşuyu "
        "açmak için: `python -m scripts.fetch_release --only demo`, ardından "
        "`python -m scripts.demo --offline`."
    )


def run_demo(cfg: dict, args) -> int:
    d, iot = cfg["demo"], cfg["iot"]["broker"]
    paths = resolve_paths(cfg["paths"])
    if not args.offline:
        missing = missing_inputs(cfg, models=not args.no_predictor)
        if missing:
            raise SystemExit(explain_missing(missing))
    api_port, dash_port = args.api_port or d["api_port"], args.dashboard_port or d["dashboard_port"]
    auth.ensure_secret()  # before any broker or child process: they all inherit it
    ensure_token()  # the same for the API token (the dashboard sends it)
    logs = paths["db"].parent / "demo_logs"
    extra: list = []
    stack = Stack(logs)
    try:
        if args.offline:
            db_path = pick_recorded_db(args.db, cfg)
            if db_path is None:
                raise SystemExit(
                    "Kayıtlı veritabanı yok: önce canlı demo ya da run_scenarios çalıştır."
                )
            broker = f"{iot['host']}:{free_port()}"  # nothing listens: control answers 503
            print(OFFLINE_NOTE, f"\nVeritabanı: {db_path}")
        else:
            db_path = Path(args.db) if args.db else paths["db"].parent / "demo.db"
            if not args.keep_db:
                for suffix in ("", "-wal", "-shm"):
                    Path(str(db_path) + suffix).unlink(missing_ok=True)
            broker = ensure_broker(iot["host"], int(args.port or iot["port"]), extra)
        env = {"AIRQ_DB": str(db_path), "AIRQ_BROKER": broker,
               "AIRQ_API_URL": f"http://127.0.0.1:{api_port}"}  # fmt: skip
        stack.env.update(env)
        if not args.offline:  # the dashboard says "warming up" until the forecaster has its history
            warm_end = pd.Timestamp(d["start"]) + d["warmup_h"] * HOUR
            stack.env["AIRQ_WARMUP_UNTIL"] = warm_end.isoformat()
        if not args.offline:
            stack.spawn("edge", ["airq.edge.gateway", "--broker", broker])
            stack.spawn("ingest", ["airq.server.ingest", "--broker", broker, "--db", str(db_path)])
            if not args.no_predictor:
                pred_args = ["airq.server.predictor", "--broker", broker, "--db", str(db_path)]
                if (paths["models"] / "quantile_calibration.json").exists():
                    pred_args.append("--quantiles")  # RQ4: the dashboard draws the q10-q90 band
                # 12 rows per hour: extra LightGBM threads only burn CPU and let forecasts lag
                stack.spawn("predictor", pred_args, env={"OMP_NUM_THREADS": "1"})
        stack.spawn("api", api_args(api_port))
        if not wait_for(
            lambda: httpx.get(f"http://127.0.0.1:{api_port}/health").status_code == 200, 30
        ):
            raise SystemExit(f"API açılmadı; log: {logs / 'api.log'}")
        if not args.no_dashboard:
            stack.spawn("dashboard", dashboard_args(dash_port))
            if not wait_for(lambda: port_open("127.0.0.1", dash_port), 45):
                raise SystemExit(f"Dashboard açılmadı; log: {logs / 'dashboard.log'}")
        dash_url = f"http://127.0.0.1:{dash_port}"
        if not args.offline:
            time.sleep(4.0)  # services subscribe before the first reading
            stack.spawn("fleet", fleet_args(d["start"], d["end"], d["warmup_speedup"], broker))
            pause = not getattr(args, "no_pause", False)
            switch_to_demo_speed(cfg, db_path, broker, stack, pause=pause)
        print(GUIDE.format(dash=dash_url, flow=flow_text(d["scenario_flow"])))
        if not args.no_browser:
            webbrowser.open(dash_url)
        deadline = None if not args.duration else time.monotonic() + args.duration
        while True:
            time.sleep(1.0)
            if deadline is not None and time.monotonic() > deadline:
                print("Süre doldu, kapatılıyor.")
                return 0
            dead = [n for n in ("api", "dashboard") if n in stack.procs and not stack.alive(n)]
            if dead:
                print(f"{dead} beklenmedik şekilde durdu; loglar: {logs}")
                return 1
            if not args.offline and not stack.alive("fleet"):
                if getattr(args, "loop", False):
                    print("Veri tekrarı bitti; demo baştan başlıyor (--loop) ...")
                    return RESTART
                print("Filo (veri tekrarı) bitti; arayüz açık kalıyor, Ctrl+C ile çık.")
                while deadline is None or time.monotonic() < deadline:
                    time.sleep(1.0)
                return 0
    except KeyboardInterrupt:
        print("\nKapatılıyor ...")
        return 0
    finally:
        stack.stop()
        for proc in extra:
            proc.terminate()


def after_warmup_commands(speed: float, pause: bool, stamp: int) -> list[FleetControl]:
    """What the fleet is told when the warm-up is over: demo speed, then (optionally) pause."""
    cmds = [("speedup", float(speed))] + ([("pause", None)] if pause else [])
    return [
        FleetControl(
            cmd_id=f"demo-{action}-{stamp}",
            issued_at=datetime.now(),
            action=action,
            value=value,
            label=f"demo-{action}",
        )  # fmt: skip
        for action, value in cmds
    ]


def switch_to_demo_speed(
    cfg: dict, db_path: Path, broker: str, stack: Stack, pause: bool = False
) -> None:
    """Drop the fleet from warm-up speed to demo speed once the warm-up hours are played.

    With `pause` the replay then waits, so the presenter starts the show when ready.
    Runs in a background thread so the main loop stays responsive."""
    d = cfg["demo"]
    zero = pd.Timestamp(d["start"]) + d["warmup_h"] * HOUR

    def work():
        clock = sim_clock(db_path)
        host, _, port = broker.rpartition(":")
        ctl = Controller(host, int(port), client_id="demo-speed")
        try:
            ctl.start()
            while stack.alive("fleet"):
                now = clock()
                if now is not None and now >= zero:
                    for msg in after_warmup_commands(d["speedup"], pause, int(time.time())):
                        ctl.send(msg)
                        ctl.wait_acks(msg.cmd_id, 1, 3.0)
                    print(f"Isınma bitti ({now}); hız {d['speedup']}× olarak ayarlandı.")
                    if pause:
                        print("Demo DURAKLATILDI: hazır olunca panoda '▶ Devam' düğmesine bas.")
                    return
                time.sleep(0.5)
        finally:
            ctl.stop()

    threading.Thread(target=work, name="demo-speed", daemon=True).start()


def smoke(cfg: dict, hours: int = 10, speedup: float = 3600.0) -> dict:
    """Real processes, private broker, a command through the HTTP API: does everything connect?

    The run's secrets (MQTT secret, API token) live in the environment only while it runs: the
    caller's process (a test run, a notebook) must not keep them."""
    names = (auth.SECRET_ENV, "AIRQ_API_TOKEN")
    saved = {n: os.environ.get(n) for n in names}
    try:
        return _smoke(cfg, hours, speedup)
    finally:
        for n, v in saved.items():
            if v is None:
                os.environ.pop(n, None)
            else:
                os.environ[n] = v


def _smoke(cfg: dict, hours: int, speedup: float) -> dict:
    missing = missing_inputs(cfg, models=False)  # the smoke test starts no predictor
    if missing:
        raise RuntimeError(explain_missing(missing))
    paths = resolve_paths(cfg["paths"])
    work = paths["reports"] / "scenarios" / "work" / "smoke"
    work.mkdir(parents=True, exist_ok=True)
    db_path = work / "smoke.db"
    for suffix in ("", "-wal", "-shm"):
        Path(str(db_path) + suffix).unlink(missing_ok=True)
    port, api_port = free_port(), free_port()
    auth.ensure_secret()  # the smoke test runs on the secured broker, like the demo
    ensure_token()
    broker_proc = start_broker("127.0.0.1", port, "auto")
    bk = f"127.0.0.1:{port}"
    stack = Stack(work, {"AIRQ_DB": str(db_path), "AIRQ_BROKER": bk,
                         "AIRQ_API_URL": f"http://127.0.0.1:{api_port}"})  # fmt: skip
    result: dict = {"ok": False}
    try:
        if not wait_for(lambda: broker_reachable("127.0.0.1", port), 20):
            raise RuntimeError("broker did not start")
        stack.spawn("edge", ["airq.edge.gateway", "--broker", bk])
        stack.spawn("ingest", ["airq.server.ingest", "--broker", bk, "--db", str(db_path)])
        stack.spawn("api", api_args(api_port))
        base = f"http://127.0.0.1:{api_port}"
        if not wait_for(lambda: httpx.get(f"{base}/health").status_code == 200, 30):
            raise RuntimeError("API did not start")
        time.sleep(4.0)
        start = pd.Timestamp(cfg["split"]["test"][0])
        end = start + (hours - 1) * HOUR
        stack.spawn("fleet", fleet_args(str(start), str(end), speedup, bk, "Dongsi,Huairou"))
        if not wait_for(lambda: len(httpx.get(f"{base}/stations").json()) == 2, 30):
            raise RuntimeError("stations never appeared in the database")
        body = {"target": "Dongsi", "variables": ["pm25"], "mode": "manual",
                "params": {"value": 300}, "duration_h": 3, "label": "smoke"}  # fmt: skip
        resp = httpx.post(
            f"{base}/control/device",
            json=body,
            timeout=10,
            headers={"Authorization": f"Bearer {os.environ['AIRQ_API_TOKEN']}"},
        )
        result["command_status"], result["command_ok"] = resp.status_code, resp.json().get("ok")
        stack.procs["fleet"].wait(timeout=60)
        if not wait_for(lambda: _count_300(base) >= 1, 15):
            raise RuntimeError("the intervention never showed up in the database")
        active = httpx.get(f"{base}/control/active").json()
        result["active_interventions"] = len(active["interventions"])
        result["readings_300"] = _count_300(base)
        result["ok"] = result["command_status"] == 200 and bool(result["command_ok"])
    finally:
        stack.stop()
        broker_proc.terminate()
    return result


def _count_300(base: str) -> int:
    """Readings that show the intervention: the value 300 itself, or the edge filter's `rate_jump`
    flag (an instant jump to 300 is exactly what the edge is built to catch and null out)."""
    rows = httpx.get(f"{base}/readings/Dongsi", params={"hours": 48}).json()
    return sum(1 for r in rows if r["pm25"] == 300.0 or "rate_jump" in r["quality_flags"])
