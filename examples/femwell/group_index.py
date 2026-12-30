"""Compare differences of FEMwell phase indices with fitted synthetic ring spacings."""

from functools import cache

import numpy as np
from femwell.maxwell.waveguide import compute_modes
from scipy.constants import c
from scipy.interpolate import CubicSpline
from skfem import Basis, ElementTriP0, MeshTri
from threadpoolctl import threadpool_limits

from ringtrace import analyze

RADIUS_UM = 20.0
LENGTH_NM = 2 * np.pi * RADIUS_UM * 1000


def axis(width, intervals):
    # Put nodes exactly on the core boundaries and grade the cladding outwards.
    outer = width / 2 + np.geomspace(0.02, 1.1, 11)
    return np.r_[-outer[::-1], np.linspace(-width / 2, width / 2, intervals + 1), outer]


def mode_solver(mesh):
    basis = Basis(mesh, ElementTriP0())
    x, y = basis.doflocs
    core = (abs(x) < 0.225) & (abs(y) < 0.110)
    epsilon = np.where(core, 3.48**2, 1.444**2)

    @cache
    def solve(wavelength_nm):
        mode = compute_modes(
            basis, epsilon, wavelength=wavelength_nm / 1000, n_guess=2.4, num_modes=1
        )[0]
        if not (mode.te_fraction > 0.9 and 2.2 < mode.n_eff.real < 2.6):
            raise RuntimeError(f"Check mode identity at {wavelength_nm:g} nm")
        return mode.n_eff.real

    return solve


def synthetic_scan(solve):
    # Interpolate phase index only. No group index or target FSR enters the model.
    knots = np.arange(1530, 1571, 5)
    phase_index = CubicSpline(knots, [solve(w) for w in knots])
    wavelength_nm = np.linspace(1535, 1565, 30001)
    orders = LENGTH_NM * phase_index(wavelength_nm) / wavelength_nm
    a, t = 0.994, 0.989  # field survival and self-coupling
    field = np.exp(-2j * np.pi * orders)
    power_db = 20 * np.log10(abs((t - a * field) / (1 - a * t * field)))
    return wavelength_nm, power_db, phase_index


def group_index(solve, wavelength_nm, half_step_nm):
    w, h = wavelength_nm, half_step_nm
    return solve(w) - w * (solve(w + h) - solve(w - h)) / (2 * h)


def main():
    mesh = MeshTri.init_tensor(axis(0.45, 24), axis(0.22, 12))
    solve = mode_solver(mesh)
    wavelength_nm, power_db, phase_index = synthetic_scan(solve)
    result = analyze(wavelength_nm, power_db, radius_um=RADIUS_UM)
    if result.rejected or len(result.spacings) != 6 or any(s.flags for s in result.spacings):
        raise RuntimeError("Check the spectrum for rejected, missing or flagged lines")

    centers = np.array([r.center_nm for r in result.resonances])
    orders = LENGTH_NM * phase_index(centers) / centers
    np.testing.assert_allclose(orders, orders.round(), atol=1e-4, rtol=0)
    np.testing.assert_array_equal(np.diff(orders.round()), -1)

    print("midpoint_nm    FSR_GHz   n_g(FSR)    n_g(FEM)    delta n_g")
    for spacing in result.spacings:
        # The midpoint in frequency corresponds to the harmonic mean in wavelength.
        w = 2 / (1 / spacing.left_nm + 1 / spacing.right_nm)
        ng = group_index(solve, w, 1.0)
        delta = spacing.group_index - ng
        print(
            f"{w:11.4f}  {spacing.spacing_ghz:9.4f}  {spacing.group_index:9.6f}  "
            f"{ng:10.6f}  {delta:+12.2e}"
        )
        np.testing.assert_allclose(spacing.group_index, ng, atol=1e-5, rtol=0)

    print("\nAt 1550 nm:")
    for h in (20, 5, 1):
        print(f"h = {h:2} nm  n_g = {group_index(solve, 1550, h):.8f}")
    fine = mode_solver(mesh.refined())
    print(f"h =  1 nm  n_g = {group_index(fine, 1550, 1):.8f} (refined mesh)")
    n_eff = solve(1550)
    ng = group_index(solve, 1550, 1)
    print(f"n_eff = {n_eff:.6f}")
    print(f"Local FSR using n_g:   {c / (LENGTH_NM * ng):.3f} GHz")
    print(f"Local FSR using n_eff: {c / (LENGTH_NM * n_eff):.3f} GHz")


if __name__ == "__main__":
    with threadpool_limits(limits=1, user_api="blas"):
        main()
