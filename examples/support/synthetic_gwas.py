# ruff: noqa: INP001
"""Made-up GWAS results for the demo page, and the Manhattan plot that draws them.

Nothing here is a real result. The numbers are generated from the organ name, so
they are the same every run, and the demo labels them synthetic wherever they
appear. Replace this with real per-organ results when they exist.
"""

import zlib

import numpy as np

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


def hover_blocks(gwas: dict) -> list[dict]:
    """The hover popup for one organ's made-up GWAS: a note, the plot, the top two hits."""
    return [
        {"type": "text", "text": gwas["note"], "tone": "note"},
        {
            "type": "scatter",
            # x is the position along the genome, the group alternates per chromosome.
            "points": [
                [chrom + position, height, chrom]
                for chrom, position, height in gwas["points"]
            ],
            "x_range": [0, 22],
            "y_range": [0, 12],
            "threshold": SIGNIFICANCE,
        },
        *({"type": "text", "text": " · ".join(hit)} for hit in gwas["hits"][:2]),
    ]
