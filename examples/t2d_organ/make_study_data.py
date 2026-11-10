# ruff: noqa: INP001, T201
"""Fill this study folder from the CT dataset and the synthetic T2D and GWAS results.

Run from the repository root (needs examples/data/real/dataset_for_visualization_project):

    uv run python examples/t2d_organ/make_study_data.py

Writes, in the lab's folder layout (all of it git-ignored):

    Volumes/         Female_CT.nii.gz, Male_CT.nii.gz,
                     Female_Organ_Mask.nii.gz, Male_Organ_Mask.nii.gz
    Organwise_Data/  Organ_Mask_Names.txt, Measurements_<Sex>.txt, T2D_<Sex>.txt,
                     T2D_Forest_plot_<id>.png, Manhattan_plot_<id>.png
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1]))
from support.synthetic_gwas import SIGNIFICANCE, synthetic_gwas
from support.synthetic_t2d import MEASURES, MODELS, SEX_COLOURS, synthetic_t2d
from support.t2d_study import IMAGES, place, subjects

STUDY = Path(__file__).parent
DATA = STUDY / "Organwise_Data"
ORGANS = 104  # the first 104 labels of the TotalSegmentator "total" mask
SHOWN_MODEL = "M3"  # the fully adjusted model, shown in the popup rows


def organs(subject: str) -> list[tuple[int, str, dict]]:
    """(label id, organ key, measurements) for the mask's organs, in label order."""
    path = IMAGES / "BOA_segmentations" / subject / "total-measurements.json"
    found = json.loads(path.read_text(encoding="utf-8"))["segmentations"]["total"]
    return [(i, key, m) for i, (key, m) in enumerate(list(found.items())[:ORGANS], 1)]


def name(key: str) -> str:
    return key.replace("_", " ").capitalize()


def write_table(path: Path, header: list[str], rows: list[list[str]]) -> None:
    lines = ["\t".join(header), *("\t".join(r) for r in rows)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("wrote", path.relative_to(STUDY))


def measurements(found: list[tuple[int, str, dict]]) -> list[list[str]]:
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


def t2d_rows(found: list[tuple[int, str, dict]], sex: str) -> list[list[str]]:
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


def main() -> None:
    chosen = subjects()
    found = {sex: organs(subject) for sex, subject in chosen.items()}
    if [k for _, k, _ in found["Female"]] != [k for _, k, _ in found["Male"]]:
        raise SystemExit(
            "The two masks list different organs; the names file must match both."
        )
    for sex, subject in chosen.items():
        place(
            IMAGES / f"{subject}_BL_img_00.nii.gz",
            STUDY / "Volumes" / f"{sex}_CT.nii.gz",
        )
        place(
            IMAGES / "BOA_segmentations" / subject / "total.nii.gz",
            STUDY / "Volumes" / f"{sex}_Organ_Mask.nii.gz",
        )
    DATA.mkdir(exist_ok=True)
    write_table(
        DATA / "Organ_Mask_Names.txt",
        ["id", "name"],
        [[str(label), name(key)] for label, key, _ in found["Female"]],
    )
    # No commas in the header: the table reader tells the delimiter from it.
    t2d_header = ["id"]
    for label in MEASURES.values():
        t2d_header += [f"T2D OR {label} ({SHOWN_MODEL})", f"T2D p {label}"]
    for sex, rows in found.items():
        write_table(
            DATA / f"Measurements_{sex}.txt",
            ["id", "Volume", "Mean HU", "HU range"],
            measurements(rows),
        )
        write_table(DATA / f"T2D_{sex}.txt", t2d_header, t2d_rows(rows, sex))
    for label, key, _ in found["Female"]:
        forest_plot(key, DATA / f"T2D_Forest_plot_{label}.png")
        manhattan_plot(key, DATA / f"Manhattan_plot_{label}.png")
    print(f"wrote {2 * len(found['Female'])} plots to {DATA.relative_to(STUDY)}")


if __name__ == "__main__":
    main()
