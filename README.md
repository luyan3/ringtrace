# RingTrace

[Explore the simulated spectrum](https://luyan3.github.io/ringtrace/) | [中文版](https://luyan3.github.io/ringtrace/?lang=zh) | [中文使用指南](docs/zh-CN.md) · [8 photonics labs · 硅光实验手册](https://luyan3.github.io/mzi-studio/labs/#ringtrace)

RingTrace fits the dips in a silicon microring transmission scan. Give it a through-port CSV and it reports each resonance's wavelength, linewidth, loaded Q and extinction. With a known round-trip length, it can also estimate group index from adjacent frequency spacings.

In the simulated scan below, the first dip is 26.85 pm wide and the last is 38.29 pm wide. Their loaded Q values are **57,051** and **40,970**. Select the dips to inspect the samples that determine those widths.

[![RingTrace showing the selected 1550 nm resonance, its fitted width and the residuals from the synthetic scan](docs/viewer.png)](https://luyan3.github.io/ringtrace/)

## Read the interactive report

- Select a dip on the upper trace or use the arrow keys on a numbered marker. The shaded wedge connects the selected interval to the enlarged fit. Choose a wavelength in **Compare** to return to that line.
- Switch to **Normalized power** to see where the fitted power deficit falls to half its maximum. The two marks give the same linewidth on both scales. Residuals always use dB.
- Tap a sample or move over the fit. With the plot focused, press the left and right arrow keys to step through the samples. Home and End jump to the first and last. Escape clears the readout.
- Download the selected window's samples and predictions as CSV, or the complete analysis as JSON below the comparison. Python computed these fits in advance. The viewer also works offline from [docs/index.html](docs/index.html).

[Can residuals reveal two unresolved notches?](https://github.com/luyan3/ringtrace/issues/1) · 拟合没有警告，残差能提示两条谱线重叠吗？

## Try the synthetic chip

From the repository root, in a Python 3.10+ environment, run

```sh
python -m pip install .
ringtrace demo -o demo --pdf
```

Open [the static report](docs/demo.png) or the newly generated `demo/report.png`. The demo simulates a 15 µm radius all-pass ring with a known group index of 4.15. The 2 pm sweep includes a curved baseline, weak ripple, Gaussian noise in dB and isolated spikes. The default seed gives seven fitted resonances, median loaded Q around **48,000** and median mode spacing around **766.48 GHz**. All data in this example are synthetic.

To regenerate the viewer data from the default simulation, run `python examples/pages_data.py demo` from the repository root. For measured spectra, use the Python commands below.

## Bring a scan

Export vacuum wavelength in **nm** and through-port power in **dB**. Power in dBm with a stable input reference works too. For positive linear power ratios, first compute `10 * log10(power_ratio)`. A positive insertion-loss trace needs its sign reversed so resonances point down.

```csv
wavelength_nm,power_db
1549.996,-12.122
1549.998,-13.887
1550.000,-14.694
```

The rows illustrate the format. Supply a full sweep including both shoulders of each notch. Use a **new output directory** for each run.

```sh
ringtrace fit demo/demo.csv -o report --radius-um 15 --pdf
ringtrace fit sweep.csv -o run2 --wavelength-column "Lambda (nm)" --power-column "Through (dBm)" --length-um 132.5
```

* For a circle, pass `--radius-um` measured at the centerline. For a racetrack, pass the **full round-trip length** with `--length-um`. Omit both to skip group index.
* Set `--min-depth-db 0.4` to search for weaker notches. The default is 0.8 dB. The accepted range is **0.0001 ≤ threshold < 65 dB**, based on the solver's numerical scale and fitted extinction limit. The detector also requires prominence of at least six estimated noise standard deviations. Detectability depends on the instrument and signal quality.
* CSV input is UTF-8 with a header, comma delimiters and decimal points. Extra columns are ignored. RingTrace sorts samples and averages exact wavelength repeats in dB. Analyze forward and reverse sweeps separately if the device drifts or has hysteresis.

| Output | Inspect |
| --- | --- |
| `report.png` | Scan, representative fit and Q trend. Summary medians omit flagged records |
| `resonances.csv` | Center, linewidth in GHz and pm, loaded Q, extinction, standard errors, baseline, fit window and flags |
| `spacing.csv` | Adjacent center spacing in nm and GHz, optional group index and flags |
| `analysis.json` | All records, rejected candidates, acquisition range, noise estimate and detection threshold |
| `fits.pdf` | With `--pdf` and at least one fit, every fitted notch and all its residuals |
| `demo.csv` | Synthetic input written by the demo command |

A scan with no detected lines produces a valid empty report. Look for a header-only `resonances.csv` or an empty `resonances` array in the JSON.

## Analyze a PICoupon sweep

Keep a separate scan directory for each coupon. For a PICoupon manifest at `demo/devices.csv`, create `demo/scans/` and save one CSV per measured ring, e.g. `demo/scans/R10000G180.csv`. Run the following command from the parent of `demo/`.

```sh
ringtrace batch demo/devices.csv demo/scans -o demo/summary.csv
```

The Python equivalent is `analyze_batch("demo/devices.csv", "demo/scans", "demo/summary.csv")`. RingTrace reads the **centerline radius in nm** and preserves the gap as metadata. The ID can [repeat across coupons](https://github.com/luyan3/picoupon/issues/1) even when waveguide widths differ. A shared scan directory can give an unmeasured device an `ok` row using another coupon's spectrum. With its own empty scan directory, that device gets `missing`.

For IDs of the form `R<radius>G<gap>`, the encoded dimensions must match `radius_nm` and, if supplied, `gap_nm`. For example, `R10000G180` requires a radius of 10,000 nm and any recorded gap must be 180 nm. A conflicting row stops the batch before it writes a summary. The names `REF_LO` and `REF_HI` are reserved for references. Custom names such as `chip_A2` are also supported, with geometry taken from the columns.

Try the [bundled manifest](examples/devices.csv) or point the demo at a sibling PICoupon checkout.

```sh
python examples/picoupon_demo.py -o coupon-demo
python examples/picoupon_demo.py -o full-demo --manifest ../picoupon/docs/devices.csv
```

The demo computes the resonance spacing from each radius with $n_g=4.15$. Radii of 6, 10 and 14 µm give about 1916, 1150 and 821 GHz. Coupling and noise are identical at a fixed radius across all gaps. These scans test the workflow without modeling how a fabricated gap affects coupling.

Each manifest row gets a state in `summary.csv` — `reference`, `missing`, `error`, `no_fit`, `flagged` or `ok`. Medians include only unflagged lines and intervals. One valid line can give Q with no spacing. Invalid scans yield an `error` row and exit status 1 after other devices are processed. Manifest errors stop the batch. Use `--synthetic` to label a batch of simulated scans. Scan filenames must be plain device IDs with a CSV extension. Symlinks and duplicate IDs are refused.

## Python API

```python
from ringtrace import analyze, demo_scan, read_scan, write_report

x, y = demo_scan(seed=7)  # or read_scan("sweep.csv")
result = analyze(x, y, radius_um=15)

for line in result.resonances:
    if not line.flags:
        print(f"{line.center_nm:.5f} nm   Q = {line.loaded_q:,.0f}")
        window = (x >= line.fit_start_nm) & (x <= line.fit_stop_nm)
        residual_db = y[window] - line.predict_db(x[window])

# To analyze and save the same synthetic scan in one call
write_report("my-run", x, y, radius_um=15, synthetic=True, pdf=True)
```

## What the fit measures

Each isolated line is modeled in optical frequency $f=c/\lambda$. A linear baseline in dB absorbs a local slope. With $u=2(f-f_0)/\Gamma$ and extinction $E$ in dB, the model is

$$
P_{\rm dB}(f)=b_0+b_1(f-f_0)+10\log_{10}\left(\frac{10^{-E/10}+u^2}{1+u^2}\right).
$$

$\Gamma$ is the full width at half of the **linear power deficit**. At a shallow notch, taking half of the dB depth can bias the linewidth. Loaded quality factor is $Q_L=f_0/\Gamma$. The pm linewidth uses the wavelengths at both half-depth frequencies.

**Spacing becomes FSR only for consecutive orders in the same mode family.** Under that assumption, the effective group index averaged across a pair is approximately $n_g=c/(L|f_{i+1}-f_i|)$, with round-trip length $L$. Missed modes, polarization families, strong dispersion and doublets can invalidate that interpretation. The automatic checks cannot establish mode identity.

The symmetric single-line model works best for isolated, well-resolved dips. Avoid extracting intrinsic Q or assigning undercoupling versus overcoupling from these power fits alone. Backscattering, thermal distortion, detector clipping, instrument broadening and a strongly varying baseline require additional modeling or measurements.

### How to review a result

1. Inspect the complete sweep for plausible mode spacing. Detection uses a three-sample median filter and a noise estimate from the median absolute deviation of adjacent dB differences. The fit uses the unsmoothed samples after duplicate handling.
2. Open the detailed PDF. A constrained soft-L1 fit identifies outliers above five robust noise scales. A least-squares refit on retained samples reports the inlier RMS. Curved or split residuals merit investigation even when flags are empty.
3. Check `flags`. A fitted line stays visible if its sampling, baseline, residuals, outlier fraction or uncertainty warrant review. Spacing flags suppress the group index if either line is flagged or a rejected candidate lies between them. The consistency check below can also flag a spacing.
4. Treat `center_se_pm` and `loaded_q_se` as local, conditional one-standard-error estimates. They use the Jacobian of the final least-squares fit and assume independent noise of constant variance in dB. They exclude wavelength calibration, sampling bias, model mismatch and detection uncertainty. Constrained or ill-conditioned fits can have missing standard errors.

| Number of adjacent intervals | Frequency-spacing consistency check |
| --- | --- |
| One | There is no independent spacing to compare. Confirm consecutive mode order before interpreting the group index. |
| Two | If each interval differs by more than 12% from their shared median, both receive `ambiguous_spacing`. Neither can establish the expected spacing. |
| Three or more | Each interval more than 12% from the median receives `irregular_spacing`. |

For example, three fitted lines with spacings of 766 and 1,532 GHz might include a missed mode. Both intervals remain visible in `spacing.csv`, with group indices blank. The batch summary retains loaded Q for clean lines and withholds both spacing and group-index medians. These checks cannot detect every missed mode, especially if every other resonance is absent.

## Compare with a waveguide mode solver

The [FEMwell example](examples/femwell) generates a synthetic through-port spectrum from a silicon strip mode sweep. Six fitted intervals give group indices within 0.000001 of the local finite differences on the same mesh. Refining that mesh shifts the 1550 nm result by about 0.0021.

## Reproduce the checks

```sh
python -m pip install ".[test]"
python -m pytest
python benchmarks/recovery.py
```

The [benchmark](benchmarks/recovery.py) varies noise and spikes over 100 seeds while holding the wavelength grid and all-pass device fixed. It compares the local Lorentzian fits to the known resonances of an [all-pass transfer function](src/ringtrace/demo.py). One run recovered **700 of 700** simulated lines, with zero extra unflagged fits. One of 600 intervals was withheld because a rejected candidate fell between the lines.

| Absolute error in this simulation | Median | 95th percentile |
| --- | ---: | ---: |
| Center (pm) | 0.0103 | 0.0388 |
| Loaded Q (%) | 0.181 | 0.538 |
| Group index | 0.0000106 | 0.0000342 |

These figures describe repeatability under the chosen noise model. Experimental accuracy depends on the instrument and device.

## Further reading

* Bogaerts et al., [Silicon microring resonators](https://doi.org/10.1002/lpor.201100017), *Laser & Photonics Reviews* 6, 47–73 (2012). All-pass response, linewidth, FSR and group index.
* McKinnon et al., [Extracting coupling and loss coefficients from a ring resonator](https://doi.org/10.1364/OE.17.018971), *Optics Express* 17 (2009). Ambiguities in assigning coupling and round-trip loss.

## License

[MIT](LICENSE) © 2026 luyan3.
