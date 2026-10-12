# ruff: noqa: INP001
"""Browse the 10-subject CT dataset: pick an organ, hover for details, see its analysis.

Needs the dataset extracted to data/real/ (see app.py for setup).
    uv run vizlish run examples/cornerstone/real_data.py --global.developmentMode false

Per-organ measurements are real (from each subject's total-measurements.json).
The GWAS shown for each organ is MADE UP, generated from the organ name, and is
labelled synthetic wherever it appears.
"""

import json
import sys
import zlib
from pathlib import Path

import numpy as np
import pandas as pd
import vizlish as vz

sys.path.insert(0, str(Path(__file__).parent))
from viewer import serve_data, volume_viewer

ROOT = Path(__file__).parent / "data" / "real" / "dataset_for_visualization_project"
URL = f"http://localhost:{serve_data()}/real/dataset_for_visualization_project/images"
MASKS = {
    "None": None,
    "mask_00 (unknown, to check)": "{id}_BL_mask_00.nii.gz",
    "total (104 organs)": "BOA_segmentations/{id}/total.nii.gz",
    "tissues (7)": "BOA_segmentations/{id}/tissues.nii.gz",
    "body regions": "BOA_segmentations/{id}/body-regions.nii.gz",
}
ALL_ORGANS = "All organs"
SIGNIFICANCE = 7.3  # -log10(5e-8)
CHROMOSOME_MB = np.array(
    [
        248,
        242,
        198,
        190,
        181,
        171,
        159,
        145,
        138,
        134,
        135,
        133,
        114,
        107,
        102,
        90,
        83,
        80,
        59,
        64,
        47,
        51,
    ]
)


def synthetic_gwas(organ: str) -> dict:
    """Made-up Manhattan data for one organ, the same every run."""
    rng = np.random.default_rng(zlib.crc32(organ.encode()))
    n = 160
    chrom = rng.choice(22, size=n, p=CHROMOSOME_MB / CHROMOSOME_MB.sum())
    position = rng.random(n)
    height = rng.exponential(0.45, n)  # -log10 p: mostly noise
    for _ in range(rng.integers(0, 4)):  # zero to three planted peaks
        idx = rng.choice(n, size=rng.integers(4, 9), replace=False)
        centre = rng.random()
        chrom[idx] = rng.integers(0, 22)
        position[idx] = np.clip(centre + rng.normal(0, 0.01, len(idx)), 0, 1)
        height[idx] = rng.uniform(6, 13) * rng.uniform(0.4, 1, len(idx))
    order = np.argsort(-height)[:5]
    hits = [
        [
            f"syn_{chrom[i] + 1}_{int(position[i] * CHROMOSOME_MB[chrom[i]] * 1e6)}",
            f"chr{chrom[i] + 1}",
            f"{10 ** -height[i]:.1e}",
            f"{rng.normal(0, 0.05):+.2f}",
        ]
        for i in order
    ]
    significant = int((height > SIGNIFICANCE).sum())
    return {
        "note": f"SYNTHETIC GWAS (made up): {significant} point(s) past p < 5e-8",
        "points": [
            [int(c), round(float(p), 3), round(float(h), 2)]
            for c, p, h in zip(chrom, position, height, strict=True)
        ],
        "hits": hits,
    }


@vz.cache_data
def organ_details(subject_id: str) -> dict[int, dict]:
    """Label value -> name, this subject's measurements, and the synthetic GWAS.

    Label i is the i-th organ in the subject's total-measurements.json; checked
    against the label volumes for two subjects (all 104 match).
    """
    path = (
        ROOT / "images" / "BOA_segmentations" / subject_id / "total-measurements.json"
    )
    organs = json.loads(path.read_text())["segmentations"]["total"]
    details = {}
    for label, (key, m) in enumerate(list(organs.items())[:104], 1):
        if m.get("present"):
            measured = [
                ["Volume", f"{m['volume_ml']:,.0f} mL"],
                ["Mean HU", f"{m['mean_hu']:.0f}"],
                ["HU range", f"{m['min_hu']:.0f} to {m['max_hu']:.0f}"],
            ]
        else:
            measured = [["Present", "not in this scan"]]
        details[label] = {
            "name": key.replace("_", " ").capitalize(),
            "measured": measured,
            "gwas": synthetic_gwas(key),
        }
    return details


def manhattan_spec(points: list[list[float]]) -> dict:
    """Vega-Lite Manhattan plot with the genome-wide line."""
    values = [
        {"x": chrom + position, "y": height, "chr": int(chrom) % 2}
        for chrom, position, height in points
    ]
    return {
        "height": 220,
        "layer": [
            {
                "data": {"values": values},
                "mark": {"type": "circle", "size": 28},
                "encoding": {
                    "x": {
                        "field": "x",
                        "type": "quantitative",
                        "title": "Chromosome",
                        "axis": {
                            "values": list(range(0, 23, 2)),
                            "labelExpr": "datum.value + 1",
                        },
                        "scale": {"domain": [0, 22]},
                    },
                    "y": {"field": "y", "type": "quantitative", "title": "-log10 p"},
                    "color": {"field": "chr", "type": "nominal", "legend": None},
                },
            },
            {
                "data": {"values": [{"y": SIGNIFICANCE}]},
                "mark": {"type": "rule", "strokeDash": [4, 4], "color": "#d9534f"},
                "encoding": {"y": {"field": "y", "type": "quantitative"}},
            },
        ],
    }


subjects = ROOT.joinpath("Subjects.txt").read_text().split()
vz.title("CT volume viewer (de-identified sample)")
left, right = vz.columns(2)
ids, names = sorted(subjects), list(MASKS)
# ?subject=<id>&mask=<n> preselects, so a view can be opened by URL.
start_subject = ids.index(vz.query_params.get("subject", ids[0]))
start_mask = int(vz.query_params.get("mask", 0))
subject = left.selectbox(
    "Subject", ids, index=start_subject, key=f"subject-{start_subject}"
)
mask = right.selectbox(
    "Segmentation", names, index=start_mask, key=f"mask-{start_mask}"
)
template = MASKS[mask]
has_organs = bool(template and "total" in template)
details = organ_details(subject) if has_organs else {}
label_by_name = {d["name"]: label for label, d in details.items()}


def select_clicked_organ() -> None:
    """Make a click in the image the selected organ (runs before the rerun)."""
    click = vz.session_state["ct"].get("click")
    label = click.get("label") if click else None
    if label in details:
        vz.session_state["organ"] = details[label]["name"]


view, side = vz.columns([3, 2])
with side:
    organ = vz.selectbox(
        "Organ",
        [ALL_ORGANS, *sorted(label_by_name)],
        key="organ",
        disabled=not has_organs,
    )
selected = label_by_name.get(organ)

with view:
    volume_viewer(
        f"{URL}/{subject}_BL_img_00.nii.gz",
        f"{URL}/{template.format(id=subject)}" if template else None,
        labels={label: d["name"] for label, d in details.items()} or None,
        window=(-160, 240),  # soft-tissue CT window in HU
        selected=selected,
        organs=details or None,
        on_click=select_clicked_organ,
        key="ct",
    )

with side:
    if not has_organs:
        vz.info("Choose the 104-organ segmentation to pick an organ.")
    elif selected is None:
        vz.info(
            "Pick an organ here, or click one in the image. Hover any organ for its details."
        )
    else:
        info = details[selected]
        vz.subheader(info["name"])
        vz.caption("Measured in this subject")
        vz.dataframe(
            pd.DataFrame(info["measured"], columns=["Measure", "Value"]),
            hide_index=True,
            width="stretch",
        )
        vz.caption(info["gwas"]["note"])
        vz.vega_lite_chart(manhattan_spec(info["gwas"]["points"]), width="stretch")
        vz.dataframe(
            pd.DataFrame(info["gwas"]["hits"], columns=["SNP", "Chr", "p", "Beta"]),
            hide_index=True,
            width="stretch",
        )
