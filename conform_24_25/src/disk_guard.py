"""Interactive and headless disk-zone selection for conform_24_25."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

_REPARSE_POINT_ATTRIBUTE = 0x400
GIB = 1024**3
WORK_PCM_F32LE_RESERVED_BYTES = 7_200 * 48_000 * 6 * 4


class DiskGuardError(RuntimeError):
    """Raised when zones are unsafe or cannot be measured."""


@dataclass(frozen=True)
class ZoneFreeSpace:
    path: str
    free_bytes: int
    free_gib: float


@dataclass(frozen=True)
class DiskSelection:
    input: list[str]
    export: str
    work: str
    work_required_bytes: int
    work_required_gib: float
    zones: dict[str, ZoneFreeSpace]


def _absolute_path(value: str | Path, *, label: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise DiskGuardError(f"{label} must be an absolute path: {path}")
    if ".." in path.parts:
        raise DiskGuardError(f"{label} must not contain '..': {path}")
    try:
        normalized = Path(os.path.abspath(path))
    except OSError as exc:
        raise DiskGuardError(f"Cannot normalize {label} path {path}: {exc}") from exc
    return normalized


def _check_no_reparse_components(path: Path, *, label: str) -> None:
    current = Path(path.anchor)
    if not path.anchor:
        raise DiskGuardError(f"{label} has no filesystem root: {path}")

    for component in path.parts[1:]:
        current /= component
        try:
            info = current.lstat()
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise DiskGuardError(
                f"Cannot inspect {label} path component {current}: {exc}"
            ) from exc

        attributes = getattr(info, "st_file_attributes", 0)
        if stat.S_ISLNK(info.st_mode) or attributes & _REPARSE_POINT_ATTRIBUTE:
            raise DiskGuardError(
                f"Refusing {label} path through ReparsePoint/junction: {current}"
            )


def _require_directory(path: Path, *, label: str) -> None:
    _check_no_reparse_components(path, label=label)
    try:
        info = path.lstat()
    except OSError as exc:
        raise DiskGuardError(f"Cannot access {label} directory {path}: {exc}") from exc
    if not stat.S_ISDIR(info.st_mode):
        raise DiskGuardError(f"{label} is not a directory: {path}")


def _validate_input_path(path: Path) -> None:
    _check_no_reparse_components(path, label="input")
    try:
        info = path.lstat()
    except OSError as exc:
        raise DiskGuardError(f"Cannot access input path {path}: {exc}") from exc
    if stat.S_ISDIR(info.st_mode):
        return
    if stat.S_ISREG(info.st_mode):
        return
    raise DiskGuardError(f"Input must be a regular file or directory: {path}")


def _casefold_windows(path: Path) -> str:
    return str(path).replace("/", "\\").rstrip("\\").casefold()


def _paths_overlap(left: Path, right: Path) -> bool:
    left_text = _casefold_windows(left)
    right_text = _casefold_windows(right)
    if left_text == right_text:
        return True
    left_prefix = left_text + "\\"
    right_prefix = right_text + "\\"
    return left_text.startswith(right_prefix) or right_text.startswith(left_prefix)


def validate_export(export_path: str | Path, forbidden_paths: list[Path]) -> Path:
    export = _absolute_path(export_path, label="export")
    _check_no_reparse_components(export, label="export")
    _require_directory(export, label="export")

    for forbidden in forbidden_paths:
        forbidden = _absolute_path(forbidden, label="protected zone")
        _check_no_reparse_components(forbidden, label="protected zone")
        if _paths_overlap(export, forbidden):
            raise DiskGuardError(
                f"Export must not overlap protected zone {forbidden}: {export}"
            )
    return export


def measure_zone(path: str | Path, *, label: str) -> ZoneFreeSpace:
    zone = _absolute_path(path, label=label)
    _require_directory(zone, label=label)
    try:
        usage = shutil.disk_usage(zone)
    except OSError as exc:
        raise DiskGuardError(f"Cannot measure {label} zone {zone}: {exc}") from exc
    return ZoneFreeSpace(
        path=str(zone),
        free_bytes=int(usage.free),
        free_gib=usage.free / GIB,
    )


def select_zones(
    input_paths: list[str | Path],
    export_path: str | Path,
    *,
    workspace: str | Path,
) -> DiskSelection:
    workspace_path = _absolute_path(workspace, label="workspace")
    _check_no_reparse_components(workspace_path, label="workspace")
    work = _absolute_path(workspace_path / "work", label="work")
    build = _absolute_path(workspace_path / "build", label="build")
    conform_bin = _absolute_path(
        workspace_path / "conform_24_25" / "bin",
        label="conform bin",
    )
    downmix_bin = _absolute_path(
        workspace_path / "downmix_51_20" / "bin",
        label="downmix bin",
    )

    if not input_paths:
        raise DiskGuardError("At least one input file or folder is required")

    validated_inputs: list[Path] = []
    for value in input_paths:
        input_path = _absolute_path(value, label="input")
        _validate_input_path(input_path)
        validated_inputs.append(input_path)

    export = validate_export(
        export_path,
        [work, build, conform_bin, downmix_bin],
    )

    all_directories = all(path.is_dir() for path in validated_inputs)
    all_files = all(path.is_file() for path in validated_inputs)
    if all_directories:
        input_measure = validated_inputs[0]
    elif all_files:
        input_measure = validated_inputs[0].parent
        anchors = {path.anchor for path in validated_inputs}
        if len(anchors) != 1:
            raise DiskGuardError(
                "Input files must be on one filesystem/drive for zone measurement"
            )
    else:
        raise DiskGuardError(
            "Mixing input folders and files is ambiguous; use folders or files only"
        )

    zones = {
        "input": measure_zone(input_measure, label="input"),
        "work": measure_zone(work, label="work"),
        "export": measure_zone(export, label="export"),
    }

    return DiskSelection(
        input=[str(path) for path in validated_inputs],
        export=str(export),
        work=str(work),
        work_required_bytes=WORK_PCM_F32LE_RESERVED_BYTES,
        work_required_gib=WORK_PCM_F32LE_RESERVED_BYTES / GIB,
        zones=zones,
    )


def choose_dialogs() -> tuple[list[Path], Path]:
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox
    except ImportError as exc:
        raise DiskGuardError(
            "Tk dialog mode is unavailable; use --headless with --input and --export"
        ) from exc

    root = tk.Tk()
    root.withdraw()
    root.update()
    try:
        mode = messagebox.askyesno(
            title="Input source",
            message="Choose input source type.",
            detail="Yes = select one or more files; No = select a folder.",
        )
        if mode == "yes":
            names = filedialog.askopenfilenames(title="Select input audio/video files")
            inputs = [Path(name) for name in names if name]
        else:
            name = filedialog.askdirectory(title="Select input folder")
            inputs = [Path(name)] if name else []
        export_name = filedialog.askdirectory(title="Select export folder")
    finally:
        root.destroy()

    if not inputs:
        raise DiskGuardError("No input source selected")
    if not export_name:
        raise DiskGuardError("No export folder selected")
    return inputs, Path(export_name)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        nargs="+",
        type=Path,
        help="absolute input file(s) or one absolute input folder",
    )
    parser.add_argument(
        "--export",
        type=Path,
        help="absolute existing export folder",
    )
    parser.add_argument(
        "--workspace",
        type=Path,
        default=Path(__file__).resolve().parent.parent.parent,
        help="workspace root (default: repository root)",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="do not open dialogs; require --input and --export",
    )
    args = parser.parse_args(argv)

    try:
        if args.headless:
            if args.input is None or args.export is None:
                raise DiskGuardError("Headless mode requires --input and --export")
            inputs = args.input
            export = args.export
        else:
            if args.input is not None or args.export is not None:
                if args.input is None or args.export is None:
                    raise DiskGuardError("CLI mode requires both --input and --export")
                inputs = args.input
                export = args.export
            else:
                inputs, export = choose_dialogs()

        result = select_zones(
            inputs,
            export,
            workspace=args.workspace,
        )
    except DiskGuardError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    print(json.dumps(asdict(result), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
