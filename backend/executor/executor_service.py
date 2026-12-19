"""
Dedicated Isolated Code Execution Microservice.

Runs as a separate OS process on port 8100 (or invoked as an isolated worker).
It never executes student code inside the main FastAPI application process.

Isolation controls
------------------
Docker sandbox (the only supported production mode):
  - ``--network none``: no outbound or inbound network
  - ``--read-only`` root filesystem with a per-job writable workspace
  - ``--cap-drop ALL`` and ``no-new-privileges``
  - memory, CPU, PID, and open-file limits
  - non-root user, no application secrets in the container environment
  - container killed and removed after every test case

POSIX process runner (development only):
  - POSIX rlimits: RLIMIT_CPU, RLIMIT_AS, RLIMIT_FSIZE, RLIMIT_NPROC
  - New session/process group per run, killed as a group on timeout
  - Per-job temporary directory with automatic cleanup
  - Sanitized environment (no application secrets)

Windows process runner (development only):
  - Windows Job Object with process-memory and active-process limits
  - CREATE_SUSPENDED -> assign Job Object -> resume, avoiding a limit race
  - Strict wall-clock timeout with process-tree termination
  - Per-job temporary directory with automatic cleanup

Production refuses to start unless ``EXECUTOR_SANDBOX=docker`` (recommended) or
``EXECUTOR_SANDBOX=disabled``. ``process`` is accepted only with the explicit
``EXECUTOR_ALLOW_UNSANDBOXED=true`` acknowledgement.
"""
from __future__ import annotations

import hmac
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

# Match the API process: load backend/.env, but let real environment variables
# (systemd EnvironmentFile, Render, a shell export) take priority. Without this
# the executor started by run.py used the placeholder secret while the API used
# the secret from .env, so every HTTP execution was rejected with 403 and
# silently fell back to spawning a worker process.
load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)

IS_WINDOWS = os.name == "nt"

if not IS_WINDOWS:  # pragma: no cover - exercised on POSIX deployment hosts
    import resource
    import signal

DEFAULT_EXECUTOR_SECRET = "CHANGE_ME_EXECUTOR_INTERNAL_SECRET"
EXECUTOR_SHARED_SECRET = os.getenv(
    "EXECUTOR_SHARED_SECRET",
    DEFAULT_EXECUTOR_SECRET,
)
IS_PRODUCTION = os.getenv("ENVIRONMENT", "development").strip().lower() == "production"
SANDBOX_MODE = os.getenv("EXECUTOR_SANDBOX", "auto").strip().lower()
DOCKER_IMAGE = os.getenv("EXECUTOR_DOCKER_IMAGE", "vemu-executor:latest")
ALLOW_UNSANDBOXED = os.getenv("EXECUTOR_ALLOW_UNSANDBOXED", "false").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}

if SANDBOX_MODE not in {"auto", "docker", "process", "disabled"}:
    raise RuntimeError(
        "EXECUTOR_SANDBOX must be one of: auto, docker, process, disabled."
    )

if IS_PRODUCTION and (
    "CHANGE_ME" in EXECUTOR_SHARED_SECRET.upper()
    or len(EXECUTOR_SHARED_SECRET) < 32
):
    raise RuntimeError(
        "Refusing to start the executor in production with the default "
        "EXECUTOR_SHARED_SECRET. Set a unique random secret of at least 32 characters."
    )

if IS_PRODUCTION and SANDBOX_MODE == "auto":
    raise RuntimeError(
        "Refusing to start the executor in production with EXECUTOR_SANDBOX=auto. "
        "Set EXECUTOR_SANDBOX=docker (recommended) or EXECUTOR_SANDBOX=disabled."
    )
if IS_PRODUCTION and SANDBOX_MODE == "process" and not ALLOW_UNSANDBOXED:
    raise RuntimeError(
        "Refusing to run unsandboxed code in production. Use "
        "EXECUTOR_SANDBOX=docker, disable coding, or explicitly set "
        "EXECUTOR_ALLOW_UNSANDBOXED=true after accepting the risk."
    )

# Limit simultaneous compiler/runtime processes so a burst of submissions
# cannot exhaust the host. Each execution already has its own memory/time limits.
EXECUTOR_MAX_CONCURRENCY = max(1, int(os.getenv("EXECUTOR_MAX_CONCURRENCY", "2")))
_EXECUTION_SLOTS = threading.BoundedSemaphore(EXECUTOR_MAX_CONCURRENCY)

_DOCKER_AVAILABLE: Optional[bool] = None
_DOCKER_IMAGE_AVAILABLE: Optional[bool] = None
_DOCKER_CHECKED_AT = 0.0
_DOCKER_IMAGE_CHECKED_AT = 0.0
# Docker Desktop or the daemon can be restarted while the executor keeps
# running. Cache probes briefly so a transient outage heals without a restart,
# but do not pay for a `docker info` call on every health check.
_DOCKER_CHECK_TTL_SECONDS = 20.0
_DOCKER_LOCK = threading.Lock()


def _docker_available() -> bool:
    """Check the Docker daemon (the binary alone is not enough)."""
    global _DOCKER_AVAILABLE, _DOCKER_CHECKED_AT
    now = time.time()
    if (
        _DOCKER_AVAILABLE is not None
        and now - _DOCKER_CHECKED_AT < _DOCKER_CHECK_TTL_SECONDS
    ):
        return _DOCKER_AVAILABLE
    with _DOCKER_LOCK:
        now = time.time()
        if (
            _DOCKER_AVAILABLE is not None
            and now - _DOCKER_CHECKED_AT < _DOCKER_CHECK_TTL_SECONDS
        ):
            return _DOCKER_AVAILABLE
        if not shutil.which("docker"):
            _DOCKER_AVAILABLE = False
            _DOCKER_CHECKED_AT = now
            return False
        try:
            probe = subprocess.run(
                ["docker", "info", "--format", "{{.ServerVersion}}"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            _DOCKER_AVAILABLE = probe.returncode == 0
        except (OSError, subprocess.SubprocessError):
            _DOCKER_AVAILABLE = False
        _DOCKER_CHECKED_AT = now
        return _DOCKER_AVAILABLE


def _docker_image_available() -> bool:
    """Check that the configured sandbox image exists (auto mode only)."""
    global _DOCKER_IMAGE_AVAILABLE, _DOCKER_IMAGE_CHECKED_AT
    now = time.time()
    if (
        _DOCKER_IMAGE_AVAILABLE is not None
        and now - _DOCKER_IMAGE_CHECKED_AT < _DOCKER_CHECK_TTL_SECONDS
    ):
        return _DOCKER_IMAGE_AVAILABLE
    with _DOCKER_LOCK:
        now = time.time()
        if (
            _DOCKER_IMAGE_AVAILABLE is not None
            and now - _DOCKER_IMAGE_CHECKED_AT < _DOCKER_CHECK_TTL_SECONDS
        ):
            return _DOCKER_IMAGE_AVAILABLE
        try:
            probe = subprocess.run(
                ["docker", "image", "inspect", DOCKER_IMAGE],
                capture_output=True,
                text=True,
                timeout=10,
            )
            _DOCKER_IMAGE_AVAILABLE = probe.returncode == 0
        except (OSError, subprocess.SubprocessError):
            _DOCKER_IMAGE_AVAILABLE = False
        _DOCKER_IMAGE_CHECKED_AT = now
        return _DOCKER_IMAGE_AVAILABLE


def _execution_backend() -> str:
    """Resolve the configured sandbox, failing closed in production."""
    if SANDBOX_MODE == "disabled":
        return "disabled"
    if SANDBOX_MODE == "docker":
        return "docker"
    if SANDBOX_MODE == "process":
        return "process"
    # Development convenience: use Docker only when both the daemon and the
    # sandbox image are ready; otherwise use the process runner.
    if _docker_available() and _docker_image_available():
        return "docker"
    return "process"

app = FastAPI(title="VEMU AI&ML Isolated Code Execution Service", version="1.0.0")


class TestCasePayload(BaseModel):
    id: int
    input_data: str = ""
    expected_output: str = ""
    is_sample: bool = False
    marks: float = 2.0


class ExecutionRequest(BaseModel):
    language: str = Field(...)
    source_code: str = Field(..., min_length=1, max_length=65536)
    test_cases: list[TestCasePayload] = Field(..., max_length=100)
    time_limit_seconds: float = Field(default=2.0, ge=0.5, le=10.0)
    memory_limit_mb: int = Field(default=256, ge=64, le=512)
    partial_marking: bool = True


# ---------------------------------------------------------------------------
# Toolchain discovery
# ---------------------------------------------------------------------------
def _python_executable() -> Optional[str]:
    """Resolve a real Python interpreter for untrusted user code.

    Prefer the base interpreter: a venv ``python.exe`` can be a launcher that
    starts a second process, which conflicts with a strict single-process job
    limit on Windows. User submissions only need the standard library.
    """
    base = getattr(sys, "_base_executable", None)
    if base and Path(base).exists():
        return base
    if sys.executable and Path(sys.executable).exists():
        return sys.executable
    return shutil.which("python3") or shutil.which("python")


def _resolve_toolchain(language: str) -> tuple[Optional[str], str]:
    lang = language.lower()
    if lang == "c":
        gcc = shutil.which("gcc") or shutil.which("cc")
        if not gcc:
            return None, "GCC C compiler is not installed on the execution host."
        return gcc, ""
    if lang == "python":
        python = _python_executable()
        if not python:
            return None, "Python 3 runtime is not installed on the execution host."
        return python, ""
    if lang == "java":
        javac = shutil.which("javac")
        if not javac:
            return None, "Java JDK (javac) is not installed on the execution host."
        return javac, ""
    return None, f"Unsupported language: {language}"


def _sanitized_env(workdir: str) -> dict[str, str]:
    """Minimal environment that contains no application secrets."""
    env: dict[str, str] = {
        "HOME": workdir,
        "TMPDIR": workdir,
        "TEMP": workdir,
        "TMP": workdir,
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUTF8": "1",
    }
    # Compilers and runtimes need the host PATH. We deliberately do not pass
    # JWT secrets, database URLs, API keys, or other application variables.
    if os.environ.get("PATH"):
        env["PATH"] = os.environ["PATH"]
    if IS_WINDOWS:
        for key in ("SystemRoot", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "USERPROFILE"):
            if os.environ.get(key):
                env[key] = os.environ[key]
    return env


def _normalize_output(text: str) -> str:
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").split("\n")]
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# POSIX rlimit runner
# ---------------------------------------------------------------------------
def _posix_preexec(time_limit_sec: float, memory_limit_mb: int, is_java: bool):
    cpu_limit = max(1, int(time_limit_sec) + 1)
    mem_bytes = memory_limit_mb * 1024 * 1024

    def _set_limits() -> None:  # pragma: no cover - POSIX only
        os.setsid()
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_limit, cpu_limit))
        resource.setrlimit(resource.RLIMIT_FSIZE, (4 * 1024 * 1024, 4 * 1024 * 1024))
        if not is_java:
            try:
                resource.setrlimit(resource.RLIMIT_AS, (mem_bytes, mem_bytes))
            except (ValueError, OSError):
                pass
        # RLIMIT_NPROC counts every thread of the real UID on Linux, not just
        # processes. The JVM creates GC/JIT threads during startup, so a low
        # cap makes Java fail whenever the host user already has a few dozen
        # threads. The development process runner relies on the wall-clock
        # timeout and process-group kill for Java; the Docker sandbox enforces
        # a cgroup pids limit in production.
        if not is_java:
            try:
                resource.setrlimit(resource.RLIMIT_NPROC, (32, 32))
            except (ValueError, OSError):
                pass
        # Best effort: no new privileges on Linux.
        try:
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        except (ValueError, OSError):
            pass

    return _set_limits


# ---------------------------------------------------------------------------
# Windows Job Object helpers
# ---------------------------------------------------------------------------
def _windows_job_create(memory_limit_mb: int):
    """Create a Job Object with memory/process limits and kill-on-close.

    Returns (job_handle, ctypes_module) or (None, None) when unavailable.
    This is best-effort because a host process may already be inside a job
    that disallows breakaway/assignment.
    """
    if not IS_WINDOWS:
        return None, None
    try:  # pragma: no cover - Windows only
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_int64),
                ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class IO_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("ReadOperationCount", ctypes.c_uint64),
                ("WriteOperationCount", ctypes.c_uint64),
                ("OtherOperationCount", ctypes.c_uint64),
                ("ReadTransferCount", ctypes.c_uint64),
                ("WriteTransferCount", ctypes.c_uint64),
                ("OtherTransferCount", ctypes.c_uint64),
            ]

        class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
                ("IoInfo", IO_COUNTERS),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            return None, None

        JOB_OBJECT_LIMIT_PROCESS_MEMORY = 0x00000100
        JOB_OBJECT_LIMIT_ACTIVE_PROCESS = 0x00000008
        JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
        JOB_OBJECT_LIMIT_DIE_ON_UNHANDLED_EXCEPTION = 0x00000400
        JobObjectExtendedLimitInformation = 9

        info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        info.BasicLimitInformation.LimitFlags = (
            JOB_OBJECT_LIMIT_PROCESS_MEMORY
            | JOB_OBJECT_LIMIT_ACTIVE_PROCESS
            | JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            | JOB_OBJECT_LIMIT_DIE_ON_UNHANDLED_EXCEPTION
        )
        # Allow a tiny process tree (some runtimes use a helper process) while
        # still blocking fork/process bombs.
        info.BasicLimitInformation.ActiveProcessLimit = 4
        info.ProcessMemoryLimit = memory_limit_mb * 1024 * 1024
        info.JobMemoryLimit = (memory_limit_mb + 64) * 1024 * 1024

        ok = kernel32.SetInformationJobObject(
            job,
            JobObjectExtendedLimitInformation,
            ctypes.byref(info),
            ctypes.sizeof(info),
        )
        if not ok:
            kernel32.CloseHandle(job)
            return None, None
        return job, ctypes
    except Exception:
        return None, None


def _windows_job_assign(job, ctypes_mod, pid: int) -> bool:
    if not job or not ctypes_mod:
        return False
    try:  # pragma: no cover - Windows only
        kernel32 = ctypes_mod.WinDLL("kernel32", use_last_error=True)
        PROCESS_SET_QUOTA = 0x0100
        PROCESS_TERMINATE = 0x0001
        PROCESS_QUERY_INFORMATION = 0x0400
        handle = kernel32.OpenProcess(
            PROCESS_SET_QUOTA | PROCESS_TERMINATE | PROCESS_QUERY_INFORMATION,
            False,
            pid,
        )
        if not handle:
            return False
        try:
            return bool(kernel32.AssignProcessToJobObject(job, handle))
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        return False


def _windows_job_peak_memory_kb(job, ctypes_mod) -> int:
    if not job or not ctypes_mod:
        return 0
    try:  # pragma: no cover - Windows only
        class JOBOBJECT_BASIC_ACCOUNTING_INFORMATION(ctypes_mod.Structure):
            _fields_ = [
                ("TotalUserTime", ctypes_mod.c_int64),
                ("TotalKernelTime", ctypes_mod.c_int64),
                ("ThisPeriodTotalUserTime", ctypes_mod.c_int64),
                ("ThisPeriodTotalKernelTime", ctypes_mod.c_int64),
                ("TotalPageFaultCount", ctypes_mod.c_uint32),
                ("TotalProcesses", ctypes_mod.c_uint32),
                ("ActiveProcesses", ctypes_mod.c_uint32),
                ("TotalTerminatedProcesses", ctypes_mod.c_uint32),
            ]

        # Extended limit info exposes peak memory; query it.
        class _BASIC(ctypes_mod.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes_mod.c_int64),
                ("PerJobUserTimeLimit", ctypes_mod.c_int64),
                ("LimitFlags", ctypes_mod.c_uint32),
                ("MinimumWorkingSetSize", ctypes_mod.c_size_t),
                ("MaximumWorkingSetSize", ctypes_mod.c_size_t),
                ("ActiveProcessLimit", ctypes_mod.c_uint32),
                ("Affinity", ctypes_mod.c_size_t),
                ("PriorityClass", ctypes_mod.c_uint32),
                ("SchedulingClass", ctypes_mod.c_uint32),
            ]

        class _IO(ctypes_mod.Structure):
            _fields_ = [
                ("ReadOperationCount", ctypes_mod.c_uint64),
                ("WriteOperationCount", ctypes_mod.c_uint64),
                ("OtherOperationCount", ctypes_mod.c_uint64),
                ("ReadTransferCount", ctypes_mod.c_uint64),
                ("WriteTransferCount", ctypes_mod.c_uint64),
                ("OtherTransferCount", ctypes_mod.c_uint64),
            ]

        class _EXT(ctypes_mod.Structure):
            _fields_ = [
                ("BasicLimitInformation", _BASIC),
                ("IoInfo", _IO),
                ("ProcessMemoryLimit", ctypes_mod.c_size_t),
                ("JobMemoryLimit", ctypes_mod.c_size_t),
                ("PeakProcessMemoryUsed", ctypes_mod.c_size_t),
                ("PeakJobMemoryUsed", ctypes_mod.c_size_t),
            ]

        kernel32 = ctypes_mod.WinDLL("kernel32", use_last_error=True)
        ext = _EXT()
        JobObjectExtendedLimitInformation = 9
        ok = kernel32.QueryInformationJobObject(
            job,
            JobObjectExtendedLimitInformation,
            ctypes_mod.byref(ext),
            ctypes_mod.sizeof(ext),
            None,
        )
        if ok:
            return int(ext.PeakJobMemoryUsed // 1024)
    except Exception:
        return 0
    return 0


def _windows_job_close(job, ctypes_mod) -> None:
    if job and ctypes_mod:
        try:  # pragma: no cover - Windows only
            ctypes_mod.WinDLL("kernel32", use_last_error=True).CloseHandle(job)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Unified execution primitive
# ---------------------------------------------------------------------------
class _RunResult:
    __slots__ = ("returncode", "stdout", "stderr", "timed_out", "elapsed_ms", "memory_kb")

    def __init__(self) -> None:
        self.returncode: int = 0
        self.stdout: str = ""
        self.stderr: str = ""
        self.timed_out: bool = False
        self.elapsed_ms: float = 0.0
        self.memory_kb: int = 0


_MAX_OUTPUT_CHARS = 1_000_000


def _communicate_limited(
    proc: subprocess.Popen,
    input_text: str,
    timeout_s: float,
    kill,
) -> tuple[str, str, bool]:
    """Collect stdout/stderr with a hard cap and a wall-clock timeout.

    ``Popen.communicate`` buffers everything a submission prints. A student can
    print hundreds of megabytes before the time limit expires, so both streams
    are drained by capped reader threads and the process is killed on timeout.
    """
    sinks = {
        "stdout": {"parts": [], "total": 0, "truncated": False},
        "stderr": {"parts": [], "total": 0, "truncated": False},
    }

    def drain(stream, sink: dict) -> None:
        try:
            while True:
                chunk = stream.read(65536)
                if not chunk:
                    break
                remaining = _MAX_OUTPUT_CHARS - sink["total"]
                if remaining > 0:
                    sink["parts"].append(chunk[:remaining])
                if len(chunk) > remaining:
                    sink["truncated"] = True
                sink["total"] += len(chunk)
        except (OSError, ValueError):
            pass

    def feed() -> None:
        if proc.stdin is None:
            return
        try:
            proc.stdin.write(input_text)
            proc.stdin.close()
        except (BrokenPipeError, OSError, ValueError):
            pass

    readers = [
        threading.Thread(target=drain, args=(proc.stdout, sinks["stdout"]), daemon=True),
        threading.Thread(target=drain, args=(proc.stderr, sinks["stderr"]), daemon=True),
        threading.Thread(target=feed, daemon=True),
    ]
    for thread in readers:
        thread.start()

    timed_out = False
    try:
        proc.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            kill()
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass

    for thread in readers:
        thread.join(timeout=5)
    for stream in (proc.stdin, proc.stdout, proc.stderr):
        try:
            if stream:
                stream.close()
        except (OSError, ValueError):
            pass

    def text(sink: dict) -> str:
        value = "".join(sink["parts"])
        if sink["truncated"]:
            value += "\n[output truncated at 1,000,000 characters]"
        return value

    return text(sinks["stdout"]), text(sinks["stderr"]), timed_out


def _docker_user_args() -> list[str]:
    if IS_WINDOWS:  # pragma: no cover - Windows only
        return []
    uid, gid = os.getuid(), os.getgid()  # pragma: no cover - POSIX only
    if uid == 0:
        uid = gid = 65534  # nobody, for hosts that run the service as root
    return ["--user", f"{uid}:{gid}"]


def _docker_base_args(name: str, workdir: str, memory_limit_mb: int) -> list[str]:
    args = [
        "docker",
        "run",
        "--rm",
        "-i",
        "--name",
        name,
        "--network",
        "none",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--init",
        "--pids-limit",
        "64",
        f"--memory={max(64, memory_limit_mb)}m",
        f"--memory-swap={max(64, memory_limit_mb)}m",
        "--cpus=1",
        "--ulimit",
        "nofile=64:64",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=32m",
        "-v",
        f"{workdir}:/workspace",
        "-w",
        "/workspace",
        "-e",
        "HOME=/tmp",
        "-e",
        "TMPDIR=/tmp",
        "-e",
        "PYTHONDONTWRITEBYTECODE=1",
        "-e",
        "PYTHONIOENCODING=utf-8",
        "-e",
        "PYTHONUTF8=1",
        "-e",
        "LANG=C.UTF-8",
        "-e",
        "LC_ALL=C.UTF-8",
    ]
    args.extend(_docker_user_args())
    args.append(DOCKER_IMAGE)
    return args


def _run_docker(
    cmd: list[str],
    cwd: str,
    input_text: str,
    timeout_s: float,
    memory_limit_mb: int,
) -> _RunResult:
    """Run one command in a locked-down Docker container."""
    result = _RunResult()
    start = time.perf_counter()
    name = f"vemu-exec-{uuid.uuid4().hex[:16]}"

    # The container user must be able to read sources and write compiled output.
    # A root-run service maps the container to `nobody`, which needs a writable
    # directory; otherwise the same host UID owns the 0700 temp workspace.
    if not IS_WINDOWS:  # pragma: no cover - POSIX only
        try:
            os.chmod(cwd, 0o777 if os.getuid() == 0 else 0o700)
        except OSError:
            pass

    docker_cmd = _docker_base_args(name, cwd, memory_limit_mb) + cmd
    proc = subprocess.Popen(
        docker_cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    def kill() -> None:
        try:
            subprocess.run(
                ["docker", "kill", name],
                capture_output=True,
                timeout=10,
                text=True,
            )
        except (OSError, subprocess.SubprocessError):
            pass
        try:
            proc.kill()
        except OSError:
            pass

    try:
        stdout, stderr, timed_out = _communicate_limited(
            proc, input_text, timeout_s, kill
        )
        result.returncode = proc.returncode if proc.returncode is not None else -1
        result.stdout = stdout
        result.stderr = stderr
        result.timed_out = timed_out
    finally:
        # --rm normally removes the container; force removal also cleans up a
        # container left behind when the docker CLI itself was killed.
        try:
            subprocess.run(
                ["docker", "rm", "-f", name],
                capture_output=True,
                timeout=10,
                text=True,
            )
        except (OSError, subprocess.SubprocessError):
            pass

    result.elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
    return result


def _run_isolated(
    cmd: list[str],
    cwd: str,
    env: dict[str, str],
    input_text: str,
    timeout_s: float,
    memory_limit_mb: int,
    is_java: bool = False,
    backend: str = "process",
) -> _RunResult:
    if backend == "docker":
        return _run_docker(cmd, cwd, input_text, timeout_s, memory_limit_mb)

    result = _RunResult()
    start = time.perf_counter()

    if IS_WINDOWS:
        job, ctypes_mod = _windows_job_create(memory_limit_mb)
        CREATION_FLAGS = 0
        try:  # pragma: no cover - Windows only
            CREATE_NO_WINDOW = 0x08000000
            CREATE_SUSPENDED = 0x00000004
            CREATION_FLAGS = CREATE_NO_WINDOW | CREATE_SUSPENDED
        except Exception:
            CREATION_FLAGS = 0

        proc = subprocess.Popen(
            cmd,
            cwd=cwd,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=CREATION_FLAGS,
        )
        if job:
            _windows_job_assign(job, ctypes_mod, proc.pid)
            try:  # pragma: no cover - Windows only
                # Resume the suspended main thread (CREATE_SUSPENDED).
                ntdll = ctypes_mod.WinDLL("ntdll")
                PROCESS_ALL_ACCESS = 0x1F0FFF
                kernel32 = ctypes_mod.WinDLL("kernel32", use_last_error=True)
                handle = kernel32.OpenProcess(PROCESS_ALL_ACCESS, False, proc.pid)
                if handle:
                    try:
                        ntdll.NtResumeProcess(handle)
                    finally:
                        kernel32.CloseHandle(handle)
                else:
                    proc.kill()
            except Exception:
                pass

        def kill_windows() -> None:  # pragma: no cover - Windows only
            if job:
                try:
                    ctypes_mod.WinDLL("kernel32").TerminateJobObject(job, 1)
                except Exception:
                    pass
            try:
                proc.kill()
            except Exception:
                pass

        try:
            out, err, result.timed_out = _communicate_limited(
                proc, input_text, timeout_s, kill_windows
            )
            result.returncode = (
                -9 if result.timed_out else (proc.returncode if proc.returncode is not None else -1)
            )
            result.stdout = out
            result.stderr = err
        finally:
            result.memory_kb = _windows_job_peak_memory_kb(job, ctypes_mod)
            _windows_job_close(job, ctypes_mod)
    else:  # pragma: no cover - POSIX only
        proc = subprocess.Popen(
            cmd,
            cwd=cwd,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            preexec_fn=_posix_preexec(timeout_s, memory_limit_mb, is_java),
        )

        def kill_posix() -> None:  # pragma: no cover - POSIX only
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

        out, err, result.timed_out = _communicate_limited(
            proc, input_text, timeout_s, kill_posix
        )
        result.returncode = (
            -9 if result.timed_out else (proc.returncode if proc.returncode is not None else -1)
        )
        result.stdout = out
        result.stderr = err
        try:
            usage = resource.getrusage(resource.RUSAGE_CHILDREN)
            result.memory_kb = int(usage.ru_maxrss)
        except Exception:
            result.memory_kb = 0

    result.elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
    return result


def _compile(
    cmd: list[str],
    cwd: str,
    env: dict[str, str],
    timeout_s: float = 15.0,
    *,
    backend: str = "process",
) -> tuple[bool, str]:
    if backend == "docker":
        result = _run_docker(cmd, cwd, "", timeout_s, memory_limit_mb=512)
        if result.timed_out:
            return False, "Compilation exceeded the allowed time."
        return result.returncode == 0, (result.stderr or result.stdout or "")[:4000]
    try:
        proc = subprocess.run(
            cmd,
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
        )
        return proc.returncode == 0, (proc.stderr or proc.stdout or "")[:4000]
    except subprocess.TimeoutExpired:
        return False, "Compilation exceeded the allowed time."
    except Exception as exc:
        return False, f"Compilation failed: {exc}"


# ---------------------------------------------------------------------------
# Main evaluation entrypoint
# ---------------------------------------------------------------------------
def execute_submission_isolated(req: ExecutionRequest) -> dict[str, Any]:
    lang = req.language.lower()
    total_max_marks = sum(tc.marks for tc in req.test_cases)

    def _error(status: str, message: str) -> dict[str, Any]:
        return {
            "status": status,
            "passed_cases": 0,
            "total_cases": len(req.test_cases),
            "marks_obtained": 0.0,
            "max_marks": total_max_marks,
            "execution_time_ms": 0.0,
            "memory_kb": 0,
            "compiler_output": message,
            "test_results": [],
        }

    backend = _execution_backend()
    if backend == "disabled":
        return _error(
            "CODE_EXECUTION_DISABLED",
            "Code execution is disabled on this deployment.",
        )
    if backend == "docker" and not _docker_available():
        return _error(
            "INTERNAL_EVALUATION_ERROR",
            "The Docker sandbox is configured but the Docker daemon is unavailable.",
        )

    if backend == "docker":
        if lang not in {"c", "python", "java"}:
            return _error("INTERNAL_EVALUATION_ERROR", f"Unsupported language: {lang}")
        tool = {"c": "gcc", "python": "python3", "java": "javac"}[lang]
        missing_msg = ""
    else:
        tool, missing_msg = _resolve_toolchain(lang)

    if not tool:
        return _error("INTERNAL_EVALUATION_ERROR", missing_msg)

    exec_base = Path(
        os.getenv("EXECUTOR_WORK_DIR", str(Path(__file__).resolve().parent / ".exec_runs"))
    )
    exec_base.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="vemu_exec_", dir=str(exec_base)) as tmpdir:
        work = Path(tmpdir)
        env = _sanitized_env(tmpdir)
        run_cmd: list[str]
        compiler_output = ""

        # Step 1: write source and compile if needed. Commands use host paths
        # for the process runner and container paths for the Docker sandbox.
        if lang == "c":
            src = work / "main.c"
            src.write_text(req.source_code, encoding="utf-8")
            if backend == "docker":
                compile_cmd = [
                    "gcc", "-O2", "-std=c11", "main.c", "-o", "main_bin", "-lm"
                ]
                run_cmd = ["/workspace/main_bin"]
            else:
                exe = work / ("main_bin.exe" if IS_WINDOWS else "main_bin")
                compile_cmd = [
                    tool, "-O2", "-std=c11", str(src), "-o", str(exe), "-lm"
                ]
                run_cmd = [str(exe)]
            ok, compiler_output = _compile(
                compile_cmd, tmpdir, env, backend=backend
            )
            if not ok:
                return _error("COMPILATION_ERROR", compiler_output)
        elif lang == "python":
            src = work / "main.py"
            src.write_text(req.source_code, encoding="utf-8")
            if backend == "docker":
                compile_cmd = ["python3", "-m", "py_compile", "main.py"]
                run_cmd = ["python3", "-I", "main.py"]
            else:
                compile_cmd = [tool, "-m", "py_compile", str(src)]
                run_cmd = [tool, "-I", str(src)]
            ok, compiler_output = _compile(
                compile_cmd, tmpdir, env, 5.0, backend=backend
            )
            if not ok:
                return _error("COMPILATION_ERROR", compiler_output)
        else:  # java
            src = work / "Main.java"
            src.write_text(req.source_code, encoding="utf-8")
            if backend == "docker":
                compile_cmd = ["javac", "Main.java"]
                run_cmd = [
                    "java",
                    f"-Xmx{req.memory_limit_mb}m",
                    "-XX:ActiveProcessorCount=1",
                    "-XX:+UseSerialGC",
                    "-cp",
                    ".",
                    "Main",
                ]
            else:
                compile_cmd = [tool, str(src)]
                java_bin = shutil.which("java") or "java"
                run_cmd = [
                    java_bin,
                    f"-Xmx{req.memory_limit_mb}m",
                    "-XX:ActiveProcessorCount=1",
                    "-XX:+UseSerialGC",
                    "-cp",
                    tmpdir,
                    "Main",
                ]
            ok, compiler_output = _compile(
                compile_cmd, tmpdir, env, backend=backend
            )
            if not ok:
                return _error("COMPILATION_ERROR", compiler_output)

        # Step 2: run every test case in a fresh isolated process
        test_results: list[dict[str, Any]] = []
        passed_cases = 0
        marks_obtained = 0.0
        max_time_ms = 0.0
        peak_memory_kb = 0
        overall_status = "ACCEPTED"

        for tc in req.test_cases:
            run = _run_isolated(
                run_cmd,
                tmpdir,
                env,
                tc.input_data,
                req.time_limit_seconds,
                req.memory_limit_mb,
                is_java=(lang == "java"),
                backend=backend,
            )
            max_time_ms = max(max_time_ms, run.elapsed_ms)
            peak_memory_kb = max(peak_memory_kb, run.memory_kb)

            if run.timed_out:
                verdict = "TIME_LIMIT_EXCEEDED"
                if overall_status == "ACCEPTED":
                    overall_status = verdict
                test_results.append(
                    {
                        "test_case_id": tc.id,
                        "is_sample": tc.is_sample,
                        "status": verdict,
                        "passed": False,
                        "marks_awarded": 0.0,
                        "max_marks": tc.marks,
                        "execution_time_ms": run.elapsed_ms,
                        "actual_output": None,
                        "expected_output": tc.expected_output if tc.is_sample else None,
                        "error_output": f"Execution exceeded {req.time_limit_seconds}s time limit.",
                    }
                )
                continue

            if run.returncode != 0:
                stderr_low = (run.stderr or "").lower()
                if (
                    "memoryerror" in stderr_low
                    or "outofmemory" in stderr_low
                    or "cannot allocate memory" in stderr_low
                    or run.returncode in (-9, 137)
                ):
                    verdict = "MEMORY_LIMIT_EXCEEDED"
                elif "memory limit" in stderr_low:
                    verdict = "MEMORY_LIMIT_EXCEEDED"
                else:
                    verdict = "RUNTIME_ERROR"
                if overall_status == "ACCEPTED":
                    overall_status = verdict
                test_results.append(
                    {
                        "test_case_id": tc.id,
                        "is_sample": tc.is_sample,
                        "status": verdict,
                        "passed": False,
                        "marks_awarded": 0.0,
                        "max_marks": tc.marks,
                        "execution_time_ms": run.elapsed_ms,
                        "actual_output": (run.stdout or "")[:1000] if tc.is_sample else None,
                        "expected_output": tc.expected_output if tc.is_sample else None,
                        "error_output": (
                            (run.stderr or "")[:1000]
                            if tc.is_sample
                            else "Runtime error on hidden test case"
                        ),
                    }
                )
                continue

            actual_norm = _normalize_output(run.stdout or "")
            expected_norm = _normalize_output(tc.expected_output)
            if actual_norm == expected_norm:
                passed_cases += 1
                marks_obtained += tc.marks
                test_results.append(
                    {
                        "test_case_id": tc.id,
                        "is_sample": tc.is_sample,
                        "status": "ACCEPTED",
                        "passed": True,
                        "marks_awarded": tc.marks,
                        "max_marks": tc.marks,
                        "execution_time_ms": run.elapsed_ms,
                        "actual_output": actual_norm[:1000] if tc.is_sample else None,
                        "expected_output": expected_norm if tc.is_sample else None,
                        "error_output": "",
                    }
                )
            else:
                if overall_status == "ACCEPTED":
                    overall_status = "WRONG_ANSWER"
                test_results.append(
                    {
                        "test_case_id": tc.id,
                        "is_sample": tc.is_sample,
                        "status": "WRONG_ANSWER",
                        "passed": False,
                        "marks_awarded": 0.0,
                        "max_marks": tc.marks,
                        "execution_time_ms": run.elapsed_ms,
                        "actual_output": actual_norm[:1000] if tc.is_sample else None,
                        "expected_output": expected_norm if tc.is_sample else None,
                        "error_output": "",
                    }
                )

        if not req.partial_marking and passed_cases < len(req.test_cases):
            marks_obtained = 0.0

        return {
            "status": overall_status,
            "passed_cases": passed_cases,
            "total_cases": len(req.test_cases),
            "marks_obtained": round(marks_obtained, 2),
            "max_marks": round(total_max_marks, 2),
            "execution_time_ms": max_time_ms,
            "memory_kb": peak_memory_kb,
            "compiler_output": compiler_output,
            "test_results": test_results,
        }


@app.get("/health")
def health():
    backend = _execution_backend()
    docker_ok = _docker_available() if backend == "docker" else False
    ready = backend != "docker" or docker_ok
    payload = {
        "status": "ok" if ready else "degraded",
        "platform": "windows" if IS_WINDOWS else "posix",
        "sandbox": backend,
        "sandbox_ready": backend == "docker" and docker_ok,
        "docker_image": DOCKER_IMAGE if backend == "docker" else None,
        "isolation": (
            "docker (network none, read-only, cap-drop all)"
            if backend == "docker"
            else "windows-job-object (development fallback)"
            if IS_WINDOWS
            else "posix-rlimits (development fallback)"
        ),
        "compilers": {
            "c_gcc": backend == "docker" or shutil.which("gcc") is not None,
            "python": backend == "docker" or _python_executable() is not None,
            "java_javac": backend == "docker" or shutil.which("javac") is not None,
        },
    }
    if not ready:
        return JSONResponse(status_code=503, content=payload)
    return payload


@app.post("/execute")
def execute_endpoint(
    payload: ExecutionRequest,
    x_executor_secret: str = Header(default=""),
):
    if not hmac.compare_digest(
        x_executor_secret.encode("utf-8"),
        EXECUTOR_SHARED_SECRET.encode("utf-8"),
    ):
        raise HTTPException(status_code=403, detail="Unauthorized executor client.")
    backend = _execution_backend()
    if backend == "disabled":
        raise HTTPException(
            status_code=503, detail="Code execution is disabled on this deployment."
        )
    if backend == "docker" and not _docker_available():
        raise HTTPException(
            status_code=503,
            detail="The Docker execution sandbox is not available on this host.",
        )
    if not _EXECUTION_SLOTS.acquire(timeout=30):
        raise HTTPException(
            status_code=429,
            detail="The execution service is busy. Please try again shortly.",
        )
    try:
        return execute_submission_isolated(payload)
    finally:
        _EXECUTION_SLOTS.release()
