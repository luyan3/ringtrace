import numpy as np
import pytest
from scipy.constants import c

from ringtrace import analyze, demo_scan
from ringtrace.core import _jacobian, _model
from ringtrace.demo import FSR_GHZ, GROUP_INDEX, RADIUS_UM


def single(width=4.2, depth=9.0, count=1001):
    # Independent power-deficit form with a tilted log-power baseline.
    x = np.linspace(1549.68, 1550.32, count)
    detuning = c / x - c / 1550
    transmission = 1 - (1 - 10 ** (-depth / 10)) / (1 + (2 * detuning / width) ** 2)
    y = -3.0 + 0.01 * detuning + 10 * np.log10(transmission)
    return x, y


@pytest.mark.parametrize("width,depth", [(4.2, 9), (6.0, 2.1), (18.0, 14)])
def test_known_width_and_extinction(width, depth):
    x, y = single(width, depth)
    (line,) = analyze(x, y).resonances
    assert line.center_nm == pytest.approx(1550, abs=1e-7)
    assert line.loaded_q == pytest.approx(c / 1550 / width, rel=1e-6)
    assert line.extinction_db == pytest.approx(depth, rel=1e-6)
    assert line.baseline_db == pytest.approx(-3)
    assert line.baseline_db_per_ghz == pytest.approx(0.01)
    # Convert half-depth frequencies to wavelengths rather than using log half-depth.
    edges = c / (c / 1550 + np.array([0.5, -0.5]) * width)
    assert line.linewidth_pm == pytest.approx((edges[1] - edges[0]) * 1000)
    assert not line.flags
    np.testing.assert_allclose(line.predict_db(x), y, atol=1e-6)


def test_exact_all_pass_recovery():
    report = analyze(*demo_scan(), radius_um=RADIUS_UM)
    assert len(report.resonances) == 7
    assert len(report.spacings) == 6
    assert not report.rejected
    for m, line in zip(range(3, -4, -1), report.resonances):
        frequency = c / 1550 + m * FSR_GHZ
        center = c / frequency
        # Exact FWHM of the all-pass deficit with coefficients frozen at resonance.
        at = 0.994 * (0.9895 - 0.003 * (center - 1550) / 22)
        width = 2 * FSR_GHZ / np.pi * np.arcsin((1 - at) / (2 * np.sqrt(at)))
        assert line.center_nm == pytest.approx(center, abs=0.00015)
        assert line.loaded_q == pytest.approx(frequency / width, rel=0.015)
        assert 0 < line.loaded_q_se < 0.02 * line.loaded_q
        assert 0 < line.center_se_pm < 0.15
        assert not line.flags
    for pair in report.spacings:
        assert pair.group_index == pytest.approx(GROUP_INDEX, rel=1e-4)
        assert pair.spacing_ghz == pytest.approx(FSR_GHZ, rel=1e-4)
        assert not pair.flags
    assert report.spacings[0].spacing_nm < report.spacings[-1].spacing_nm


def test_omit_index_without_round_trip_length():
    report = analyze(*demo_scan())
    assert report.spacings
    assert all(gap.group_index is None for gap in report.spacings)


def test_missing_mode_flag():
    x, y = demo_scan()
    y[np.abs(x - 1550) < 0.3] = -3.4
    report = analyze(x, y, length_um=2 * np.pi * RADIUS_UM)
    (doubled,) = [s for s in report.spacings if s.flags]
    assert "irregular_spacing" in doubled.flags
    assert doubled.spacing_ghz == pytest.approx(FSR_GHZ * 2, rel=1e-4)
    assert doubled.group_index is None


def test_two_intervals_split_without_a_reliable_reference():
    x, y = demo_scan()
    window = (x >= 1535) & (x <= 1558)
    y[np.abs(x - 1550) < 0.5] = -3.4
    report = analyze(x[window], y[window], radius_um=RADIUS_UM)
    assert len(report.resonances) == 3
    assert all(not line.flags for line in report.resonances)
    assert not report.rejected
    first, second = report.spacings
    assert first.spacing_ghz == pytest.approx(FSR_GHZ, rel=1e-4)
    assert second.spacing_ghz == pytest.approx(2 * FSR_GHZ, rel=1e-4)
    for gap in report.spacings:
        assert gap.flags == ("ambiguous_spacing",)
        assert gap.group_index is None


@pytest.mark.parametrize("stop,expected", [(1546, 1), (1552, 2)])
def test_short_regular_scan_preserves_spacings(stop, expected):
    x, y = demo_scan()
    window = (x >= 1535) & (x <= stop)
    report = analyze(x[window], y[window], radius_um=RADIUS_UM)
    assert len(report.spacings) == expected
    for gap in report.spacings:
        assert not gap.flags
        assert gap.group_index == pytest.approx(GROUP_INDEX, rel=1e-4)


@pytest.mark.parametrize("depth,threshold", [(0.005, 0.0025), (0.0002, 0.0001)])
def test_shallow_notch_inside_optimizer_bounds(depth, threshold):
    x = np.linspace(1549.7, 1550.3, 1001)
    offset = c / x - c / 1550
    deficit = (1 - 10 ** (-depth / 10)) / (1 + (2 * offset / 4) ** 2)
    (line,) = analyze(x, 10 * np.log10(1 - deficit), min_depth_db=threshold).resonances
    assert line.extinction_db == pytest.approx(depth, rel=1e-5)
    assert line.linewidth_ghz == pytest.approx(4.0, rel=1e-5)
    assert not line.flags


@pytest.mark.parametrize("radius", [5e-324, 1e-320, 1e308])
def test_impossible_round_trip_conversion(radius):
    with pytest.raises(ValueError, match="numerical range"):
        analyze(*single(), radius_um=radius)
    with pytest.raises(ValueError, match="numerical range"):
        analyze(*single(), length_um=radius)
    with pytest.raises(ValueError, match="numerical range"):
        demo_scan(radius_um=radius)


@pytest.mark.parametrize("scale", [1e-300, 1e300])
def test_impossible_frequency_conversion(scale):
    x, y = single()
    with np.errstate(all="raise"), pytest.raises(ValueError, match="frequency range"):
        analyze(x * scale, y)


def test_irregular_grid_with_spike_and_repeats():
    x, y = single()
    y += np.random.default_rng(45).normal(0, 0.03, len(y))
    y[517] += 3
    idx = np.r_[np.flatnonzero(np.arange(len(x)) % 5 != 0), 501, 502, 503]
    result = analyze(x[idx][::-1], y[idx][::-1])
    assert result.repeated_samples == 3
    (line,) = result.resonances
    assert line.excluded >= 1
    assert line.linewidth_ghz == pytest.approx(4.2, rel=0.01)
    assert line.center_nm == pytest.approx(1550, abs=0.0001)


def test_sparse_sampling_flag():
    (line,) = analyze(*single(count=40)).resonances
    assert "sparse_sampling" in line.flags


def test_single_point_spike_is_not_a_mode():
    x, y = single()
    y[:] = -3
    y[500] -= 20
    report = analyze(x, y)
    assert not report.resonances and not report.spacings


def test_jacobian_matches_numerical_difference():
    x = np.linspace(-2, 2, 51)
    p = np.array([0.12, 1.1, 9, -4, -0.1])
    step = 1e-6
    numeric = np.column_stack(
        [(_model(x, *(p + dp)) - _model(x, *(p - dp))) / (2 * step) for dp in step * np.eye(len(p))]
    )
    np.testing.assert_allclose(_jacobian(x, *p), numeric, atol=1e-7)


@pytest.mark.parametrize(
    "options",
    [
        {"radius_um": 0},
        {"length_um": -2},
        {"length_um": np.inf},
        {"radius_um": 10, "length_um": 65},
        {"min_depth_db": np.nan},
        {"min_depth_db": -1},
        {"min_depth_db": 0},
        {"min_depth_db": 5e-324},
        {"min_depth_db": 0.00009999},
        {"min_depth_db": 65},
        {"min_depth_db": np.inf},
        {"min_depth_db": True},
    ],
)
def test_invalid_options(options):
    with pytest.raises(ValueError):
        analyze(*single(), **options)


@pytest.mark.parametrize(
    "x,y",
    [
        ([1, 2], [0]),
        ([1], [np.nan]),
        (np.ones(100), np.ones(100)),
        (np.arange(50), np.ones(50)),
        (np.ones((2, 3)), np.ones((2, 3))),
    ],
)
def test_invalid_scan(x, y):
    with pytest.raises(ValueError):
        analyze(x, y)
