import csv
import json

import numpy as np
import pytest

from ringtrace import read_scan
from ringtrace.cli import main


def test_demo_round_trip(tmp_path):
    output = tmp_path / "demo"
    assert main(["demo", "-o", str(output), "--pdf"]) == 0
    assert (output / "report.png").read_bytes().startswith(b"\x89PNG")
    assert (output / "fits.pdf").read_bytes().startswith(b"%PDF")
    record = json.loads((output / "analysis.json").read_text())
    assert record["synthetic"]
    assert len(record["resonances"]) == 7
    with (output / "spacing.csv").open() as stream:
        assert len(list(csv.DictReader(stream))) == 6
    result = tmp_path / "repeat"
    assert main(["fit", str(output / "demo.csv"), "-o", str(result)]) == 0
    repeat = json.loads((result / "analysis.json").read_text())
    assert not repeat["synthetic"]
    assert repeat["spacings"][0]["group_index"] is None
    assert repeat["resonances"][0]["loaded_q"] == pytest.approx(record["resonances"][0]["loaded_q"])


def test_no_peaks_custom_headers(tmp_path):
    file = tmp_path / "scan.csv"
    a = np.column_stack([np.linspace(1500, 1501, 100), np.full(100, -3.0)])
    np.savetxt(file, a, delimiter=",", comments="", header="Lambda,P")
    out = tmp_path / "report"
    assert (
        main(
            [
                "fit",
                str(file),
                "-o",
                str(out),
                "--wavelength-column",
                "Lambda",
                "--power-column",
                "P",
                "--pdf",
            ]
        )
        == 0
    )
    assert (out / "report.png").exists()
    assert not (out / "fits.pdf").exists()
    assert len((out / "resonances.csv").read_text().splitlines()) == 1


@pytest.mark.parametrize("bad", ["NaN", "x", "inf", ""])
def test_bad_csv(tmp_path, bad):
    file = tmp_path / "input.csv"
    file.write_text(f"wavelength_nm,power_db\n1550,{bad}\n")
    with pytest.raises(ValueError, match="line 2"):
        read_scan(file)


def test_duplicate_headers(tmp_path):
    file = tmp_path / "input.csv"
    file.write_text("wavelength_nm,power_db,power_db\n1550,-1,-2\n")
    with pytest.raises(ValueError, match="expected one CSV"):
        read_scan(file)


def test_no_overwrite(tmp_path):
    marker = tmp_path / "analysis.json"
    marker.write_text("keep")
    with pytest.raises(SystemExit) as error:
        main(["demo", "-o", str(tmp_path)])
    assert error.value.code == 2
    assert marker.read_text() == "keep"


def test_depth_underflow_is_an_input_error(tmp_path, capsys):
    output = tmp_path / "demo"
    with pytest.raises(SystemExit) as exc:
        main(["demo", "--min-depth-db", "1e-999", "-o", str(output)])
    assert exc.value.code == 2
    assert "min_depth_db" in capsys.readouterr().err
    assert not output.exists()
