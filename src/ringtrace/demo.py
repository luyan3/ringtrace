"""Synthetic all-pass device with a known round-trip delay."""

import numpy as np
from scipy.constants import c

from .core import _round_trip_um

RADIUS_UM = 15.0
GROUP_INDEX = 4.15
FSR_GHZ = c / (2 * np.pi * RADIUS_UM * 1000 * GROUP_INDEX)


def demo_scan(seed: int = 7, *, radius_um: float = RADIUS_UM) -> tuple[np.ndarray, np.ndarray]:
    """Return wavelength in nm and synthetic through-port power in dB."""
    if radius_um is None:
        raise ValueError("radius_um must be finite and positive")
    length_um = _round_trip_um(radius_um, None)
    rng = np.random.default_rng(seed)
    wavelength = np.linspace(1528, 1572, 22_001)
    detuning = c / wavelength - c / 1550
    fsr_ghz = c / (length_um * 1000 * GROUP_INDEX)
    if not (np.isfinite(fsr_ghz) and fsr_ghz > 0):
        raise ValueError("radius_um is outside the numerical range")
    x = (wavelength - 1550) / 22

    # Exact all-pass intensity. a and t are field coefficients.
    a = 0.994
    t = 0.9895 - 0.003 * x
    try:
        with np.errstate(over="raise", under="raise", invalid="raise"):
            phase = 2 * np.pi * detuning / fsr_ghz
            interference = 4 * a * t * np.sin(phase / 2) ** 2
    except FloatingPointError as exc:
        raise ValueError("radius_um is outside the numerical range") from exc
    power = ((a - t) ** 2 + interference) / ((1 - a * t) ** 2 + interference)
    baseline = -3.4 + 0.65 * x - 1.6 * x**2 + 0.045 * np.sin(2 * np.pi * x * 9)
    noise = rng.normal(0, 0.04, wavelength.size)
    spikes = rng.choice(wavelength.size, 18, replace=False)
    noise[spikes] += rng.choice([-1.2, 1.2], size=spikes.size)
    return wavelength, baseline + 10 * np.log10(power) + noise
