"""Controlled Windows process execution for conform_24_25."""

from __future__ import annotations

import argparse
import ctypes
import json
import math
import os
import stat
import subprocess
import sys
import threading
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path

_REPARSE_POINT_ATTRIBUTE = 0x400
_JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
_CREATE_NO_WINDOW = 0x08000000


class JobRunnerError(RuntimeError):
    """Raised when a job cannot be started or its process tree cannot close safely."""


class JobFailed(JobRunnerError):
    """Raised when a controlled process exits with a non-zero status."""

    def __init__(self, result: JobResult) -> None:
        self.result = result
        super().__init__(
            f"Process failed with exit code {result.exit_code}: "
            f"{' '.join(result.command)}"
        )


@dataclass(frozen=True)
class JobResult:
    command: list[str]
    exit_code: int
    timed_out: bool
    stdout: str
    stderr: str


class _JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", ctypes.c_uint32),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", ctypes.c_uint32),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", ctypes.c_uint32),
        ("SchedulingClass", ctypes.c_uint32),
    ]


class _JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _JOBOBJECT_BASIC_LIMIT_INFORMATION),
        ("IoInfo", ctypes.c_uint64 * 6),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


def _absolute_path(value: str | Path, *, label: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise JobRunnerError(f"{label} must be an absolute path: {path}")
    if ".." in path.parts:
        raise JobRunnerError(f"{label} must not contain '..': {path}")
    return Path(os.path.abspath(path))


def _check_no_reparse_components(path: Path, *, label: str) -> None:
    current = Path(path.anchor)
    if not path.anchor:
        raise JobRunnerError(f"{label} has no filesystem root: {path}")

    for component in path.parts[1:]:
        current /= component
        try:
            info = current.lstat()
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise JobRunnerError(
                f"Cannot inspect {label} path component {current}: {exc}"
            ) from exc

        attributes = getattr(info, "st_file_attributes", 0)
        if stat.S_ISLNK(info.st_mode) or attributes & _REPARSE_POINT_ATTRIBUTE:
            raise JobRunnerError(
                f"Refusing {label} path through ReparsePoint/junction: {current}"
            )


def _require_absolute_regular_file(path: str | Path, *, label: str) -> Path:
    executable = _absolute_path(path, label=label)
    _check_no_reparse_components(executable, label=label)
    try:
        info = executable.lstat()
    except OSError as exc:
        raise JobRunnerError(f"Cannot access {label} {executable}: {exc}") from exc
    if not stat.S_ISREG(info.st_mode):
        raise JobRunnerError(f"{label} is not a regular file: {executable}")
    return executable


def _require_absolute_directory(path: str | Path, *, label: str) -> Path:
    directory = _absolute_path(path, label=label)
    _check_no_reparse_components(directory, label=label)
    try:
        info = directory.lstat()
    except OSError as exc:
        raise JobRunnerError(f"Cannot access {label} {directory}: {exc}") from exc
    if not stat.S_ISDIR(info.st_mode):
        raise JobRunnerError(f"{label} is not a directory: {directory}")
    return directory


def build_clean_environment(
    extra_environment: Mapping[str, str] | None = None,
) -> dict[str, str]:
    allowed = (
        "SYSTEMROOT",
        "SYSTEMDRIVE",
        "WINDIR",
        "COMSPEC",
        "TEMP",
        "TMP",
        "PATHEXT",
        "PROCESSOR_ARCHITECTURE",
        "NUMBER_OF_PROCESSORS",
        "USERPROFILE",
        "LOCALAPPDATA",
        "APPDATA",
    )
    result = {
        key.upper(): value
        for key, value in os.environ.items()
        if key.upper() in allowed
    }

    if extra_environment:
        for key, value in extra_environment.items():
            if not key or "\x00" in key or "=" in key:
                raise JobRunnerError("Invalid environment variable name")
            if "\x00" in value:
                raise JobRunnerError(f"Invalid NUL in environment variable {key}")
            result[key.upper()] = value
    return result


def _create_kill_on_close_job() -> int:
    if sys.platform != "win32":
        raise JobRunnerError("Windows Job Object execution is required")

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.argtypes = [
        ctypes.c_void_p,
        ctypes.c_wchar_p,
    ]
    kernel32.CreateJobObjectW.restype = ctypes.c_void_p
    job = kernel32.CreateJobObjectW(None, None)
    if not job:
        error = ctypes.get_last_error()
        raise JobRunnerError(f"CreateJobObjectW failed (Win32 error {error})")

    limit = _JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
    limit.BasicLimitInformation.LimitFlags = _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE

    kernel32.SetInformationJobObject.argtypes = [
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.c_uint32,
    ]
    kernel32.SetInformationJobObject.restype = ctypes.c_int
    if not kernel32.SetInformationJobObject(
        job,
        _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
        ctypes.byref(limit),
        ctypes.sizeof(limit),
    ):
        error = ctypes.get_last_error()
        kernel32.CloseHandle(job)
        raise JobRunnerError(f"SetInformationJobObject failed (Win32 error {error})")
    return job


def _assign_process_to_job(job: int, process_handle: int) -> None:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.AssignProcessToJobObject.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
    ]
    kernel32.AssignProcessToJobObject.restype = ctypes.c_int
    if not kernel32.AssignProcessToJobObject(job, process_handle):
        error = ctypes.get_last_error()
        raise JobRunnerError(f"AssignProcessToJobObject failed (Win32 error {error})")


def _terminate_job(job: int) -> None:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.TerminateJobObject.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint,
    ]
    kernel32.TerminateJobObject.restype = ctypes.c_int
    kernel32.TerminateJobObject(job, 1)


def _close_handle(handle: int) -> None:
    ctypes.WinDLL("kernel32", use_last_error=True).CloseHandle(handle)


def _read_pipe(pipe: object, chunks: list[str]) -> None:
    while True:
        try:
            chunk = pipe.read(65536)  # type: ignore[attr-defined]
        except (OSError, ValueError):
            break
        if not chunk:
            break
        chunks.append(chunk)


def _write_state(state_path: str | Path, result: JobResult) -> None:
    state = _absolute_path(state_path, label="job_state")
    _check_no_reparse_components(state, label="job_state")
    parent = state.parent
    _require_absolute_directory(parent, label="job_state directory")

    temporary = parent / f".{state.name}.tmp-{os.getpid()}-{threading.get_ident()}"
    try:
        with temporary.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(asdict(result), stream, indent=2, ensure_ascii=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, state)
    except OSError as exc:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
        raise JobRunnerError(
            f"Could not write diagnostic state {state}: {exc}"
        ) from exc


def run_job(
    command: Iterable[str | os.PathLike[str]],
    *,
    cwd: str | Path,
    timeout_seconds: float = 3600.0,
    extra_environment: Mapping[str, str] | None = None,
    state_path: str | Path | None = None,
) -> JobResult:
    if not isinstance(timeout_seconds, (int, float)):
        raise TypeError("timeout_seconds must be numeric")
    if timeout_seconds <= 0 or not math.isfinite(timeout_seconds):
        raise ValueError("timeout_seconds must be positive and finite")

    raw_command = [os.fspath(part) for part in command]
    if not raw_command:
        raise JobRunnerError("Command is empty")

    executable = _require_absolute_regular_file(
        raw_command[0],
        label="executable",
    )
    workdir = _require_absolute_directory(cwd, label="working directory")

    normalized_command = [str(executable), *raw_command[1:]]
    environment = build_clean_environment(extra_environment)
    job = _create_kill_on_close_job()
    timed_out = False

    stdout_chunks: list[str] = []
    stderr_chunks: list[str] = []
    process: subprocess.Popen[str] | None = None

    try:
        process = subprocess.Popen(
            normalized_command,
            cwd=workdir,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0,
            text=True,
            encoding="utf-8",
            errors="replace",
            shell=False,
            creationflags=_CREATE_NO_WINDOW,
        )

        try:
            process_handle = int(process._handle)  # type: ignore[attr-defined]
        except (AttributeError, TypeError) as exc:
            raise JobRunnerError("Cannot access Windows process handle") from exc
        _assign_process_to_job(job, process_handle)

        stdout_thread = threading.Thread(
            target=_read_pipe,
            args=(process.stdout, stdout_chunks),
            name="job-stdout-reader",
            daemon=True,
        )
        stderr_thread = threading.Thread(
            target=_read_pipe,
            args=(process.stderr, stderr_chunks),
            name="job-stderr-reader",
            daemon=True,
        )
        stdout_thread.start()
        stderr_thread.start()

        try:
            exit_code = process.wait(timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            timed_out = True
            _terminate_job(job)
            process.wait(timeout=10)
            exit_code = process.returncode if process.returncode is not None else 1

        stdout_thread.join(timeout=10)
        stderr_thread.join(timeout=10)
    except OSError as exc:
        raise JobRunnerError(
            f"Could not start process {normalized_command[0]}: {exc}"
        ) from exc
    except (subprocess.SubprocessError, TimeoutError) as exc:
        raise JobRunnerError(f"Process execution failed: {exc}") from exc
    finally:
        if process is not None and process.poll() is None:
            _terminate_job(job)
            process.wait(timeout=10)
        _close_handle(job)

    result = JobResult(
        command=normalized_command,
        exit_code=int(exit_code),
        timed_out=timed_out,
        stdout="".join(stdout_chunks),
        stderr="".join(stderr_chunks),
    )
    if state_path is not None:
        _write_state(state_path, result)
    if timed_out:
        raise JobFailed(result)
    if exit_code != 0:
        raise JobFailed(result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cwd", type=Path, required=True)
    parser.add_argument("--timeout", type=float, default=3600.0)
    parser.add_argument("--state", type=Path)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)

    try:
        result = run_job(
            args.command,
            cwd=args.cwd,
            timeout_seconds=args.timeout,
            state_path=args.state,
        )
    except (JobRunnerError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    print(
        json.dumps(asdict(result), indent=2, ensure_ascii=False),
        end="",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
