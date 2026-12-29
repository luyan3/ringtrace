"""Generate synthetic scans from PICoupon radii and run the batch join."""

import argparse
from pathlib import Path

import numpy as np

from ringtrace import analyze_batch, demo_scan
from ringtrace.batch import read_manifest


def run(manifest: Path, directory: Path):
    devices = read_manifest(manifest)
    scans = directory / "scans"
    directory.mkdir(parents=True, exist_ok=False)
    scans.mkdir()
    for device in devices:
        if device.kind == "ring":
            # The gap is metadata only. Every ring uses the same coupling curve.
            x, y = demo_scan(radius_um=device.radius_nm / 1000)
            with (scans / f"{device.device_id}.csv").open("x", encoding="utf-8") as stream:
                np.savetxt(
                    stream,
                    np.column_stack([x, y]),
                    delimiter=",",
                    header="wavelength_nm,power_db",
                    comments="",
                    fmt="%.12f",
                )
    output = directory / "summary.csv"
    analyze_batch(manifest, scans, output, synthetic=True)
    print(f"Synthetic batch saved in {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=Path(__file__).with_name("devices.csv"))
    parser.add_argument("-o", "--out", type=Path, required=True, help="new directory")
    args = parser.parse_args()
    run(args.manifest, args.out)
