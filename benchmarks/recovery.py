"""Noise-only repeatability check against an exact all-pass response.

Run after installing the project. Each seed changes spikes and Gaussian noise.
Grid, coupling curve and baseline are fixed. The percentiles describe this
simulation only and exclude lines failing the review criteria.
"""

import numpy as np
from scipy.constants import c

from ringtrace import analyze, demo_scan
from ringtrace.demo import FSR_GHZ, GROUP_INDEX, RADIUS_UM


def benchmark(scans: int = 100) -> None:
    frequencies = c / 1550 + np.arange(3, -4, -1) * FSR_GHZ
    centers = c / frequencies
    at = 0.994 * (0.9895 - 0.003 * (centers - 1550) / 22)
    widths = 2 * FSR_GHZ / np.pi * np.arcsin((1 - at) / (2 * np.sqrt(at)))
    q_reference = frequencies / widths
    errors_q, errors_pm, errors_ng = [], [], []
    extra = 0
    for seed in range(scans):
        result = analyze(*demo_scan(seed), radius_um=RADIUS_UM)
        used = set()
        for line in result.resonances:
            if line.flags:
                continue
            distances = np.abs(line.center_nm - centers)
            i = int(np.argmin(distances))
            if distances[i] > 0.1 or i in used:
                extra += 1
                continue
            used.add(i)
            errors_q.append(abs(line.loaded_q / q_reference[i] - 1) * 100)
            errors_pm.append(distances[i] * 1000)
        for gap in result.spacings:
            if gap.group_index is not None:
                errors_ng.append(abs(gap.group_index - GROUP_INDEX))
    print(f"{len(errors_q)}/{scans * 7} matched lines, {extra} extra unflagged fits")
    print(f"{len(errors_ng)}/{scans * 6} group indices returned")
    for metric, errors in [
        ("Center |pm|", errors_pm),
        ("Loaded Q |%|", errors_q),
        ("Group index", errors_ng),
    ]:
        if errors:
            p50, p95 = np.percentile(errors, [50, 95])
            print(f"{metric:14s} median {p50:.4g}    p95 {p95:.4g}")


if __name__ == "__main__":
    benchmark()
