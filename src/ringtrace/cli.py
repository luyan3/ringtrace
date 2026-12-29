"""Command-line entry point."""

import argparse
import csv
from collections import Counter
from pathlib import Path

from .batch import analyze_batch
from .demo import RADIUS_UM, demo_scan
from .io import read_scan, write_report


def main(argv=None):
    parser = argparse.ArgumentParser(prog="ringtrace", description="Fit microring spectra.")
    commands = parser.add_subparsers(dest="mode", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("-o", "--out", required=True, type=Path, help="new report directory")
    common.add_argument("--pdf", action="store_true", help="one PDF page per fitted notch")
    depth_help = "minimum depth in [0.0001, 65) dB, default 0.8"
    common.add_argument("--min-depth-db", type=float, default=0.8, help=depth_help)
    commands.add_parser("demo", parents=[common], help="generate and fit a synthetic scan")
    fit = commands.add_parser("fit", parents=[common], help="read a through-port power CSV")
    fit.add_argument("input", type=Path)
    batch = commands.add_parser("batch", help="summarize a PICoupon device manifest")
    batch.add_argument("manifest", type=Path, help="PICoupon devices.csv")
    batch.add_argument("scans", type=Path, help="directory containing <device_id>.csv files")
    batch.add_argument("-o", "--out", type=Path, required=True, help="new summary CSV file")
    batch.add_argument("--min-depth-db", type=float, default=0.8, help=depth_help)
    batch.add_argument("--synthetic", action="store_true", help="mark all scans as synthetic")
    for command in (fit, batch):
        command.add_argument("--wavelength-column", default="wavelength_nm")
        command.add_argument("--power-column", default="power_db")
    geometry = fit.add_mutually_exclusive_group()
    geometry.add_argument("--radius-um", type=float, help="circular ring centerline radius")
    geometry.add_argument("--length-um", type=float, help="full round-trip length")
    args = parser.parse_args(argv)
    synthetic = args.mode == "demo"
    try:
        if args.mode == "batch":
            rows = analyze_batch(
                args.manifest,
                args.scans,
                args.out,
                min_depth_db=args.min_depth_db,
                wavelength_column=args.wavelength_column,
                power_column=args.power_column,
                synthetic=args.synthetic,
            )
            counts = Counter(row.state for row in rows.values())
            print(", ".join(f"{n} {state}" for state, n in counts.items()))
            print(f"Summary saved in {args.out}")
            return 1 if counts["error"] else 0
        if synthetic:
            x, y = demo_scan()
            radius, length = RADIUS_UM, None
        else:
            x, y = read_scan(args.input, args.wavelength_column, args.power_column)
            radius, length = args.radius_um, args.length_um
        report = write_report(
            args.out,
            x,
            y,
            radius_um=radius,
            length_um=length,
            min_depth_db=args.min_depth_db,
            synthetic=synthetic,
            pdf=args.pdf,
        )
    except FileExistsError:
        parser.error(f"{args.out} already exists. Choose a new output path.")
    except (OSError, csv.Error, ValueError) as exc:
        parser.error(str(exc))
    count = len(report.resonances)
    flagged = sum(bool(line.flags) for line in report.resonances)
    print(f"{count} fitted ({flagged} flagged), {len(report.rejected)} rejected")
    if not count:
        print(
            f"No fits. Check scan range and prominence threshold ({report.prominence_db:.3g} dB)."
        )
    elif report.spacings:
        print("Check mode order and family before interpreting adjacent spacings as FSR.")
    print(f"Report saved in {args.out}")
    return 0
