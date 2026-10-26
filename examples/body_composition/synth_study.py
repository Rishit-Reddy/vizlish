# Copyright (c) Streamlit Inc. (2018-2022) Snowflake Inc. (2022-2026)
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Generate synthetic body-composition measurements for browser testing.

Adapted from the collaborator-provided example. All values and group effects
are invented; this generator does not reproduce or validate research findings.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

# Synthetic cohort proportions supplied with the collaborator example.
STRATA = {
    ("male", True): 3643,
    ("female", True): 2107,
    ("male", False): 41189,
    ("female", False): 46895,
}

AGE_MIN, AGE_MAX = 45, 82

#: Synthetic organ/ tissue parameters. These are not measured research effects.
ORGANS = [
    # name, system, feature, unit, female/male baseline, sd, diabetes effect,
    # per-decade age slope, in raw masks?
    ("liver", "Digestive", "volume", "mL", 1450, 1750, 260, 0.14, -55, True),
    ("pancreas", "Digestive", "volume", "mL", 78, 96, 18, -0.11, -5.5, True),
    ("spleen", "Lymphatic", "volume", "mL", 155, 185, 55, -0.03, -9.0, True),
    ("kidney_left", "Urinary", "volume", "mL", 138, 160, 26, 0.02, -7.5, True),
    ("kidney_right", "Urinary", "volume", "mL", 134, 156, 26, 0.02, -7.5, True),
    ("vat", "Adipose", "volume", "mL", 1900, 3400, 1250, 0.32, 95, True),
    ("sat", "Adipose", "volume", "mL", 7600, 5400, 2600, 0.16, -60, True),
    # Cardiac fat is created BY the refinement step, so it has no raw value.
    ("cardiac_fat", "Adipose", "volume", "mL", 330, 400, 120, 0.22, 42, False),
    (
        "gluteus_maximus_right",
        "Muscle",
        "fat_fraction",
        "%",
        17.5,
        13.0,
        4.2,
        0.13,
        1.5,
        True,
    ),
    (
        "gluteus_maximus_left",
        "Muscle",
        "fat_fraction",
        "%",
        17.6,
        13.1,
        4.2,
        0.13,
        1.5,
        True,
    ),
    ("autochthon_left", "Muscle", "fat_fraction", "%", 12.0, 9.2, 3.4, 0.11, 1.8, True),
]

# Synthetic multipliers and extra noise for the refined measurements.
REFINEMENT = {
    "liver": (0.965, 0.018),
    "pancreas": (0.88, 0.045),
    "spleen": (0.98, 0.015),
    "kidney_left": (0.99, 0.010),
    "kidney_right": (0.99, 0.010),
    "vat": (0.92, 0.035),
    "sat": (0.985, 0.012),
    "gluteus_maximus_right": (1.02, 0.020),
    "gluteus_maximus_left": (1.02, 0.020),
    "autochthon_left": (1.015, 0.020),
}


def synthesise(n_total: int | None = None, seed: int = 20260928) -> pd.DataFrame:
    """Build the per-subject table.

    Parameters
    ----------
    n_total
        Scale the cohort to roughly this many subjects, keeping the example
        stratum proportions. ``None`` uses the full synthetic cohort.
    seed
        Seeds the generator, so a given seed always gives the same cohort.

    """
    if n_total is not None and n_total < 1:
        raise ValueError("n_total must be positive.")
    rng = np.random.default_rng(seed)

    counts = STRATA
    if n_total is not None:
        scale = n_total / sum(STRATA.values())
        counts = {k: max(1, round(v * scale)) for k, v in STRATA.items()}

    sex, diabetes = [], []
    for (this_sex, stratum_diabetes), count in counts.items():
        sex += [this_sex] * count
        diabetes += [stratum_diabetes] * count

    n = len(sex)
    frame = pd.DataFrame(
        {
            "subject_id": [f"sub-{i:06d}" for i in range(1, n + 1)],
            "sex": pd.Categorical(sex, categories=["female", "male"]),
            "diabetes": diabetes,
            # Use a truncated normal to produce an uneven age distribution.
            "age": np.clip(rng.normal(64, 7.5, n).round(), AGE_MIN, AGE_MAX).astype(
                int
            ),
        }
    )

    is_male = (frame["sex"] == "male").to_numpy()
    has_diabetes = frame["diabetes"].to_numpy()
    # Centred so the baselines read as "value at age 65".
    decades_from_65 = (frame["age"].to_numpy() - 65) / 10.0

    for (
        name,
        _system,
        feature,
        _unit,
        female_base,
        male_base,
        sd,
        diabetes_effect,
        age_slope,
        in_raw,
    ) in ORGANS:
        baseline = np.where(is_male, male_base, female_base)
        mean = (
            baseline
            + baseline * diabetes_effect * has_diabetes
            + age_slope * decades_from_65
        )
        truth = rng.normal(mean, sd)
        if feature == "volume":
            truth = np.clip(truth, 1.0, None)
        else:
            truth = np.clip(truth, 0.5, 95.0)

        column = f"{name}_{feature}"

        if in_raw:
            # Raw masks carry more measurement noise than refined ones.
            frame[f"{column}_raw"] = np.round(truth * rng.normal(1.0, 0.030, n), 3)
            factor, extra_noise = REFINEMENT[name]
            refined = truth * factor * rng.normal(1.0, extra_noise, n)
        else:
            # No raw counterpart: the refinement is what creates this label.
            frame[f"{column}_raw"] = np.nan
            refined = truth * rng.normal(1.0, 0.020, n)

        frame[f"{column}_refined"] = np.round(refined, 3)

    return frame


def organ_catalogue() -> pd.DataFrame:
    """One row per measurable structure, for the app's picker."""
    return pd.DataFrame(
        [
            {
                "organ": name,
                "system": system,
                "feature": feature,
                "unit": unit,
                "label": f"{name.replace('_', ' ').title()} {feature.replace('_', ' ')}",
                "in_raw_masks": in_raw,
            }
            for name, system, feature, unit, *_rest, in_raw in [
                (o[0], o[1], o[2], o[3], *o[4:9], o[9]) for o in ORGANS
            ]
        ]
    )


def main() -> None:
    """Write a reproducible synthetic cohort, catalogue, and dataset metadata."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--n", type=int, default=None, help="approximate cohort size")
    parser.add_argument("--seed", type=int, default=20260928)
    parser.add_argument("--out", type=Path, default=Path(__file__).parent / "data")
    args = parser.parse_args()
    if args.n is not None and args.n < 1:
        parser.error("--n must be positive")
    if args.seed < 0:
        parser.error("--seed must be nonnegative")
    frame = synthesise(args.n, args.seed)
    args.out.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(args.out / "subjects.parquet", index=False)
    organ_catalogue().to_csv(args.out / "organs.csv", index=False)
    metadata = {
        "dataset_id": "synthetic-body-composition",
        "dataset_version": f"v1-seed-{args.seed}-n-{len(frame)}",
        "title": "Synthetic body composition",
        "synthetic": True,
    }
    (args.out / "dataset.json").write_text(json.dumps(metadata, indent=2) + "\n")
    print(f"Generated {len(frame):,} synthetic participants in {args.out}")  # noqa: T201


if __name__ == "__main__":
    main()
