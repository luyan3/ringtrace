"""Print-friendly figures without pyplot or a display server."""

import numpy as np
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Arc, Rectangle
from matplotlib.ticker import MaxNLocator
from scipy.constants import c

INK = "#123f3e"
MUTED = "#456a63"
ACCENT = "#a51e51"
GRID = "#bdd1c6"
PAPER = "#fbfdf9"
MINT = "#e2f2e9"


def _sheet(label):
    fig = Figure(figsize=(13.2, 8.2), facecolor=PAPER)
    fig.add_artist(Rectangle((0, 0.75), 1, 0.25, fc=MINT, ec="none", zorder=-1))
    # All-pass ring and bus, scaled to keep the circle round.
    for start, color in ((90, INK), (270, ACCENT)):
        fig.add_artist(
            Arc(
                (0.073, 0.941),
                0.029,
                0.029 * 13.2 / 8.2,
                theta1=start,
                theta2=start + 180,
                ec=color,
                lw=2.8,
            )
        )
    fig.add_artist(Line2D([0.052, 0.094], [0.909, 0.909], lw=2.8, color=ACCENT))
    fig.text(0.104, 0.914, "RingTrace", fontsize=28, color=INK, family="DejaVu Serif")
    fig.text(0.948, 0.929, label, ha="right", color=INK, fontsize=12)
    fig.add_artist(Line2D([0.052, 0.948], [0.876, 0.876], lw=0.8, color=GRID))
    return fig


def _metrics(fig, values):
    for i, (label, value) in enumerate(values):
        xx = 0.055 + i * 0.23
        fig.text(xx, 0.83, label, color=MUTED, fontsize=11)
        fig.text(xx, 0.777, value, color=INK, size=19, family="DejaVu Serif")


def _axes(fig, rect, title, xlabel, ylabel):
    ax = fig.add_axes(rect, facecolor=PAPER)
    ax.set_title(title, loc="left", size=14, color=INK, family="DejaVu Serif", pad=10)
    ax.set_xlabel(xlabel, color=MUTED, labelpad=5, size=11)
    ax.set_ylabel(ylabel, color=MUTED, labelpad=6, size=11)
    ax.grid(axis="y", color=GRID, linewidth=0.55)
    ax.set_axisbelow(True)
    ax.spines[["left", "top", "right"]].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=MUTED, length=0, pad=6)
    ax.xaxis.set_major_locator(MaxNLocator(6))
    ax.yaxis.set_major_locator(MaxNLocator(5))
    ax.ticklabel_format(axis="both", useOffset=False)
    return ax


def _window(x, y, line):
    region = (x >= line.fit_start_nm) & (x <= line.fit_stop_nm)
    xx = x[region]
    fine = np.linspace(xx[0], xx[-1], 1001)
    return xx, y[region], fine


def _normalized_fit(ax, x, y, line):
    xx, yy, fine = _window(x, y, line)

    def normalized(wavelength, power):
        detuning = c / wavelength - c / line.center_nm
        baseline = line.baseline_db + line.baseline_db_per_ghz * detuning
        return 10 ** ((power - baseline) / 10)

    ax.plot(
        (xx - line.center_nm) * 1000,
        normalized(xx, yy),
        "o",
        ms=3.8,
        color=INK,
        mec=PAPER,
        mew=0.45,
        zorder=3,
    )
    ax.plot(
        (fine - line.center_nm) * 1000,
        normalized(fine, line.predict_db(fine)),
        color=ACCENT,
        lw=2,
    )
    half = (1 + 10 ** (-line.extinction_db / 10)) / 2
    endpoints = c / (c / line.center_nm + np.array([0.5, -0.5]) * line.linewidth_ghz)
    ax.plot((endpoints - line.center_nm) * 1000, [half] * 2, "|-", color=INK, lw=1.5, ms=9)
    ax.annotate(
        f"{line.linewidth_pm:.2f} pm",
        (0, half),
        xytext=(0, 6),
        textcoords="offset points",
        color=INK,
        weight="bold",
        ha="center",
        bbox={"facecolor": PAPER, "edgecolor": "none", "pad": 1},
    )
    ax.set_xlim(-2.15 * line.linewidth_pm, 2.15 * line.linewidth_pm)
    ax.margins(y=0.1)


def _residuals(ax, x, y, line):
    xx, yy, _ = _window(x, y, line)
    ax.axhline(0, lw=1, color=MUTED)
    ax.plot((xx - line.center_nm) * 1000, yy - line.predict_db(xx), "o", ms=3.4, color=INK)


def plot_overview(path, x, y, report, synthetic):
    label = "Synthetic through-port scan" if synthetic else "Through-port scan"
    fig = _sheet(f"{label}, {report.samples:,} samples")
    lines = report.resonances
    clean = [line for line in lines if not line.flags]
    gaps = [item.spacing_ghz for item in report.spacings if not item.flags]
    indices = [item.group_index for item in report.spacings if item.group_index is not None]
    _metrics(
        fig,
        [
            ("Fits passing checks", f"{len(clean)} / {len(lines)}"),
            ("Median loaded Q", f"{np.median([r.loaded_q for r in clean]):,.0f}" if clean else "—"),
            ("Median spacing", f"{np.median(gaps):,.2f} GHz" if gaps else "—"),
            ("Median group index", f"{np.median(indices):.4f}" if indices else "—"),
        ],
    )
    ax = _axes(
        fig, [0.103, 0.486, 0.84, 0.21], "Through-port spectrum", "Wavelength (nm)", "Power (dB)"
    )
    ax.plot(x, y, lw=1.1, color=INK)
    ax.set_xlim(x[0], x[-1])
    ax.margins(y=0.13)
    if lines:
        focus = (clean or lines)[len(clean or lines) // 2]
        ax.axvline(focus.center_nm, color=ACCENT, lw=1.2, ls=":")
        ax.plot(focus.center_nm, focus.baseline_db - focus.extinction_db, "o", color=ACCENT, ms=7)
        flag = "   /   review" if focus.flags else ""
        left = _axes(
            fig,
            [0.103, 0.118, 0.355, 0.22],
            f"Line at {focus.center_nm:.4f} nm{flag}",
            "Offset from center (pm)",
            "Normalized power",
        )
        _normalized_fit(left, x, y, focus)
        rect = [0.589, 0.118, 0.354, 0.22]
        if len(lines) == 1:
            right = _axes(fig, rect, "Fit residual", "Offset from center (pm)", "Residual (dB)")
            _residuals(right, x, y, focus)
        else:
            right = _axes(fig, rect, "Loaded Q by resonance", "Wavelength (nm)", "Loaded Q")
            right.plot([r.center_nm for r in lines], [r.loaded_q for r in lines], color=GRID, lw=2)
            for line in lines:
                color = ACCENT if line.flags or line is focus else INK
                right.plot(
                    line.center_nm, line.loaded_q, "x" if line.flags else "o", color=color, ms=7
                )
            right.margins(y=0.18)
    else:
        fig.text(0.103, 0.28, "No isolated resonance fitted", color=INK, weight="bold", size=18)
        fig.text(
            0.103,
            0.233,
            f"Check the sweep and the {report.prominence_db:.3g} dB prominence threshold.",
            color=MUTED,
            size=13,
        )
    fig.text(
        0.053,
        0.018,
        f"{len(report.rejected)} rejected, {len(lines) - len(clean)} flagged.    "
        "Group index assumes consecutive modes of a single family.",
        color=MUTED,
        size=10,
    )
    fig.savefig(path, dpi=144)


def plot_pages(path, x, y, report, synthetic):
    with PdfPages(path) as pdf:
        for number, line in enumerate(report.resonances, start=1):
            label = "Synthetic scan" if synthetic else "Through-port scan"
            fig = _sheet(f"{label}, resonance {number} of {len(report.resonances)}")
            _metrics(
                fig,
                [
                    ("Center", f"{line.center_nm:.5f} nm"),
                    ("Loaded Q", f"{line.loaded_q:,.0f}"),
                    ("Linewidth", f"{line.linewidth_ghz:.3f} GHz"),
                    ("Extinction", f"{line.extinction_db:.2f} dB"),
                ],
            )
            xx, yy, fine = _window(x, y, line)
            ax = _axes(
                fig,
                [0.105, 0.4, 0.838, 0.295],
                "Samples and local fit",
                "Offset from center (pm)",
                "Power (dB)",
            )
            ax.plot(
                (xx - line.center_nm) * 1000,
                yy,
                "o",
                color=INK,
                ms=4,
                mec=PAPER,
                mew=0.45,
                zorder=3,
            )
            ax.plot((fine - line.center_nm) * 1000, line.predict_db(fine), color=ACCENT, lw=2)
            lower = _axes(
                fig,
                [0.105, 0.13, 0.838, 0.15],
                f"All residuals, inlier RMS {line.inlier_rms_db:.4g} dB",
                "Offset from center (pm)",
                "Residual (dB)",
            )
            _residuals(lower, x, y, line)
            flags = ", ".join(line.flags) if line.flags else "No flags"
            fig.text(
                0.055,
                0.024,
                f"{line.excluded} of {line.samples} samples excluded.    {flags}",
                color=ACCENT if line.flags else MUTED,
                size=10,
            )
            pdf.savefig(fig)
