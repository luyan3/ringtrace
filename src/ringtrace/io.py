"""Plain CSV in, inspectable records and a static preview out."""

import csv
import json
from dataclasses import asdict, fields
from pathlib import Path

import numpy as np
from numpy.typing import ArrayLike

from .core import Analysis, Array, Resonance, Spacing, _prepare, analyze


def read_scan(
    path: str | Path,
    wavelength_column: str = "wavelength_nm",
    power_column: str = "power_db",
) -> tuple[Array, Array]:
    """Read two named columns from a comma-separated instrument export."""
    if wavelength_column == power_column:
        raise ValueError("choose two different input columns")
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        header = [item.strip() for item in next(reader, [])]
        for name in (wavelength_column, power_column):
            if header.count(name) != 1:
                raise ValueError(f"expected one CSV column named {name!r}")
        a, b = header.index(wavelength_column), header.index(power_column)
        data = []
        for row in reader:
            if not row:
                continue
            try:
                point = float(row[a]), float(row[b])
                if not np.isfinite(point).all():
                    raise ValueError
            except (IndexError, ValueError) as exc:
                raise ValueError(f"invalid numeric data on CSV line {reader.line_num}") from exc
            data.append(point)
    if not data:
        raise ValueError("CSV has no samples")
    x, y = np.array(data).T
    return x, y


def _write_rows(path, row_type, rows):
    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=[f.name for f in fields(row_type)])
        writer.writeheader()
        for row in rows:
            writer.writerow({**asdict(row), "flags": "|".join(row.flags)})


def write_report(
    directory: str | Path,
    wavelength_nm: ArrayLike,
    power_db: ArrayLike,
    *,
    radius_um: float | None = None,
    length_um: float | None = None,
    min_depth_db: float = 0.8,
    synthetic: bool = False,
    pdf: bool = False,
) -> Analysis:
    """Analyze and save a new report directory. Never replace a previous run."""
    from .plot import plot_overview, plot_pages

    result = analyze(
        wavelength_nm,
        power_db,
        radius_um=radius_um,
        length_um=length_um,
        min_depth_db=min_depth_db,
    )
    x, y = _prepare(wavelength_nm, power_db)
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=False)
    if synthetic:
        np.savetxt(
            root / "demo.csv",
            np.column_stack([x, y]),
            delimiter=",",
            header="wavelength_nm,power_db",
            comments="",
            fmt="%.12f",
        )
    _write_rows(root / "resonances.csv", Resonance, result.resonances)
    _write_rows(root / "spacing.csv", Spacing, result.spacings)
    record = {"synthetic": synthetic, "min_depth_db": min_depth_db, **asdict(result)}
    (root / "analysis.json").write_text(
        json.dumps(record, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    plot_overview(root / "report.png", x, y, result, synthetic)
    if pdf and result.resonances:
        plot_pages(root / "fits.pdf", x, y, result, synthetic)
    return result
