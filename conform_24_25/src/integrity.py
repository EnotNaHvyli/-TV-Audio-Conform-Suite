"""Fail-closed SHA-256 and finite-value integrity helpers."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import stat
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

_REPARSE_POINT_ATTRIBUTE = 0x400
DEFAULT_CHUNK_SIZE = 1024 * 1024


class IntegrityError(RuntimeError):
    """Raised when a file or numeric integrity check fails closed."""


def _absolute_path(value: str | Path, *, label: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise IntegrityError(f"{label} must be an absolute path: {path}")
    if ".." in path.parts:
        raise IntegrityError(f"{label} must not contain '..': {path}")
    return Path(os.path.abspath(path))


def _check_no_reparse_components(path: Path, *, label: str) -> None:
    current = Path(path.anchor)
    if not path.anchor:
        raise IntegrityError(f"{label} has no filesystem root: {path}")

    for component in path.parts[1:]:
        current /= component
        try:
            info = current.lstat()
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise IntegrityError(
                f"Cannot inspect {label} path component {current}: {exc}"
            ) from exc

        attributes = getattr(info, "st_file_attributes", 0)
        if stat.S_ISLNK(info.st_mode) or attributes & _REPARSE_POINT_ATTRIBUTE:
            raise IntegrityError(
                f"Refusing {label} path through ReparsePoint/junction: {current}"
            )


def sha256_file(
    file_path: str | Path,
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
) -> str:
    """Compute SHA-256 by streaming a regular file in bounded chunks."""
    if not isinstance(chunk_size, int) or isinstance(chunk_size, bool):
        raise TypeError("chunk_size must be an integer")
    if chunk_size <= 0:
        raise IntegrityError("chunk_size must be positive")

    path = _absolute_path(file_path, label="file")
    _check_no_reparse_components(path, label="file")
    try:
        info = path.lstat()
    except OSError as exc:
        raise IntegrityError(f"Cannot access file {path}: {exc}") from exc
    if not stat.S_ISREG(info.st_mode):
        raise IntegrityError(f"Expected a regular file: {path}")

    digest = hashlib.sha256()
    try:
        with path.open("rb", buffering=0) as stream:
            while True:
                chunk = stream.read(chunk_size)
                if not chunk:
                    break
                digest.update(chunk)
    except (OSError, ValueError) as exc:
        raise IntegrityError(f"Could not read file {path}: {exc}") from exc
    return digest.hexdigest()


def verify_sha256(
    file_path: str | Path,
    expected_sha256: str,
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
) -> str:
    """Return SHA-256 only if it matches an exact lowercase/uppercase hex value."""
    if not isinstance(expected_sha256, str):
        raise TypeError("expected_sha256 must be a string")
    normalized = expected_sha256.strip()
    if len(normalized) != 64:
        raise IntegrityError("expected SHA-256 must contain exactly 64 hex characters")
    try:
        int(normalized, 16)
    except ValueError as exc:
        raise IntegrityError("expected SHA-256 contains non-hex characters") from exc

    actual = sha256_file(file_path, chunk_size=chunk_size)
    if actual.casefold() != normalized.casefold():
        raise IntegrityError(
            f"SHA-256 mismatch for {file_path}: "
            f"expected {normalized.casefold()}, got {actual}"
        )
    return actual


def _reject_json_constant(token: str) -> None:
    raise IntegrityError(f"Non-finite JSON token: {token}")


def require_finite(value: Any, *, label: str = "value") -> Any:
    """Fail closed unless a scalar or nested iterable has only finite values."""
    if isinstance(value, (str, bytes, bytearray)):
        raise IntegrityError(f"{label} must contain numeric values")

    if isinstance(value, dict):
        for key, item in value.items():
            require_finite(item, label=f"{label}.{key}")
        return value

    numpy_module = sys.modules.get("numpy")
    if numpy_module is not None:
        try:
            array = numpy_module.asarray(value)
        except (TypeError, ValueError) as exc:
            raise IntegrityError(
                f"{label} cannot be interpreted as numeric data"
            ) from exc
        if array.dtype.kind not in "biufc":
            raise IntegrityError(f"{label} contains non-numeric values")
        try:
            finite = numpy_module.isfinite(array)
        except (TypeError, ValueError) as exc:
            raise IntegrityError(
                f"{label} could not be checked for finiteness"
            ) from exc
        if not bool(numpy_module.all(finite)):
            raise IntegrityError(f"{label} contains NaN or infinite values")
        return value

    if isinstance(value, (float, int)):
        if isinstance(value, bool):
            raise IntegrityError(f"{label} is boolean, not a finite numeric value")
        if not math.isfinite(value):
            raise IntegrityError(f"{label} contains NaN or infinite values")
        return value

    if isinstance(value, Iterable):
        for index, item in enumerate(value):
            require_finite(item, label=f"{label}[{index}]")
        return value

    raise IntegrityError(f"{label} is not a supported numeric value")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--sha256", dest="expected_sha256")
    parser.add_argument("--chunk-size", type=int, default=DEFAULT_CHUNK_SIZE)
    parser.add_argument(
        "--json-finite",
        action="store_true",
        help="read a JSON file and reject NaN or infinite numeric values",
    )
    args = parser.parse_args(argv)

    try:
        actual = sha256_file(args.file, chunk_size=args.chunk_size)
        if args.expected_sha256:
            actual = verify_sha256(
                args.file,
                args.expected_sha256,
                chunk_size=args.chunk_size,
            )

        if args.json_finite:
            path = _absolute_path(args.file, label="JSON file")
            _check_no_reparse_components(path, label="JSON file")
            with path.open("r", encoding="utf-8") as stream:
                payload = json.load(
                    stream,
                    parse_constant=_reject_json_constant,
                )
            require_finite(payload, label="JSON payload")

    except (IntegrityError, OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    print(
        json.dumps(
            {"path": str(_absolute_path(args.file, label="file")), "sha256": actual},
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
