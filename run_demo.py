#!/usr/bin/env python3
"""Start everything for a demo: PlateWatch (the live scraping agents) and the plates desk, plus Plate AI's own
model when Ollama has it. Opens both in the browser and keeps them running until you close the window.

Run it through the one-click wrappers, which set up Python first:
    Mac:      double-click "Start Demo.command"   (or:  ./start_demo.sh)
    Windows:  double-click "Start Demo.bat"

Or directly with the project's Python:   .venv/bin/python run_demo.py   [options]
    --desk-port 8766        the desk's port        (or DESK_PORT)
    --platewatch-port 8790  PlateWatch's port      (or PLATEWATCH_PORT)
    --lan                   let other devices on the network open the desk
    --rules                 Plate AI without a local model, even if Ollama has one
    --fresh-data            restart PlateWatch from the snapshot in demo/seed (drops what it scraped here)
    --no-browser            do not open the browser
    --check                 set up and test, then exit without starting anything

Nothing here needs editing. Runtime files (logs, PlateWatch's database) live in .demo/, which git ignores.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SEED = ROOT / "demo" / "seed"
RUN = ROOT / ".demo"
LOGS = RUN / "logs"
PW_DATA = RUN / "platewatch"
PW_DIR = ROOT / "PlateWatch"
AUTH_DB = ROOT / "data" / "auth" / "accounts.sqlite3"
PLATE_AI_DIR = ROOT / "plate_ai"

DEMO_EMAIL = os.environ.get("DEMO_EMAIL", "demo@plates.local")
DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD", "Plates2026")
DEMO_NAME = "Demo admin"

IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform == "win32"

GREEN, AMBER, RED, DIM, BOLD, RESET = "\033[32m", "\033[33m", "\033[31m", "\033[2m", "\033[1m", "\033[0m"
if IS_WIN:
    os.system("")  # turn on colour codes in the Windows console
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass


def say(msg: str = "") -> None:
    print(msg, flush=True)


def step(msg: str) -> None:
    say(f"{BOLD}›{RESET} {msg}")


def ok(msg: str) -> None:
    say(f"  {GREEN}✓{RESET} {msg}")


def warn(msg: str) -> None:
    say(f"  {AMBER}!{RESET} {msg}")


def fail(msg: str) -> None:
    say(f"  {RED}✗ {msg}{RESET}")


# --------------------------------------------------------------------------- environment


def base_env() -> dict:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUNBUFFERED"] = "1"
    return env


def sklearn_dylibs() -> Path | None:
    spec = importlib.util.find_spec("sklearn")
    if not spec or not spec.submodule_search_locations:
        return None
    path = Path(list(spec.submodule_search_locations)[0]) / ".dylibs"
    return path if (path / "libomp.dylib").exists() else None


SELF_TEST = r"""
import sys
sys.path.insert(0, ".")
import lightgbm, sklearn, joblib
from src.predict import predict_plate
r = predict_plate(777, "private", 17)
joblib.load("models/market_model.joblib")
print("SELFTEST_OK")
"""


def self_test(env: dict) -> tuple[bool, str]:
    try:
        proc = subprocess.run(
            [sys.executable, "-c", SELF_TEST], cwd=ROOT, env=env, capture_output=True, text=True, timeout=600
        )
    except subprocess.TimeoutExpired:
        return False, "the model check took over 10 minutes"
    out = (proc.stdout or "") + (proc.stderr or "")
    return "SELFTEST_OK" in out, out.strip().splitlines()[-1] if out.strip() else f"exit {proc.returncode}"


def model_env(env: dict) -> dict:
    """The pricing models need LightGBM, which needs OpenMP. Find a setup where they load."""
    step("Checking the pricing models")
    if not IS_MAC:
        good, detail = self_test(env)
        if good:
            ok("models load and price a plate")
            return env
        fail(f"the models did not load: {detail}")
        sys.exit(1)

    # macOS: LightGBM looks for libomp only in Homebrew's folder. scikit-learn ships its own copy, so point
    # LightGBM at that one (one OpenMP for both, which also avoids the 'libomp already initialised' clash).
    tries = []
    dylibs = sklearn_dylibs()
    if dylibs:
        e = dict(env)
        e["DYLD_LIBRARY_PATH"] = os.pathsep.join(filter(None, [str(dylibs), env.get("DYLD_LIBRARY_PATH")]))
        e["KMP_DUPLICATE_LIB_OK"] = "TRUE"
        tries.append(("scikit-learn's OpenMP", e))
    e = dict(env)
    e["KMP_DUPLICATE_LIB_OK"] = "TRUE"
    tries.append(("Homebrew's OpenMP", e))
    last = ""
    for label, e in tries:
        good, last = self_test(e)
        if good:
            ok(f"models load and price a plate ({label})")
            return e
    brew = shutil.which("brew") or next((b for b in ("/opt/homebrew/bin/brew", "/usr/local/bin/brew") if Path(b).exists()), None)
    if brew:
        warn("installing OpenMP with Homebrew (one time, about a minute)")
        subprocess.run([brew, "install", "libomp"], check=False)
        for label, e in reversed(tries):
            good, last = self_test(e)
            if good:
                ok(f"models load and price a plate ({label})")
                return e
    fail(f"the pricing models did not load: {last}")
    say("    Fix: install Homebrew (https://brew.sh), then run:  brew install libomp   and start the demo again.")
    sys.exit(1)


# --------------------------------------------------------------------------- data and accounts


def last_heard(db: Path) -> str:
    """When this PlateWatch database last heard from a website ('' when it never did, or cannot be read)."""
    if not db.exists():
        return ""
    try:
        con = sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro", uri=True, timeout=5)
        try:
            return con.execute("SELECT MAX(finished) FROM runs WHERE status = 'ok'").fetchone()[0] or ""
        finally:
            con.close()
    except sqlite3.Error:
        return ""


def seed_files(fresh: bool, running: bool = False) -> None:
    """First start: begin from the snapshot in demo/seed. After an update that brings a newer snapshot than what
    this machine last scraped: move to the newer one (the old database is kept beside it)."""
    step("Preparing data")
    db = PW_DATA / "platewatch.db"
    newer = db.exists() and not fresh and not running and last_heard(SEED / "platewatch.db") > last_heard(db)
    copies = [
        (SEED / "market_model.joblib", ROOT / "models" / "market_model.joblib"),
        (SEED / "plate_model_live.joblib", ROOT / "models" / "plate_model_live.joblib"),
        (SEED / "live" / "plates_live_data.csv", ROOT / "data" / "live" / "plates_live_data.csv"),
        (SEED / "live" / "plates_live_model.csv", ROOT / "data" / "live" / "plates_live_model.csv"),
    ]
    for src, dst in copies:
        if src.exists() and (newer or not dst.exists()):
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    PW_DATA.mkdir(parents=True, exist_ok=True)
    if newer:
        kept = PW_DATA / "before-update"
        shutil.rmtree(kept, ignore_errors=True)
        kept.mkdir()
        for old in PW_DATA.glob("platewatch.db*"):
            shutil.move(str(old), str(kept / old.name))
    if fresh:
        for leftover in PW_DATA.glob("platewatch.db*"):
            leftover.unlink()
    if not db.exists():
        shutil.copy2(SEED / "platewatch.db", db)
        ok("PlateWatch starts from the newest snapshot of every listing it has tracked")
    else:
        ok("PlateWatch continues from its own database")
    ok("models and live data in place")


DEMO_USER = r"""
import sys
sys.path.insert(0, ".")
from src.auth import service
if service.has_users():
    emails = [u["email"] for u in service.list_users()]
    print("HAS_USERS", sys.argv[1] in emails)
else:
    service.signup(name=sys.argv[3], email=sys.argv[1], password=sys.argv[2], org="Tatweer")
    print("CREATED")
"""


def ensure_account(env: dict) -> str:
    step("Checking sign-in")
    proc = subprocess.run(
        [sys.executable, "-c", DEMO_USER, DEMO_EMAIL, DEMO_PASSWORD, DEMO_NAME],
        cwd=ROOT, env=env, capture_output=True, text=True,
    )
    out = proc.stdout.strip()
    if "CREATED" in out:
        ok("demo administrator created")
        return "demo"
    if "HAS_USERS True" in out:
        ok("demo administrator ready")
        return "demo"
    if "HAS_USERS" in out:
        ok("this desk already has accounts: sign in with yours")
        return "own"
    warn(f"could not check accounts: {(proc.stderr or out).strip().splitlines()[-1:]}")
    return "unknown"


# --------------------------------------------------------------------------- Plate AI model (optional)


# these calls stay on this machine: never through a proxy (a Mac's system proxy also catches 127.0.0.1)
_LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def http_json(url: str, payload: dict | None = None, timeout: float = 3) -> dict | None:
    try:
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"} if data else {})
        with _LOCAL.open(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8") or "{}")
    except Exception:
        return None


def ollama_binary() -> str | None:
    found = shutil.which("ollama")
    if found:
        return found
    for cand in (
        "/Applications/Ollama.app/Contents/Resources/ollama",
        "/usr/local/bin/ollama",
        "/opt/homebrew/bin/ollama",
        str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"),
    ):
        if cand and Path(cand).exists():
            return cand
    return None


def plate_ai_mode(force_rules: bool, children: list) -> tuple[str, str]:
    """('ollama', 'plate-ai') when the fine-tuned model is available, else ('rules', '')."""
    step("Plate AI")
    if force_rules:
        ok("built-in mode (rules, guide and charts)")
        return "rules", ""
    tags = http_json("http://127.0.0.1:11434/api/tags")
    binary = ollama_binary()
    gguf = PLATE_AI_DIR / "plate-ai-q8_0.gguf"
    if tags is None and binary:
        if IS_MAC and Path("/Applications/Ollama.app").exists():
            subprocess.Popen(["open", "-g", "-a", "Ollama"])
        else:
            log = open(LOGS / "ollama.log", "ab")
            children.append(("Ollama", subprocess.Popen([binary, "serve"], stdout=log, stderr=log)))
        for _ in range(30):
            time.sleep(1)
            tags = http_json("http://127.0.0.1:11434/api/tags")
            if tags is not None:
                break
    if tags is None:
        ok("built-in mode (rules, guide and charts). Ollama is not installed, which is fine")
        return "rules", ""
    names = {m.get("name", "").split(":")[0] for m in tags.get("models", [])}
    if "plate-ai" not in names and gguf.exists() and binary:
        warn("adding the plate-ai model to Ollama (one time, a minute or two)")
        subprocess.run([binary, "create", "plate-ai", "-f", "Modelfile"], cwd=PLATE_AI_DIR, check=False)
        tags = http_json("http://127.0.0.1:11434/api/tags") or {}
        names = {m.get("name", "").split(":")[0] for m in tags.get("models", [])}
    if "plate-ai" in names:
        # load it now so the first question is quick, and keep it loaded for the demo
        http_json("http://127.0.0.1:11434/api/generate", {"model": "plate-ai", "prompt": "", "keep_alive": "4h"}, timeout=1)
        ok("full mode: the fine-tuned plate-ai model on Ollama")
        return "ollama", "plate-ai"
    ok("built-in mode (rules, guide and charts). The plate-ai model is not on this machine")
    return "rules", ""


# --------------------------------------------------------------------------- servers


def port_free(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def is_platewatch(port: int) -> bool:
    return (http_json(f"http://127.0.0.1:{port}/api/health") or {}).get("app") == "PlateWatch"


def outdated_platewatch(port: int) -> bool:
    """An older version still answers there, e.g. the demo window from before an update was never closed."""
    health = http_json(f"http://127.0.0.1:{port}/api/health") or {}
    if health.get("app") != "PlateWatch":
        return False
    source = (PW_DIR / "platewatch" / "__init__.py").read_text(encoding="utf-8")
    return f'__version__ = "{health.get("version")}"' not in source


def is_desk(port: int) -> bool:
    return "has_users" in (http_json(f"http://127.0.0.1:{port}/api/auth/status") or {})


def pick_port(want: int, mine) -> tuple[int, bool]:
    """(port, already_running). Reuses our own server on that port, else moves up to the next free one."""
    for port in range(want, want + 20):
        if mine(port):
            return port, True
        if port_free(port) and port_free(port, "0.0.0.0"):
            return port, False
    raise SystemExit(f"No free port near {want}.")


class Server:
    def __init__(self, name: str, args: list[str], cwd: Path, env: dict, health, log_name: str):
        self.name, self.args, self.cwd, self.env, self.health = name, args, cwd, env, health
        self.log_path = LOGS / log_name
        self.proc: subprocess.Popen | None = None
        self.restarts = 0

    def start(self) -> None:
        log = open(self.log_path, "ab")
        log.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} start {self.name}\n".encode())
        log.flush()
        # same console / process group as this window, so closing it (or Ctrl+C) stops the servers too
        self.proc = subprocess.Popen(self.args, cwd=self.cwd, env=self.env, stdin=subprocess.DEVNULL, stdout=log, stderr=log)

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def stop(self) -> None:
        if not self.alive():
            return
        try:
            if IS_WIN:
                subprocess.run(["taskkill", "/PID", str(self.proc.pid), "/T", "/F"], capture_output=True)
            else:
                self.proc.terminate()
            self.proc.wait(timeout=10)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass


def wait_until(check, seconds: int, server: Server | None = None) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        if server is not None and not server.alive():
            return False
        time.sleep(1)
    return False


def tail(path: Path, n: int = 15) -> str:
    try:
        return "\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines()[-n:])
    except OSError:
        return ""


# --------------------------------------------------------------------------- main


def main() -> int:
    ap = argparse.ArgumentParser(description="Start PlateWatch and the plates desk for a demo.")
    ap.add_argument("--desk-port", type=int, default=int(os.environ.get("DESK_PORT") or 8766))
    ap.add_argument("--platewatch-port", type=int, default=int(os.environ.get("PLATEWATCH_PORT") or 8790))
    ap.add_argument("--lan", action="store_true")
    ap.add_argument("--rules", action="store_true")
    ap.add_argument("--fresh-data", action="store_true")
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    say()
    say(f"{BOLD}Plates desk · demo{RESET}  {DIM}{ROOT}{RESET}")
    say(f"{DIM}Python {platform.python_version()} on {platform.system()} {platform.machine()}{RESET}")
    say()
    if sys.version_info[:2] != (3, 12):
        warn(f"made for Python 3.12; this is {platform.python_version()}. Use the Start Demo wrapper if anything fails.")
    missing = [m for m in ("fastapi", "uvicorn", "pandas", "lightgbm", "sklearn", "xlsxwriter") if importlib.util.find_spec(m) is None]
    if missing:
        fail(f"missing packages: {', '.join(missing)}. Start through 'Start Demo' so they get installed.")
        return 1

    if not args.check and outdated_platewatch(args.platewatch_port):
        fail("an older version is still running on this computer.")
        say("  Close its window (or press Ctrl+C in it), then start this one again.")
        return 1

    LOGS.mkdir(parents=True, exist_ok=True)
    env = base_env()
    seed_files(args.fresh_data, running=is_platewatch(args.platewatch_port))
    env = model_env(env)
    account = ensure_account(env)
    if args.check:
        say()
        ok("setup check passed")
        return 0

    children: list = []
    llm, model = plate_ai_mode(args.rules, children)

    step("Starting servers")
    pw_port, pw_running = pick_port(args.platewatch_port, is_platewatch)
    desk_port, desk_running = pick_port(args.desk_port, is_desk)
    host = "0.0.0.0" if args.lan else "127.0.0.1"

    pw_env = dict(env)
    pw_env["PLATEWATCH_DATA"] = str(PW_DATA)
    pw = Server(
        "PlateWatch", [sys.executable, "-m", "platewatch", "--port", str(pw_port), "--no-browser"],
        PW_DIR, pw_env, lambda: is_platewatch(pw_port), "platewatch.log",
    )
    desk_env = dict(env)
    desk_env["PLATEWATCH_URL"] = f"http://127.0.0.1:{pw_port}"
    desk_env["ASSISTANT_LLM"] = llm
    if model:
        desk_env["ASSISTANT_MODEL"] = model
    desk = Server(
        "Desk", [sys.executable, "-m", "uvicorn", "app:app", "--host", host, "--port", str(desk_port)],
        ROOT, desk_env, lambda: is_desk(desk_port), "desk.log",
    )

    servers = []
    for server, running in ((pw, pw_running), (desk, desk_running)):
        if running:
            ok(f"{server.name} is already running, using it")
        else:
            server.start()
            servers.append(server)

    def shutdown(*_, code: int = 0):
        say()
        step("Stopping")
        for s in servers:
            s.stop()
        for _, proc in children:
            try:
                proc.terminate()
            except Exception:
                pass
        ok("stopped. Run Start Demo again any time.")
        os._exit(code)

    for sig in (signal.SIGINT, signal.SIGTERM, getattr(signal, "SIGHUP", None), getattr(signal, "SIGBREAK", None)):
        if sig is not None:
            try:
                signal.signal(sig, shutdown)
            except (ValueError, OSError):
                pass

    if not pw_running:
        if wait_until(pw.health, 90, pw):
            ok(f"PlateWatch  http://127.0.0.1:{pw_port}")
        else:
            fail("PlateWatch did not start. Last lines of its log:")
            say(tail(pw.log_path))
            shutdown(code=1)
    say(f"  {DIM}desk loading the books and models (up to a minute the first time)…{RESET}")
    if not desk_running:
        if wait_until(desk.health, 300, desk):
            ok(f"Desk        http://127.0.0.1:{desk_port}")
        else:
            fail("the desk did not start. Last lines of its log:")
            say(tail(desk.log_path))
            shutdown(code=1)

    if IS_MAC:  # keep the Mac awake (screen included) while the demo runs
        try:
            children.append(("caffeinate", subprocess.Popen(["caffeinate", "-dimsu", "-w", str(os.getpid())])))
        except OSError:
            pass

    desk_url = f"http://127.0.0.1:{desk_port}/"
    pw_url = f"http://127.0.0.1:{pw_port}/"
    if not args.no_browser:
        webbrowser.open(pw_url)
        time.sleep(1.0)
        webbrowser.open(desk_url)

    lan_line = ""
    if args.lan:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("10.255.255.255", 1))
                lan_line = f"  Other devices:  http://{s.getsockname()[0]}:{desk_port}/"
        except OSError:
            pass

    say()
    say(f"{GREEN}{BOLD}Ready.{RESET}")
    say(f"  Desk:        {desk_url}")
    say(f"  PlateWatch:  {pw_url}")
    if lan_line:
        say(lan_line)
    if account == "demo":
        say(f"  Sign in:     {DEMO_EMAIL}  /  {DEMO_PASSWORD}")
    say(f"  Plate AI:    {'plate-ai model' if llm == 'ollama' else 'built-in mode'}")
    say(f"  {DIM}Logs: {LOGS}{RESET}")
    say()
    say(f"{DIM}Keep this window open during the demo. Close it or press Ctrl+C to stop everything.{RESET}")

    # keep both servers up: restart one if it ever stops
    while True:
        time.sleep(5)
        for s in servers:
            if not s.alive() and s.restarts < 20:
                s.restarts += 1
                warn(f"{s.name} stopped; restarting it (see {s.log_path.name})")
                s.start()
                if wait_until(s.health, 300, s):
                    ok(f"{s.name} is back")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
