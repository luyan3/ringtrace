# From a FEMwell mode sweep to microring spacing

At 1550 nm a 450 × 220 nm silicon strip gives a phase index of 2.35336 in this model.
Putting that number into `c / (n L)` predicts **1013.73 GHz** for a 20 µm ring.
The fitted free spectral range (FSR) near 1550 nm is about **575 GHz**.
The wavelength dependence of the mode accounts for the difference, even with
both material indices held fixed.

## Run the example

Use a fresh Python 3.12 environment from the RingTrace repository root.
The extra dependencies are local to this example.

```sh
python -m pip install . -r examples/femwell/requirements.txt
python examples/femwell/group_index.py
```

The [script](group_index.py) generates the entire noise-free through-port scan in
memory. It checks that all seven fitted resonances land on consecutive integer
orders and compares six group indices with fresh FEMwell solves.

## Two estimates from the same waveguide

1. Following the [FEMwell dispersion example](https://helgegehring.github.io/femwell/photonics/examples/vary_wavelength.html),
   reuse one triangular mesh for a wavelength sweep. Here the strip and surrounding
   oxide have fixed indices of 3.48 and 1.444. Solve for a quasi-TE mode every 5 nm
   from 1530 to 1570 nm and interpolate its phase index with a cubic spline.
2. Set `L = 2πR` and `φ = 2π n_eff(λ) L / λ`. Generate the all-pass field
   `(t − a exp(−iφ)) / (1 − a t exp(−iφ))` on a 1 pm grid from 1535 to 1565 nm.
   The field survival factor is `a = 0.994` and the self-coupling is `t = 0.989`.
   RingTrace gets only the wavelengths, power in dB and radius.
3. For each pair of fitted frequencies, RingTrace returns `n_g = c / (L Δf)`.
   This is an average over a frequency interval. For comparison, evaluate the
   local derivative at its frequency midpoint, whose wavelength is the harmonic
   mean of the two fitted wavelengths. Use three direct mode solves there and
   at ±1 nm for `n_g ≈ n_eff(λ) − λ [n_eff(λ+h) − n_eff(λ−h)] / (2h)`.

| Midpoint (nm) | Fitted FSR (GHz) | Group index from FSR | Group index from modes |
| ---: | ---: | ---: | ---: |
| 1537.6275 | 575.6715 | 4.144156 | 4.144157 |
| 1542.1799 | 575.3958 | 4.146142 | 4.146142 |
| 1546.7571 | 575.1241 | 4.148101 | 4.148102 |
| 1551.3594 | 574.8564 | 4.150032 | 4.150033 |
| 1555.9870 | 574.5931 | 4.151934 | 4.151935 |
| 1560.6402 | 574.3344 | 4.153804 | 4.153805 |

## Which digits are stable?

The largest absolute difference in the six intervals was 9.7 × 10⁻⁷ in this run.
Both paths use the same mesh. To see what this agreement leaves out, change
one numerical setting at a time at 1550 nm.

| Mesh | Difference half-step h | Group index |
| --- | ---: | ---: |
| 3,128 triangles | 20 nm | 4.14932440 |
| 3,128 triangles | 5 nm | 4.14945809 |
| 3,128 triangles | 1 nm | 4.14946664 |
| 12,512 triangles | 1 nm | 4.15153213 |

Reducing the half-step from 5 to 1 nm changed the result by 0.0000086.
One uniform mesh refinement shifted it by 0.0021. Establishing convergence
would take further refinements and a check of the cladding extent.

These are synthetic results. The ring reuses a straight waveguide mode and
omits bend corrections, material dispersion, coupler phase and backscattering.
The TE fraction and index checks guard against obvious mode changes. A sweep
through a mode crossing would need field-overlap tracking.
