"""Single-mode, local fits in optical frequency. c / nm gives GHz."""

from dataclasses import dataclass
from itertools import pairwise
from math import pi

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.constants import c
from scipy.ndimage import median_filter
from scipy.optimize import least_squares
from scipy.signal import find_peaks
from scipy.stats import median_abs_deviation

Array = NDArray[np.float64]


@dataclass(frozen=True)
class Resonance:
    center_nm: float
    center_se_pm: float | None
    linewidth_ghz: float
    linewidth_pm: float
    loaded_q: float
    loaded_q_se: float | None
    extinction_db: float
    baseline_db: float
    baseline_db_per_ghz: float
    fit_start_nm: float
    fit_stop_nm: float
    samples: int
    excluded: int
    inlier_rms_db: float
    flags: tuple[str, ...]

    def predict_db(self, wavelength_nm: ArrayLike) -> Array:
        """Evaluate within this line's local fit interval."""
        delta = c / np.asarray(wavelength_nm) - c / self.center_nm
        return _model(
            delta,
            0,
            self.linewidth_ghz,
            self.extinction_db,
            self.baseline_db,
            self.baseline_db_per_ghz,
        )


@dataclass(frozen=True)
class Spacing:
    left_nm: float
    right_nm: float
    spacing_nm: float
    spacing_ghz: float
    group_index: float | None
    flags: tuple[str, ...]


@dataclass(frozen=True)
class Rejection:
    candidate_nm: float
    reason: str


@dataclass(frozen=True)
class Analysis:
    samples: int
    repeated_samples: int
    start_nm: float
    stop_nm: float
    noise_db: float
    prominence_db: float
    length_um: float | None
    resonances: tuple[Resonance, ...]
    spacings: tuple[Spacing, ...]
    rejected: tuple[Rejection, ...]


def _prepare(wavelength_nm: ArrayLike, power_db: ArrayLike) -> tuple[Array, Array]:
    x, y = np.asarray(wavelength_nm, dtype=float), np.asarray(power_db, dtype=float)
    if x.ndim != 1 or x.shape != y.shape:
        raise ValueError("wavelength and power must be 1D arrays of equal length")
    if not (np.isfinite(x).all() and np.isfinite(y).all()):
        raise ValueError("all samples must be finite")
    if np.any(x <= 0):
        raise ValueError("wavelengths must be positive in nm")
    order = np.argsort(x)
    x, y = x[order], y[order]
    if np.any(np.diff(x) == 0):
        x, starts, counts = np.unique(x, return_index=True, return_counts=True)
        # Repeated instrument samples are averaged in the stated dB noise model.
        y = np.add.reduceat(y, starts) / counts
    if len(x) < 15:
        raise ValueError("at least 15 distinct wavelengths are required")
    return x, y


def _model(x, center, width, extinction, baseline, slope):
    u2 = (2 * (x - center) / width) ** 2
    minimum = 10 ** (-extinction / 10)
    return baseline + slope * x + 10 * np.log10((minimum + u2) / (1 + u2))


def _jacobian(x, center, width, extinction, baseline, slope):
    u = 2 * (x - center) / width
    minimum = 10 ** (-extinction / 10)
    gradient = (20 / np.log(10)) * u * (1 - minimum) / ((minimum + u**2) * (1 + u**2))
    return np.column_stack(
        (
            -2 * gradient / width,
            -u * gradient / width,
            -minimum / (minimum + u**2),
            np.ones_like(x),
            x,
        )
    )


def _standard_errors(result, scale, frequency):
    # Ordinary least squares on retained samples. Frequency offset and width
    # share a scale, so their covariance contributes to uncertainty in Q.
    _, singular, vt = np.linalg.svd(result.jac, full_matrices=False)
    if singular[-1] <= singular[0] * 1e-10 or np.any(result.active_mask):
        return None, None
    variance = 2 * result.cost / (result.fun.size - result.x.size)
    cov = (vt.T / singular**2) @ vt * variance
    width = result.x[1] * scale
    dq = np.array([scale / width, -frequency * scale / width**2])
    center_se_pm = 1000 * c * scale / frequency**2 * np.sqrt(cov[0, 0])
    q_se = np.sqrt(max(0, dq @ cov[:2, :2] @ dq))
    return float(center_se_pm), float(q_se)


def _fit_line(x, y, idx, scale, depth, noise, min_depth):
    """Fit one notch in scaled detuning. Return a fit or a rejection reason."""
    ref = c / x[idx]
    z = (c / x - ref) / scale
    initial = [0.0, 1.0, min(depth, 60), y[idx] + depth, 0.0]
    bounds = ([-0.8, 0.12, 0.01, -np.inf, -np.inf], [0.8, 4, 65, np.inf, np.inf])

    def solve(p, u, data, loss):
        return least_squares(
            lambda a: _model(u, *a) - data,
            p,
            jac=lambda a: _jacobian(u, *a),
            bounds=bounds,
            loss=loss,
            f_scale=max(noise, 1e-4),
            max_nfev=250,
        )

    robust = solve(initial, z, y, "soft_l1")
    if not robust.success:
        return "robust fit did not converge"
    sigma = max(noise, median_abs_deviation(robust.fun, scale="normal"), 1e-6)
    keep = np.abs(robust.fun) <= 5 * sigma
    if keep.sum() < 12:
        return "too few inliers"
    fit = solve(robust.x, z[keep], y[keep], "linear")
    if not fit.success:
        return "least-squares refit did not converge"
    offset, width, extinction, baseline, slope = fit.x
    if extinction < min_depth:
        return "fitted extinction below threshold"
    if abs(offset) > 0.79 or width < 0.125 or width > 3.95:
        return "center or width hit search limits"
    if not z[-1] < offset < z[0]:
        return "center outside sampled window"
    frequency = ref + scale * offset
    width_ghz = scale * width
    if frequency <= width_ghz / 2:
        return "nonphysical frequency range"
    quality = frequency / width_ghz
    center_se, q_se = _standard_errors(fit, scale, frequency)
    rms = np.sqrt(np.mean(fit.fun**2))
    excluded = len(x) - int(keep.sum())

    flags = []
    positions = (z[keep] - offset) / width
    if min(positions[0], -positions[-1]) < 1.6:
        flags.append("short_baseline")
    near = positions[np.abs(positions) <= 1]
    if len(near) < 10 or np.max(np.abs(np.diff(near, prepend=1, append=-1))) > 0.3:
        flags.append("sparse_sampling")
    if rms > 0.1 * extinction:
        flags.append("poor_fit")
    if excluded > 0.05 * len(x):
        flags.append("many_outliers")
    if q_se is None or q_se > quality * 0.15:
        flags.append("uncertain_fit")
    # Convert both half-depth endpoints, without a small-bandwidth approximation.
    width_pm = 1e3 * c * width_ghz / (frequency**2 - (width_ghz / 2) ** 2)
    return Resonance(
        center_nm=float(c / frequency),
        center_se_pm=center_se,
        linewidth_ghz=float(width_ghz),
        linewidth_pm=float(width_pm),
        loaded_q=float(quality),
        loaded_q_se=q_se,
        extinction_db=float(extinction),
        baseline_db=float(baseline + slope * offset),
        baseline_db_per_ghz=float(slope / scale),
        fit_start_nm=float(x[0]),
        fit_stop_nm=float(x[-1]),
        samples=len(x),
        excluded=excluded,
        inlier_rms_db=float(rms),
        flags=tuple(flags),
    )


def _spacings(lines, rejected, length_um):
    pairs = list(pairwise(lines))
    gaps = [c / left.center_nm - c / right.center_nm for left, right in pairs]
    median = np.median(gaps) if len(gaps) >= 3 else None
    for (left, right), gap in zip(pairs, gaps):
        a, b = left.center_nm, right.center_nm
        flags = []
        if left.flags or right.flags:
            flags.append("review_fit")
        if any(a < item.candidate_nm < b for item in rejected):
            flags.append("rejected_between")
        if median is not None and abs(gap / median - 1) > 0.12:
            flags.append("irregular_spacing")
        ng = c / (gap * length_um * 1000) if length_um and not flags else None
        yield Spacing(a, b, b - a, gap, ng, tuple(flags))


def analyze(
    wavelength_nm: ArrayLike,
    power_db: ArrayLike,
    *,
    radius_um: float | None = None,
    length_um: float | None = None,
    min_depth_db: float = 0.8,
) -> Analysis:
    """Fit isolated through-port notches, ordered by increasing wavelength.

    Pass the centerline radius of a circular ring or the total round-trip length
    for a racetrack to estimate group index. An empty scan result is valid.
    """
    if radius_um is not None and length_um is not None:
        raise ValueError("give only one of radius_um and length_um")
    if radius_um is not None:
        length_um = 2 * pi * radius_um
    if length_um is not None and not (np.isfinite(length_um) and length_um > 0):
        raise ValueError("round-trip length must be finite and positive")
    if not (np.isfinite(min_depth_db) and min_depth_db > 0):
        raise ValueError("min_depth_db must be finite and positive")
    x, y = _prepare(wavelength_nm, power_db)
    noise = float(median_abs_deviation(np.diff(y), scale="normal") / np.sqrt(2))
    threshold = max(min_depth_db, 6 * noise)
    # Filter only for detection. No interpolation or smoothing is used for fits.
    smooth = median_filter(y, size=3)
    peaks, props = find_peaks(-smooth, prominence=threshold)
    lines, rejected = [], []
    for j, i in enumerate(peaks):
        depth = props["prominences"][j]
        # Estimate the initial width at half the linear power deficit.
        level = smooth[i] + depth + 10 * np.log10((1 + 10 ** (-depth / 10)) / 2)
        left = right = i
        while left > 0 and smooth[left] < level:
            left -= 1
        while right < len(x) - 1 and smooth[right] < level:
            right += 1
        scale = c / x[left] - c / x[right]
        # Limit local windows by neighboring minima, including rejected ones.
        start = max(0, min(i - 8, np.searchsorted(x, x[i] - 4 * (x[right] - x[left]))))
        stop = min(len(x), max(i + 9, np.searchsorted(x, x[i] + 4 * (x[right] - x[left]))))
        if j:
            start = max(start, (peaks[j - 1] + i) // 2 + 1)
        if j + 1 < len(peaks):
            stop = min(stop, (peaks[j + 1] + i) // 2 + 1)
        if stop - start < 15 or min(i - start, stop - 1 - i) < 3 or scale <= 0:
            result = "not enough samples on both sides"
        else:
            result = _fit_line(
                x[start:stop], y[start:stop], i - start, scale, depth, noise, min_depth_db
            )
        if isinstance(result, str):
            rejected.append(Rejection(float(x[i]), result))
        else:
            lines.append(result)
    return Analysis(
        samples=len(x),
        repeated_samples=len(wavelength_nm) - len(x),
        start_nm=float(x[0]),
        stop_nm=float(x[-1]),
        noise_db=noise,
        prominence_db=threshold,
        length_um=length_um,
        resonances=tuple(lines),
        spacings=tuple(_spacings(lines, rejected, length_um)),
        rejected=tuple(rejected),
    )
