#!/usr/bin/env python3
"""One-command development launcher for the VEMU AI&ML platform.

Works the same way on Windows, Linux, and macOS:

    py run.py         # Windows
    python3 run.py    # Linux/macOS

It prepares the backend virtual environment, installs dependencies when needed,
creates a local ``backend/.env`` with fresh secrets on first use, starts the
executor, FastAPI API, and Vite frontend, and prints both the localhost URL and
the LAN URL to open from a phone or another computer.

Use ``py run.py --check`` (Windows) or ``python3 run.py --check`` (Linux/macOS)
to validate the setup without starting services. If a previous session left the
API, executor, or frontend running, use ``--stop`` to stop the processes holding
those ports; ``--restart`` stops them and starts a fresh copy.
"""
from __future__ import annotations

import argparse
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import NoReturn

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
VENV = BACKEND / ".venv"
IS_WINDOWS = os.name == "nt"
REQUIRED_PYTHON = (3, 10)
PYTHON_LAUNCH = "py run.py" if IS_WINDOWS else "python3 run.py"

FRONTEND_URL = "http://127.0.0.1:5173"
# Vite may bind `localhost` on IPv6 only, so probe both loopback addresses.
FRONTEND_URLS = (FRONTEND_URL, "http://localhost:5173")
API_URL = "http://127.0.0.1:8000"
# Older builds of the API do not expose /health, but always serve the docs.
API_PROBE_URLS = (f"{API_URL}/health", f"{API_URL}/api/docs")


def log(message: str) -> None:
    print(f"[vemu] {message}", flush=True)


def fail(message: str) -> NoReturn:
    print(f"[vemu] ERROR: {message}", file=sys.stderr, flush=True)
    raise SystemExit(1)


def venv_python() -> Path:
    return VENV / ("Scripts/python.exe" if IS_WINDOWS else "bin/python")


def run_checked(args: list[str], cwd: Path) -> None:
    display = " ".join(str(part) for part in args)
    log(f"Running: {display}")
    result = subprocess.run(args, cwd=str(cwd))
    if result.returncode != 0:
        fail(f"Command failed with exit code {result.returncode}: {display}")


def _python_is_usable(executable: Path) -> bool:
    try:
        result = subprocess.run(
            [str(executable), "-c", "import sys; print(sys.version_info[:2])"],
            cwd=str(BACKEND),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=30,
        )
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def ensure_backend() -> Path:
    if sys.version_info < REQUIRED_PYTHON:
        fail(
            "Python 3.10 or newer is required. "
            f"Current version: {sys.version.split()[0]}"
        )

    python = venv_python()
    if not python.exists():
        log("Creating backend/.venv ...")
        run_checked([sys.executable, "-m", "venv", str(VENV)], ROOT)
    elif not _python_is_usable(python):
        fail(
            "backend/.venv exists but cannot run on this machine. "
            f"Delete backend/.venv and rerun {PYTHON_LAUNCH}."
        )

    dependency_check = subprocess.run(
        [
            str(python),
            "-c",
            "import fastapi, uvicorn, multipart, pymongo, dns, openpyxl, "
            "reportlab, pdfplumber, docx",
        ],
        cwd=str(BACKEND),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if dependency_check.returncode != 0:
        log("Installing backend dependencies (this can take a minute) ...")
        run_checked(
            [str(python), "-m", "pip", "install", "-q", "-r", "requirements.txt"],
            BACKEND,
        )
    return python


def ensure_node() -> str:
    npm = shutil.which("npm")
    node = shutil.which("node")
    if not npm or not node:
        fail(
            "Node.js and npm are required. Install the current LTS release from "
            f"https://nodejs.org/ and rerun {PYTHON_LAUNCH}."
        )
    try:
        version = subprocess.check_output(
            [node, "--version"], text=True, stderr=subprocess.DEVNULL
        ).strip()
        major = int(version.lstrip("v").split(".", 1)[0])
    except (OSError, ValueError, subprocess.SubprocessError):
        fail("Node.js is installed but its version could not be read.")
    if major < 18:
        fail(f"Node.js 18 or newer is required. Detected {version}.")

    if not (FRONTEND / "node_modules" / "vite").exists():
        log("Installing frontend dependencies ...")
        run_checked([npm, "install", "--no-audit", "--no-fund"], FRONTEND)
    return npm


def _set_env_value(text: str, key: str, value: str) -> str:
    pattern = re.compile(rf"^{re.escape(key)}=.*$", re.MULTILINE)
    line = f"{key}={value}"
    if pattern.search(text):
        return pattern.sub(lambda _match: line, text)
    return text.rstrip() + f"\n{line}\n"


def ensure_backend_env() -> None:
    env_file = BACKEND / ".env"
    if env_file.exists():
        return

    template_file = BACKEND / ".env.example"
    if not template_file.exists():
        fail("backend/.env.example is missing; cannot create backend/.env.")
    text = template_file.read_text(encoding="utf-8")
    setup_token = secrets.token_urlsafe(32)
    text = _set_env_value(text, "JWT_SECRET_KEY", secrets.token_urlsafe(64))
    text = _set_env_value(text, "ADMIN_SETUP_TOKEN", setup_token)
    text = _set_env_value(
        text, "EXECUTOR_SHARED_SECRET", secrets.token_urlsafe(32)
    )
    text = _set_env_value(text, "TRUST_PROXY_HEADERS", "true")
    env_file.write_text(text, encoding="utf-8")
    log("Created backend/.env with fresh development secrets.")
    log(f"First-admin setup token (also saved in backend/.env): {setup_token}")


def warn_about_loopback_frontend_url() -> None:
    env_file = FRONTEND / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("VITE_API_BASE_URL="):
            value = stripped.split("=", 1)[1].strip().lower()
            if "127.0.0.1" in value or "localhost" in value:
                log(
                    "NOTE: frontend/.env points the browser at loopback. Phones "
                    "and other laptops cannot use that address. Remove the "
                    "VITE_API_BASE_URL line to use the built-in Vite proxy."
                )


def lan_ip() -> str | None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # This does not send traffic; it only asks the OS which local interface
        # would be used for an outbound connection.
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        return None
    finally:
        sock.close()


def port_owner(port: int) -> tuple[int, str] | None:
    """Return ``(pid, command line)`` for the process listening on *port*.

    This is a best-effort diagnostic used only when a port is already taken.
    ``lsof`` may be missing on minimal Linux installs, in which case ``None``
    is returned and the caller falls back to a generic message.
    """
    try:
        if IS_WINDOWS:
            script = (
                f"$conn = Get-NetTCPConnection -LocalPort {port} -State Listen "
                "-ErrorAction SilentlyContinue | Select-Object -First 1; "
                "if ($conn) { $proc = Get-CimInstance Win32_Process "
                "-Filter ('ProcessId = ' + $conn.OwningProcess); "
                "Write-Output ($conn.OwningProcess); "
                "Write-Output ($proc.CommandLine) }"
            )
            output = subprocess.check_output(
                [
                    "powershell",
                    "-NoProfile",
                    "-NonInteractive",
                    "-Command",
                    script,
                ],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=20,
            )
            lines = output.strip().splitlines()
            if not lines or not lines[0].strip().isdigit():
                return None
            return int(lines[0].strip()), (
                lines[1].strip() if len(lines) > 1 else ""
            )

        output = subprocess.check_output(
            ["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=10,
        )
        lines = [line.strip() for line in output.splitlines() if line.strip()]
        if not lines:
            return None
        pid = int(lines[0])
        command = subprocess.check_output(
            ["ps", "-p", str(pid), "-o", "command="],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=10,
        )
        return pid, command.strip()
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def stop_listener(pid: int) -> None:
    """Stop a process that is holding one of the development ports."""
    try:
        if IS_WINDOWS:
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15,
            )
        else:
            # Do not use killpg here: the listener was not started by us and
            # may share a process group with the user's terminal.
            os.kill(pid, signal.SIGTERM)
    except (OSError, subprocess.SubprocessError):
        pass


def looks_like_dev_server(command: str) -> bool:
    lowered = command.lower()
    return any(
        marker in lowered
        for marker in ("uvicorn", "vite", "npm", "node", "python")
    )


def _can_bind(host: str, port: int) -> tuple[bool, OSError | None]:
    """Try to bind *port*; return ``(ok, error)`` without listening."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind((host, port))
            return True, None
        except OSError as exc:
            return False, exc


def _describe_owner(pid: int, command: str) -> str:
    return f"PID {pid}" + (f": {command}" if command else "")


def ensure_port_available(
    host: str,
    port: int,
    label: str,
    *,
    free: bool = False,
    wait_seconds: float = 10.0,
) -> None:
    """Require that *port* can be bound.

    When ``free`` is true, development servers found on the port are stopped
    first. A socket can briefly remain unbindable after its listener exits
    (for example Windows keeps recently closed connections around), so retry
    until both the bind succeeds or the wait expires.
    """
    deadline = time.monotonic() + wait_seconds
    last_error: OSError | None = None
    stopped: set[int] = set()

    while True:
        ok, last_error = _can_bind(host, port)
        if ok:
            return

        owner = port_owner(port)
        if owner is None:
            # Nothing is listening. This is normally a transient socket state
            # after a stop; wait for it to clear instead of reporting a false
            # "port in use" error.
            if time.monotonic() >= deadline:
                break
            time.sleep(0.25)
            continue

        pid, command = owner
        details = _describe_owner(pid, command)

        if not free:
            fail(
                f"{label} port {port} is already in use by {details}. "
                "Stop that process, or rerun with --restart to stop it "
                "automatically and start again."
            )
        if not looks_like_dev_server(command):
            fail(
                f"{label} port {port} is held by {details}. Refusing to stop "
                "it automatically because it does not look like a development "
                "service; stop it manually and retry."
            )
        if pid in stopped:
            # We already asked this process to stop; give it a moment.
            if time.monotonic() >= deadline:
                fail(
                    f"{label} port {port} is still held by {details} after "
                    "attempting to stop it. Stop that process manually and retry."
                )
            time.sleep(0.25)
            continue

        log(f"Stopping {label} port {port} owner ({details}) ...")
        stop_listener(pid)
        stopped.add(pid)
        deadline = time.monotonic() + wait_seconds
        time.sleep(0.5)

    owner = port_owner(port)
    if owner is not None:
        pid, command = owner
        fail(
            f"{label} port {port} is still in use by {_describe_owner(pid, command)} "
            "after attempting to stop it. Stop that process manually and retry."
        )
    fail(
        f"{label} port {port} is not available. Wait a moment and retry. "
        f"({last_error})"
    )


def stop_port(port: int, label: str, *, wait_seconds: float = 10.0) -> None:
    """Stop development servers listening on *port*.

    Unlike :func:`ensure_port_available` this does not require a test bind to
    succeed: its only job is to make sure nothing is listening. That keeps
    ``--stop`` reliable even while the OS is retiring a closed socket.
    """
    deadline = time.monotonic() + wait_seconds
    stopped: set[int] = set()

    while True:
        owner = port_owner(port)
        if owner is None:
            return

        pid, command = owner
        details = _describe_owner(pid, command)
        if not looks_like_dev_server(command):
            fail(
                f"{label} port {port} is held by {details}. Refusing to stop "
                "it automatically because it does not look like a development "
                "service; stop it manually and retry."
            )
        if pid in stopped:
            if time.monotonic() >= deadline:
                fail(
                    f"{label} port {port} is still held by {details} after "
                    "attempting to stop it. Stop that process manually and retry."
                )
            time.sleep(0.25)
            continue

        log(f"Stopping {label} port {port} owner ({details}) ...")
        stop_listener(pid)
        stopped.add(pid)
        # Resetting the deadline is safe: each new PID is a new process, and a
        # PID we already stopped can only consume the original wait budget.
        deadline = max(deadline, time.monotonic() + wait_seconds)
        time.sleep(0.5)


def stop_development_ports() -> None:
    """Stop development servers holding the API, executor, or frontend port."""
    stop_port(8000, "API")
    stop_port(8100, "Executor")
    stop_port(5173, "Frontend")


def start_process(name: str, args: list[str], cwd: Path) -> subprocess.Popen:
    environment = os.environ.copy()
    environment["PYTHONUNBUFFERED"] = "1"
    environment["PYTHONIOENCODING"] = "utf-8"
    kwargs: dict = {"cwd": str(cwd), "env": environment}
    if IS_WINDOWS:
        kwargs["creationflags"] = getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0
        )
    else:
        kwargs["start_new_session"] = True
    process = subprocess.Popen(args, **kwargs)
    log(f"{name} started (PID {process.pid}).")
    return process


def stop_process(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    try:
        if IS_WINDOWS:
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15,
            )
        else:
            os.killpg(os.getpgid(process.pid), signal.SIGTERM)
    except (OSError, subprocess.SubprocessError):
        try:
            process.terminate()
        except OSError:
            pass


# Local loopback probes must never be routed through an HTTP proxy.
_URL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def url_reachable(url: str) -> bool:
    """Return True when *url* answers, including for 4xx/5xx HTTP responses."""
    try:
        with _URL_OPENER.open(url, timeout=2) as response:
            return response.status < 500
    except urllib.error.HTTPError as exc:
        return exc.code < 500
    except (OSError, ValueError):
        return False


def any_url_reachable(urls: tuple[str, ...]) -> bool:
    return any(url_reachable(url) for url in urls)


def print_already_running() -> None:
    print("", flush=True)
    print("The platform is already running - nothing else to start.", flush=True)
    print("", flush=True)
    print(f"  This computer:   {FRONTEND_URL}", flush=True)
    print(f"  API docs:        {API_URL}/api/docs", flush=True)
    print("", flush=True)
    print("If those URLs belong to an old copy of the project, stop it first:", flush=True)
    print("  py run.py --stop            (Windows)", flush=True)
    print("  python3 run.py --stop       (Linux/macOS)", flush=True)
    print("", flush=True)


def print_urls() -> None:
    address = lan_ip()
    print("", flush=True)
    print("  VEMU AI&ML platform is starting", flush=True)
    print("  ------------------------------------------------", flush=True)
    print("  This computer:   http://127.0.0.1:5173", flush=True)
    if address:
        print(f"  Phone / laptops: http://{address}:5173", flush=True)
    print("  API docs:        http://127.0.0.1:8000/api/docs", flush=True)
    print("  ------------------------------------------------", flush=True)
    print(
        "  For mobile: connect the device to the same Wi-Fi and allow Node.js\n"
        "  through the firewall on private networks. Keep this window open;\n"
        "  press Ctrl+C to stop all services.",
        flush=True,
    )
    print("", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument(
        "--stop",
        "--free-ports",
        dest="stop",
        action="store_true",
        help=(
            "stop development servers that are holding the API, executor, or "
            "frontend port, then exit"
        ),
    )
    action.add_argument(
        "--restart",
        action="store_true",
        help=(
            "stop development servers that are holding those ports, then "
            "start the platform"
        ),
    )
    action.add_argument(
        "--check",
        action="store_true",
        help="validate Python/Node dependencies and configuration, then exit",
    )
    args = parser.parse_args()

    if args.stop:
        stop_development_ports()
        log("Development servers stopped. Ports 5173, 8000, and 8100 are free.")
        return 0

    # Starting an already-running platform is a normal thing to do. Report the
    # existing URLs instead of failing with a port-in-use error.
    if not args.check and not args.restart:
        if any_url_reachable(FRONTEND_URLS) and any_url_reachable(API_PROBE_URLS):
            print_already_running()
            return 0

    ensure_backend_env()
    python = ensure_backend()
    npm = ensure_node()
    warn_about_loopback_frontend_url()

    if args.check:
        log(f"Environment check passed. Start the platform with: {PYTHON_LAUNCH}")
        return 0

    if args.restart:
        stop_development_ports()
    else:
        ensure_port_available("127.0.0.1", 8000, "API")
        ensure_port_available("127.0.0.1", 8100, "Executor")
        ensure_port_available("0.0.0.0", 5173, "Frontend")

    processes: list[tuple[str, subprocess.Popen]] = []
    try:
        processes.append(
            (
                "Executor",
                start_process(
                    "Executor",
                    [
                        str(python),
                        "-m",
                        "uvicorn",
                        "executor.executor_service:app",
                        "--host",
                        "127.0.0.1",
                        "--port",
                        "8100",
                    ],
                    BACKEND,
                ),
            )
        )
        processes.append(
            (
                "API",
                start_process(
                    "API",
                    [
                        str(python),
                        "-m",
                        "uvicorn",
                        "app.main:app",
                        "--host",
                        "127.0.0.1",
                        "--port",
                        "8000",
                    ],
                    BACKEND,
                ),
            )
        )
        processes.append(
            (
                "Frontend",
                start_process(
                    "Frontend",
                    [npm, "run", "dev", "--", "--host", "0.0.0.0"],
                    FRONTEND,
                ),
            )
        )

        print_urls()

        while True:
            for name, process in processes:
                code = process.poll()
                if code is not None:
                    log(f"{name} exited with code {code}. Shutting down.")
                    return code or 1
            time.sleep(0.75)
    except KeyboardInterrupt:
        log("Stopping all services ...")
        return 0
    finally:
        for _name, process in reversed(processes):
            stop_process(process)
        log("All services stopped.")


if __name__ == "__main__":
    raise SystemExit(main())
