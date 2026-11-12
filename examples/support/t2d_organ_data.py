# ruff: noqa: INP001, T201
"""Per-organ files for the T2D study folders: organ masks, names, tables and plots.

Used by ``examples/t2d_organ/make_study_data.py`` and
``examples/t2d_voxel/make_study_data.py``. Writes, inside a study folder:

    Volumes/         Female_Organ_Mask.nii.gz, Male_Organ_Mask.nii.gz
    Organwise_Data/  Organ_Mask_Names.txt, Measurements_<Sex>.txt, T2D_<Sex>.txt,
                     T2D_results.txt, Age_curves.txt,
                     T2D_Forest_plot_<id>.png, Manhattan_plot_<id>.png
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from support.synthetic_gwas import SIGNIFICANCE, synthetic_gwas
from support.synthetic_t2d import (
    MEASURES,
    MODELS,
    SEX_COLOURS,
    synthetic_age_curves,
    synthetic_t2d,
)
from support.t2d_study import IMAGES, place

if TYPE_CHECKING:
    from pathlib import Path

ORGANS = 104  # the first 104 labels of the TotalSegmentator "total" mask
SHOWN_MODEL = "M3"  # the fully adjusted model, shown in the results table

Organ = tuple[int, str, dict]  # label id, organ key, measurements


def organs(subject: str) -> list[Organ]:
    """(label id, organ key, measurements) for the mask's organs, in label order."""
    path = IMAGES / "BOA_segmentations" / subject / "total-measurements.json"
    found = json.loads(path.read_text(encoding="utf-8"))["segmentations"]["total"]
    return [(i, key, m) for i, (key, m) in enumerate(list(found.items())[:ORGANS], 1)]


def name(key: str) -> str:
    return key.replace("_", " ").capitalize()


def write_table(path: Path, header: list[str], rows: list[list[str]]) -> None:
    lines = ["\t".join(header), *("\t".join(r) for r in rows)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("wrote", path)


def measurements(found: list[Organ]) -> list[list[str]]:
    rows = []
    for label, _, m in found:
        if m.get("present"):
            rows.append(
                [
                    str(label),
                    f"{m['volume_ml']:,.0f} mL",
                    f"{m['mean_hu']:.0f}",
                    f"{m['min_hu']:.0f} to {m['max_hu']:.0f}",
                ]
            )
        else:
            rows.append([str(label), "not in this scan", "", ""])
    return rows


def t2d_rows(found: list[Organ], sex: str) -> list[list[str]]:
    """One row per organ: the fully adjusted odds ratio and p for each measure."""
    rows = []
    for label, key, _ in found:
        by_measure = {
            r["measure"]: r
            for r in synthetic_t2d(key)
            if r["sex"] == sex.lower() and r["model"] == SHOWN_MODEL
        }
        row = [str(label)]
        for measure in MEASURES:
            r = by_measure[measure]
            row += [
                f"{r['odds_ratio']:.2f} ({r['ci_low']:.2f} to {r['ci_high']:.2f})",
                f"{r['p']:.1e}",
            ]
        rows.append(row)
    return rows


def long_results(found: list[Organ]) -> list[list[str]]:
    """Every synthetic odds ratio, one row per organ, sex, model and measure."""
    return [
        [
            str(label),
            name(key),
            r["sex"].capitalize(),  # "Male", like the file names a sex facet fills
            r["model"],
            r["measure"],
            f"{r['odds_ratio']:.4f}",
            f"{r['ci_low']:.4f}",
            f"{r['ci_high']:.4f}",
            f"{r['p']:.3g}",
        ]
        for label, key, _ in found
        for r in synthetic_t2d(key)
    ]


def age_curves(found: dict[str, list[Organ]]) -> list[list[str]]:
    """Synthetic mean volume by age per group, around each subject's own volume.

    Organs missing from a scan have no volume to start from, so they get no curve.
    """
    rows = []
    for sex, organs_found in found.items():
        for label, key, m in organs_found:
            if not m.get("present"):
                continue
            rows.extend(
                [
                    str(label),
                    r["sex"].capitalize(),
                    r["group"],
                    str(r["age"]),
                    f"{r['mean_volume_ml']:.1f}",
                    f"{r['ci_low']:.1f}",
                    f"{r['ci_high']:.1f}",
                ]
                for r in synthetic_age_curves(key, sex.lower(), m["volume_ml"])
            )
    return rows


def forest_plot(key: str, path: Path) -> None:
    """Odds ratios with 95% CI per model and measure, female and male side by side."""
    rows = synthetic_t2d(key)
    fig, axes = plt.subplots(1, len(MEASURES), figsize=(5.2, 2.3), sharey=True)
    for ax, (measure, label) in zip(axes, MEASURES.items(), strict=True):
        for offset, sex in ((-0.15, "female"), (0.15, "male")):
            picked = [r for r in rows if r["measure"] == measure and r["sex"] == sex]
            y = np.arange(len(picked)) + offset
            ors = [r["odds_ratio"] for r in picked]
            low = [r["odds_ratio"] - r["ci_low"] for r in picked]
            high = [r["ci_high"] - r["odds_ratio"] for r in picked]
            ax.errorbar(
                ors,
                y,
                xerr=[low, high],
                fmt="o",
                ms=3,
                color=SEX_COLOURS[sex],
                label=sex,
            )
        ax.axvline(1.0, color="#888888", ls="--", lw=0.8)
        ax.set_xscale("log")
        # Plain tick labels: matplotlib's log labels read badly at this size.
        low, high = ax.get_xlim()
        ax.minorticks_off()
        ticks = [
            t for t in (0.5, 0.7, 0.8, 0.9, 1, 1.1, 1.25, 1.5, 2, 3) if low <= t <= high
        ]
        ax.set_xticks(ticks, [f"{t:g}" for t in ticks])
        ax.set_title(label, fontsize=8)
        ax.tick_params(labelsize=7)
    axes[0].set_yticks(range(len(MODELS)), list(MODELS))
    axes[0].invert_yaxis()
    axes[0].legend(fontsize=6, loc="lower left", frameon=False)
    fig.supxlabel("Odds ratio for T2D (log scale)", fontsize=7)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def manhattan_plot(key: str, path: Path) -> None:
    points = np.array(synthetic_gwas(key)["points"], dtype=float)
    chrom, position, height = points.T
    fig, ax = plt.subplots(figsize=(5.2, 1.9))
    colours = np.where(chrom % 2 == 0, "#3b5fc0", "#9aa9d6")
    ax.scatter(chrom + position, height, s=5, c=colours)
    ax.axhline(SIGNIFICANCE, color="#d1495b", ls="--", lw=0.8)
    ax.set_xlim(0, 22)
    ax.set_xticks(np.arange(22) + 0.5, [str(c) if c % 2 else "" for c in range(1, 23)])
    ax.set_xlabel("Chromosome", fontsize=7)
    ax.set_ylabel("-log10 p", fontsize=7)
    ax.tick_params(labelsize=6)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def write_organ_data(study: Path, chosen: dict[str, str]) -> None:
    """Place both subjects' organ masks in ``study`` and write the per-organ files.

    ``chosen`` is ``{"Female": id, "Male": id}``. Both masks must number the organs
    the same way, since one names file serves both.
    """
    found = {sex: organs(subject) for sex, subject in chosen.items()}
    keys = {sex: [k for _, k, _ in rows] for sex, rows in found.items()}
    if keys["Female"] != keys["Male"]:
        raise SystemExit(
            "The two masks list different organs; the names file must match both."
        )
    for sex, subject in chosen.items():
        place(
            IMAGES / "BOA_segmentations" / subject / "total.nii.gz",
            study / "Volumes" / f"{sex}_Organ_Mask.nii.gz",
        )
    data = study / "Organwise_Data"
    data.mkdir(exist_ok=True)
    write_table(
        data / "Organ_Mask_Names.txt",
        ["id", "name"],
        [[str(label), name(key)] for label, key, _ in found["Female"]],
    )
    # No commas in the header: the table reader tells the delimiter from it.
    t2d_header = ["id"]
    for label in MEASURES.values():
        t2d_header += [f"T2D OR {label} ({SHOWN_MODEL})", f"T2D p {label}"]
    for sex, rows in found.items():
        write_table(
            data / f"Measurements_{sex}.txt",
            ["id", "Volume", "Mean HU", "HU range"],
            measurements(rows),
        )
        write_table(data / f"T2D_{sex}.txt", t2d_header, t2d_rows(rows, sex))
    # Long tables for the forest and line views: `where` picks sex, model and measure.
    write_table(
        data / "T2D_results.txt",
        [
            "id",
            "name",
            "sex",
            "model",
            "measure",
            "odds_ratio",
            "ci_low",
            "ci_high",
            "p",
        ],
        long_results(found["Female"]),
    )
    write_table(
        data / "Age_curves.txt",
        ["id", "sex", "group", "age", "mean_volume_ml", "ci_low", "ci_high"],
        age_curves(found),
    )
    for label, key, _ in found["Female"]:
        forest_plot(key, data / f"T2D_Forest_plot_{label}.png")
        manhattan_plot(key, data / f"Manhattan_plot_{label}.png")
    print(f"wrote {2 * len(found['Female'])} plots to {data}")
