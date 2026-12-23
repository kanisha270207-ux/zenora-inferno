"""Starts ZENORA INFERNO. Double-click START_WINDOWS.bat or START_MAC.command, or run:  python start.py

The first start installs what the app needs into a private folder (.venv), which takes a few minutes and needs the
internet. Later starts take seconds and work offline. Nothing outside this folder is changed.

  python start.py                            start the app
  python start.py reset-password you@x.org   print a new password for an account
  python start.py blazewatch                   recompute the Blazewatch results
"""

import hashlib
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND, VENV = ROOT / "backend", ROOT / ".venv"
PY = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
MARK = VENV / "installed.txt"


def stop(message: str) -> None:
    print("\n" + message)
    raise SystemExit(1)


def prepare() -> None:
    wanted = hashlib.sha256((BACKEND / "requirements.txt").read_bytes()).hexdigest() + sys.version.split()[0]
    if PY.exists() and MARK.exists() and MARK.read_text() == wanted:
        return
    if not (3, 12) <= sys.version_info[:2] <= (3, 14):
        stop(
            f"This needs Python 3.12, 3.13 or 3.14. You have {sys.version.split()[0]}.\nGet 3.13 from https://www.python.org/downloads/ and start again."
        )
    print("First start: installing what the app needs. This takes a few minutes.\n")
    try:
        subprocess.run([sys.executable, "-m", "venv", "--clear", str(VENV)], check=True)
        subprocess.run(
            [
                str(PY),
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                "--prefer-binary",
                "-r",
                str(BACKEND / "requirements.txt"),
            ],
            check=True,
        )
    except subprocess.CalledProcessError:
        stop("The installation did not finish. Check your internet connection and start again.")
    MARK.write_text(wanted)


def free_port() -> int:
    for port in range(8000, 8020):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)):
                return port
    stop("Ports 8000 to 8019 are all in use. Close another program and start again.")


def open_when_ready(url: str) -> None:
    for _ in range(240):
        try:
            urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url + "/api/health", timeout=2)
        except OSError:
            time.sleep(0.5)
            continue
        print(
            f"\n  ZENORA INFERNO is running at {url}\n  Keep this window open. Press Ctrl+C here to stop.\n", flush=True
        )
        if not os.environ.get("ZENORA_NO_BROWSER"):
            webbrowser.open(url)
        return
    print("The app is taking longer than expected. Look for an error above.")


def main() -> None:
    prepare()
    if len(sys.argv) > 1:
        raise SystemExit(subprocess.run([str(PY), "-m", "app.cli", *sys.argv[1:]], cwd=BACKEND).returncode)
    port = free_port()
    print("Starting...")
    threading.Thread(target=open_when_ready, args=(f"http://localhost:{port}",), daemon=True).start()
    env = {**os.environ, "LOG_LEVEL": os.environ.get("LOG_LEVEL", "WARNING")}
    try:
        subprocess.run(
            [
                str(PY),
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--log-level",
                "warning",
            ],
            cwd=BACKEND,
            env=env,
        )
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
