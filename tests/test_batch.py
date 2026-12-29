import csv
import runpy
from pathlib import Path

import numpy as np
import pytest
from scipy.constants import c

from ringtrace import analyze_batch, demo_scan
from ringtrace.cli import main

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def manifest_at(path, body):
    path.write_text("device_id,kind,radius_nm\n" + body, encoding="utf-8")
    return path


def write_scan(path, x, y):
    np.savetxt(
        path, np.column_stack([x, y]), delimiter=",", header="wavelength_nm,power_db", comments=""
    )


def test_standalone_demo_and_radius_conversion(tmp_path):
    example = runpy.run_path(str(EXAMPLES / "picoupon_demo.py"))
    example["run"](EXAMPLES / "devices.csv", tmp_path / "run")
    with (tmp_path / "run/summary.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    assert [r["state"] for r in rows] == ["reference", "ok", "ok", "ok", "reference"]
    assert all(r["synthetic"] == "True" for r in rows)
    for row, radius_nm in zip(rows[1:4], [6000, 10000, 14000]):
        expected_ghz = c / (2 * np.pi * radius_nm * 4.15)
        assert float(row["median_spacing_ghz"]) == pytest.approx(expected_ghz, rel=1e-4)
        assert float(row["median_group_index"]) == pytest.approx(4.15, rel=1e-4)


def test_batch_keeps_each_device(tmp_path):
    manifest = manifest_at(
        tmp_path / "devices.csv",
        "ref,reference,\na,ring,15000\nb,ring,15000\nc,ring,15000\nd,ring,15000\ne,ring,15000\n",
    )
    scans = tmp_path / "scans"
    scans.mkdir()
    (scans / "a.csv").write_text("bad\n")
    x, y = demo_scan()
    write_scan(scans / "b.csv", x, np.full(len(x), -3.0))
    write_scan(scans / "c.csv", x, y)
    y[np.abs(x - 1550) < 0.3] = -3.4  # remove a mode to trigger interval checks
    write_scan(scans / "d.csv", x, y)
    out = tmp_path / "result.csv"
    code = main(["batch", str(manifest), str(scans), "-o", str(out), "--synthetic"])
    assert code == 1  # one malformed scan, other rows still written
    with out.open() as stream:
        rows = list(csv.DictReader(stream))
    assert [r["device_id"] for r in rows] == ["ref", "a", "b", "c", "d", "e"]
    states = ["reference", "error", "no_fit", "ok", "flagged", "missing"]
    assert [r["state"] for r in rows] == states
    assert rows[4]["notes"] == "irregular_spacing"
    assert rows[4]["valid_pairs"] == "4"
    assert rows[5]["median_loaded_q"] == ""


@pytest.mark.parametrize("name", ["../other", r"..\other", "C:bad", "CON", "=1+1", ".hidden"])
def test_refuse_unsafe_names(tmp_path, name):
    manifest = manifest_at(tmp_path / "devices.csv", f"{name},ring,6000\n")
    out = tmp_path / "summary.csv"
    with pytest.raises(ValueError, match="unsafe device_id"):
        analyze_batch(manifest, tmp_path, out)
    assert not out.exists()


def test_reject_ambiguous_identifiers(tmp_path):
    manifest = manifest_at(tmp_path / "devices.csv", "a,ring,6000\nA,ring,6000\n")
    with pytest.raises(ValueError, match="duplicate device_id"):
        analyze_batch(manifest, tmp_path, tmp_path / "summary.csv")


def test_refuse_symlink(tmp_path, monkeypatch):
    manifest = manifest_at(tmp_path / "devices.csv", "a,ring,6000\n")
    scans = tmp_path / "scans"
    scans.mkdir()
    try:
        (scans / "a.csv").symlink_to(manifest)
    except OSError:
        # Some Windows accounts cannot create symlinks. Exercise the rejection
        # branch there, while other hosts check a real out-of-directory link.
        is_link = Path.is_symlink
        monkeypatch.setattr(Path, "is_symlink", lambda p: p == scans / "a.csv" or is_link(p))
    summary = analyze_batch(manifest, scans, tmp_path / "summary.csv")
    assert summary["a"].state == "error"
    assert summary["a"].notes == "unsafe_scan_path"


def test_never_replace_scan_or_summary(tmp_path):
    manifest = manifest_at(tmp_path / "devices.csv", "a,ring,6000\n")
    with pytest.raises(ValueError, match="collides"):
        analyze_batch(manifest, tmp_path, tmp_path / "a.csv")
    out = tmp_path / "summary.csv"
    out.write_text("keep")
    with pytest.raises(FileExistsError):
        analyze_batch(manifest, tmp_path, out)
    assert out.read_text() == "keep"
