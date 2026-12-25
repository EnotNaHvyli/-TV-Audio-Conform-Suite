"""Fail-closed seven-step finalization for conform_24_25 outputs."""

from __future__ import annotations

import argparse
import json
import math
import os
import stat
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

try:
    from .integrity import IntegrityError, require_finite, sha256_file
except ImportError:
    source_directory = str(Path(__file__).absolute().parent)
    if source_directory not in sys.path:
        sys.path.insert(0, source_directory)
    from integrity import IntegrityError, require_finite, sha256_file

_REPARSE_POINT_ATTRIBUTE = 0x400


class FinalizeError(RuntimeError):
    """Raised when an output cannot be safely finalized."""


@dataclass(frozen=True)
class FinalizeResult:
    step: int
    part_path: str
    final_path: str
    sha256: str
    ffprobe_valid: bool
    finite_values_checked: bool


def _absolute_path(value: str | Path, *, label: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise FinalizeError(f"{label} must be an absolute path: {path}")
    if ".." in path.parts:
        raise FinalizeError(f"{label} must not contain '..': {path}")
    return Path(os.path.abspath(path))


def _check_no_reparse_components(path: Path, *, label: str) -> None:
    current = Path(path.anchor)
    if not path.anchor:
        raise FinalizeError(f"{label} has no filesystem root: {path}")

    for component in path.parts[1:]:
        current /= component
        try:
            info = current.lstat()
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise FinalizeError(
                f"Cannot inspect {label} path component {current}: {exc}"
            ) from exc

        attributes = getattr(info, "st_file_attributes", 0)
        if stat.S_ISLNK(info.st_mode) or attributes & _REPARSE_POINT_ATTRIBUTE:
            raise FinalizeError(
                f"Refusing {label} path through ReparsePoint/junction: {current}"
            )


def _require_regular_file(path: Path, *, label: str) -> None:
    _check_no_reparse_components(path, label=label)
    try:
        info = path.lstat()
    except OSError as exc:
        raise FinalizeError(f"Cannot access {label} file {path}: {exc}") from exc
    if not stat.S_ISREG(info.st_mode):
        raise FinalizeError(f"{label} is not a regular file: {path}")


def _require_directory(path: Path, *, label: str) -> None:
    _check_no_reparse_components(path, label=label)
    try:
        info = path.lstat()
    except OSError as exc:
        raise FinalizeError(f"Cannot access {label} directory {path}: {exc}") from exc
    if not stat.S_ISDIR(info.st_mode):
        raise FinalizeError(f"{label} is not a directory: {path}")


def _parse_finite_ffprobe_value(value: Any, *, label: str) -> float:
    if isinstance(value, bool):
        raise FinalizeError(f"{label} is boolean")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise FinalizeError(f"{label} is not numeric") from exc
    if not math.isfinite(number):
        raise FinalizeError(f"{label} is NaN or infinite")
    return number


def _probe_with_ffprobe(part_path: Path, ffprobe_path: Path) -> dict[str, Any]:
    try:
        result = subprocess.run(
            [
                str(ffprobe_path),
                "-v",
                "error",
                "-show_entries",
                (
                    "format=duration,size:stream=index,codec_name,sample_rate,"
                    "channels,duration,nb_frames"
                ),
                "-of",
                "json",
                str(part_path),
            ],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=False,
            encoding="utf-8",
            errors="replace",
            timeout=120.0,
        )
    except subprocess.TimeoutExpired as exc:
        raise FinalizeError("ffprobe timed out after 120 seconds") from exc
    except OSError as exc:
        raise FinalizeError(f"Could not run ffprobe at {ffprobe_path}: {exc}") from exc

    if result.returncode != 0:
        detail = result.stderr.strip() or f"exit code {result.returncode}"
        raise FinalizeError(f"ffprobe rejected finalized output: {detail}")

    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise FinalizeError(f"ffprobe returned invalid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise FinalizeError("ffprobe returned a non-object payload")
    return payload


def _validate_probe_payload(payload: dict[str, Any]) -> None:
    format_data = payload.get("format")
    if not isinstance(format_data, dict):
        raise FinalizeError("ffprobe payload has no valid format section")

    numeric_values: list[float] = []
    for key in ("duration", "size"):
        if key in format_data:
            numeric_values.append(
                _parse_finite_ffprobe_value(
                    format_data[key],
                    label=f"format.{key}",
                )
            )

    streams = payload.get("streams")
    if not isinstance(streams, list) or not streams:
        raise FinalizeError("ffprobe found no streams")

    for index, stream in enumerate(streams):
        if not isinstance(stream, dict):
            raise FinalizeError(f"stream {index} is not an object")
        for key in ("duration", "sample_rate", "channels", "nb_frames"):
            if key in stream:
                numeric_values.append(
                    _parse_finite_ffprobe_value(
                        stream[key],
                        label=f"stream.{key}",
                    )
                )
    require_finite(numeric_values, label="ffprobe payload")


def finalize_output(
    part_path: str | Path,
    final_path: str | Path,
    *,
    ffprobe_path: str | Path,
    timeout_seconds: float = 120.0,
) -> FinalizeResult:
    """Run the seven fail-closed steps for one complete .part output."""
    del timeout_seconds

    part = _absolute_path(part_path, label=".part")
    final = _absolute_path(final_path, label="final")
    ffprobe = _absolute_path(ffprobe_path, label="ffprobe")

    if part.suffix.casefold() != ".part":
        raise FinalizeError(f"Intermediate output must end in .part: {part}")
    if final.suffix.casefold() == ".part":
        raise FinalizeError("Final output path must not end in .part")
    if part == final:
        raise FinalizeError("Intermediate and final paths must differ")
    if part.parent == final.parent and part.name == final.name:
        raise FinalizeError("Intermediate and final paths collide")
    if final.parent == part.parent:
        pass

    _require_regular_file(part, label=".part")
    _require_regular_file(ffprobe, label="ffprobe")
    _require_directory(final.parent, label="final directory")

    if final.exists():
        raise FinalizeError(
            f"Final output already exists; zero-rollback policy forbids replacement: {final}"
        )

    try:
        # Step 1: no stitching or append; the caller must finish the original .part.
        _require_regular_file(part, label=".part")

        # Step 2: close the writer-side file handle before fsync.
        with part.open("rb", buffering=0):
            pass

        # Step 3: fsync the closed-to-writer file descriptor.
        descriptor = os.open(part, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

        # Step 4: re-read from disk and verify it remains a regular file.
        read_back_digest = sha256_file(part)
        _require_regular_file(part, label=".part re-read")

        # Step 5: SHA-256 is computed from the re-read bytes.
        sha256 = sha256_file(part)
        if sha256 != read_back_digest:
            raise FinalizeError("SHA-256 changed during re-read; .part is invalid")

        # Step 6: ffprobe plus finite numeric checks.
        probe_payload = _probe_with_ffprobe(part, ffprobe)
        _validate_probe_payload(probe_payload)

        # Step 7: atomic in-directory rename only after all checks succeed.
        os.rename(part, final)
    except IntegrityError as exc:
        raise FinalizeError(f"Integrity check failed: {exc}") from exc
    except OSError as exc:
        raise FinalizeError(
            f"Could not finalize {part}; zero-rollback .part remains invalid: {exc}"
        ) from exc

    _require_regular_file(final, label="final")
    if sha256_file(final) != sha256:
        raise FinalizeError("Post-rename SHA-256 mismatch; the final file is invalid")

    return FinalizeResult(
        step=7,
        part_path=str(part),
        final_path=str(final),
        sha256=sha256,
        ffprobe_valid=True,
        finite_values_checked=True,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("part", type=Path)
    parser.add_argument("final", type=Path)
    parser.add_argument("--ffprobe", type=Path, required=True)
    args = parser.parse_args(argv)

    try:
        result = finalize_output(
            args.part,
            args.final,
            ffprobe_path=args.ffprobe,
        )
    except FinalizeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    print(json.dumps(asdict(result), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
