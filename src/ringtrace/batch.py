"""Join a PICoupon device manifest to per-device transmission scans."""

import csv
import re
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from statistics import median

from .core import _validate_min_depth, analyze
from .io import read_scan


@dataclass(frozen=True)
class Device:
    device_id: str
    kind: str
    radius_nm: int | None
    gap_nm: int | None


@dataclass(frozen=True)
class Summary:
    state: str
    fitted: int = 0
    clean: int = 0
    rejected: int = 0
    valid_pairs: int = 0
    median_loaded_q: float | None = None
    median_spacing_ghz: float | None = None
    median_group_index: float | None = None
    notes: str = ""


def read_manifest(path: str | Path) -> list[Device]:
    """Validate PICoupon identifiers before using them as file stems."""
    devices = []
    seen = set()
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        header = reader.fieldnames or []
        required = {"device_id", "kind", "radius_nm"}
        if not required.issubset(header) or len(set(header)) != len(header):
            raise ValueError("expected unique CSV headers including device_id, kind, radius_nm")
        for record in reader:
            name = record["device_id"] or ""
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", name) or re.fullmatch(
                r"CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9]", name.upper()
            ):
                raise ValueError(f"unsafe device_id on manifest line {reader.line_num}")
            if name.casefold() in seen:
                raise ValueError(f"duplicate device_id on manifest line {reader.line_num}")
            seen.add(name.casefold())
            kind = record["kind"]
            encoded = re.fullmatch(r"R([0-9]+)G([0-9]+)", name.upper())
            if kind == "reference":
                if encoded:
                    raise ValueError(f"ring ID {name} cannot be a reference")
                devices.append(Device(name, kind, None, None))
                continue
            if kind != "ring":
                raise ValueError(f"unknown device kind on manifest line {reader.line_num}")
            if name.upper() in {"REF_LO", "REF_HI"}:
                raise ValueError(f"reference ID {name} cannot be a ring")
            radius, gap = record["radius_nm"] or "", record.get("gap_nm") or ""
            if not re.fullmatch(r"[1-9][0-9]{0,9}", radius):
                raise ValueError(f"expected a positive integer radius_nm for {name}")
            if gap and not re.fullmatch(r"[1-9][0-9]{0,9}", gap):
                raise ValueError(f"expected a positive integer gap_nm for {name}")
            if encoded:
                if encoded[1] != radius:
                    raise ValueError(f"radius_nm conflicts with device_id {name}")
                if encoded[2].startswith("0") or (gap and encoded[2] != gap):
                    raise ValueError(f"gap_nm conflicts with device_id {name}")
            devices.append(Device(name, kind, int(radius), int(gap) if gap else None))
    if not devices:
        raise ValueError("device manifest is empty")
    return devices


def _summarize(device, root, min_depth_db, wavelength_column, power_column):
    if device.kind == "reference":
        return Summary("reference")
    path = root / f"{device.device_id}.csv"
    try:
        if path.is_symlink() or path.resolve().parent != root:
            return Summary("error", notes="unsafe_scan_path")
        if not path.exists():
            return Summary("missing")
        if not path.is_file():
            return Summary("error", notes="not_a_file")
        x, y = read_scan(path, wavelength_column, power_column)
        result = analyze(x, y, radius_um=device.radius_nm / 1000, min_depth_db=min_depth_db)
    except (OSError, ValueError, csv.Error):
        return Summary("error", notes="invalid_or_unreadable_scan")
    clean = [r.loaded_q for r in result.resonances if not r.flags]
    pairs = [s for s in result.spacings if not s.flags]
    flags = {f for line in result.resonances for f in line.flags}
    flags.update(f for gap in result.spacings for f in gap.flags)
    if result.rejected:
        flags.add("rejected_candidate")
    state = "flagged" if flags else "ok"
    if not result.resonances:
        state = "no_fit"
    return Summary(
        state=state,
        fitted=len(result.resonances),
        clean=len(clean),
        rejected=len(result.rejected),
        valid_pairs=len(pairs),
        median_loaded_q=median(clean) if clean else None,
        median_spacing_ghz=median(s.spacing_ghz for s in pairs) if pairs else None,
        median_group_index=median(s.group_index for s in pairs) if pairs else None,
        notes="|".join(sorted(flags)),
    )


def analyze_batch(
    manifest: str | Path,
    scans: str | Path,
    output: str | Path,
    *,
    min_depth_db: float = 0.8,
    wavelength_column: str = "wavelength_nm",
    power_column: str = "power_db",
    synthetic: bool = False,
) -> dict[str, Summary]:
    """Write one summary per manifest row and return summaries keyed by device ID."""
    _validate_min_depth(min_depth_db)
    if wavelength_column == power_column:
        raise ValueError("choose two different input columns")
    devices = read_manifest(manifest)
    root = Path(scans).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("expected a directory of scans")
    destination = Path(output)
    if destination.resolve().parent == root and destination.name.casefold() in {
        f"{d.device_id}.csv".casefold() for d in devices
    }:
        raise ValueError("summary path collides with a scan name")
    rows = {
        d.device_id: _summarize(d, root, min_depth_db, wavelength_column, power_column)
        for d in devices
    }
    headers = [f.name for t in (Device, Summary) for f in fields(t)] + ["synthetic"]
    with destination.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=headers)
        writer.writeheader()
        for device in devices:
            row = rows[device.device_id]
            writer.writerow({**asdict(device), **asdict(row), "synthetic": synthetic})
    return rows
