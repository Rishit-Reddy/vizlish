#!/usr/bin/env python3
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

"""Synthesise a UK-Biobank-shaped body-composition cohort.

Stands in for the data behind "Large scale body composition quantification for
diabetes association studies with AI-based MR image segmentation" (Chou,
Ofverstedt, Lundstrom, Kullberg). No MR images - only the imaging-derived
phenotypes the poster actually plots.

The numbers are invented. Effect directions follow the published literature
(fatty liver and visceral fat up in type 2 diabetes, pancreas volume down,
muscle fat fraction up with age) so the charts show something a researcher
would recognise, but nothing here is a measurement.

    python synth_study.py                     # 93,834 subjects -> parquet
    python synth_study.py --n 5000 --csv      # smaller, as CSV
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

# The poster's four strata. Totals 93,834 of the stated 95k cohort.
STRATA = {
    ("male", True): 3643,
    ("female", True): 2107,
    ("male", False): 41189,
    ("female", False): 46895,
}

AGE_MIN, AGE_MAX = 45, 82

# 99% CI, so the aggregate matches the poster's stated interval. Hardcoded
# rather than pulling in scipy for one constant.
Z_99 = 2.5758293035489004

#: The organs plotted on the poster, plus enough others that a picker is
#: worth having. The real VIBESegmentator labels 71 structures.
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

#: How the refinement step shifts each measurement, as a multiplier and an
#: extra noise term. The poster's point is that raw masks were "observed to
#: have suboptimal quality and required refinement", with the
#: intestine-inner-fat correction pulling volumes down most in the abdomen.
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
        Scale the cohort to roughly this many subjects, keeping the poster's
        stratum proportions. ``None`` uses the poster's own counts.
    seed
        Seeds the generator, so a given seed always gives the same cohort.

    """
    rng = np.random.default_rng(seed)

    counts = STRATA
    if n_total is not None:
        scale = n_total / sum(STRATA.values())
        counts = {k: max(1, round(v * scale)) for k, v in STRATA.items()}

    sex, diabetes = [], []
    for (this_sex, has_diabetes), count in counts.items():
        sex += [this_sex] * count
        diabetes += [has_diabetes] * count

    n = len(sex)
    frame = pd.DataFrame(
        {
            "subject_id": [f"sub-{i:06d}" for i in range(1, n + 1)],
            "sex": pd.Categorical(sex, categories=["female", "male"]),
            "diabetes": diabetes,
            # UK Biobank imaging visits skew older; a truncated normal is a
            # closer shape than a flat draw across the range.
            "age": np.clip(rng.normal(64, 7.5, n).round(), AGE_MIN, AGE_MAX).astype(
                int
            ),
        }
    )

    is_male = (frame["sex"] == "male").to_numpy()
    diabetes_flags = frame["diabetes"].to_numpy()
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
            + baseline * diabetes_effect * diabetes_flags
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


def aggregate(
    frame: pd.DataFrame, column: str, bin_years: int = 3, min_count: int = 2
) -> pd.DataFrame:
    """Mean and 99% CI per age bin, split by sex and diabetes status.

    Mirrors the poster: "Organ features are averaged over 3 years and
    displayed with 99% confidence interval".

    Parameters
    ----------
    min_count
        Drop age bins holding fewer subjects than this. A bin of one has no
        spread, so its interval is undefined; plotting it would show a point
        with no band and imply an estimate the data cannot support. Raise it
        above 2 to hold sparse bins to a stricter standard.

    """
    binned = frame.assign(
        age_bin=(frame["age"] // bin_years) * bin_years,
        stratum=np.where(frame["diabetes"], "diabetic ", "non-diabetic ")
        + frame["sex"].astype(str),
    )
    grouped = (
        binned.groupby(["age_bin", "stratum", "sex", "diabetes"], observed=True)[column]
        .agg(["mean", "std", "count"])
        .reset_index()
        .dropna(subset=["mean"])
    )
    grouped = grouped[grouped["count"] >= min_count]
    standard_error = grouped["std"] / np.sqrt(grouped["count"])
    grouped["ci_low"] = grouped["mean"] - Z_99 * standard_error
    grouped["ci_high"] = grouped["mean"] + Z_99 * standard_error
    return grouped


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--n", type=int, default=None, help="scale the cohort to about N subjects"
    )
    parser.add_argument("--seed", type=int, default=20260928)
    parser.add_argument(
        "--csv", action="store_true", help="write CSV instead of parquet"
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).parent / "data",
        help="output directory",
    )
    args = parser.parse_args()

    frame = synthesise(args.n, args.seed)
    catalogue = organ_catalogue()
    args.out.mkdir(parents=True, exist_ok=True)

    if args.csv:
        subjects_path = args.out / "subjects.csv"
        frame.to_csv(subjects_path, index=False)
    else:
        subjects_path = args.out / "subjects.parquet"
        frame.to_parquet(subjects_path, index=False)
    catalogue.to_csv(args.out / "organs.csv", index=False)

    size_mb = subjects_path.stat().st_size / 1e6
    sys.stdout.write(f"{len(frame):,} subjects -> {subjects_path} ({size_mb:.1f} MB)\n")
    sys.stdout.write(f"{len(catalogue)} structures -> {args.out / 'organs.csv'}\n\n")
    sys.stdout.write(
        frame.groupby(["sex", "diabetes"], observed=True).size().rename("n").to_string()
        + "\n\n"
    )
    check = aggregate(frame, "liver_volume_refined")
    sys.stdout.write("liver_volume_refined, first age bins:\n")
    sys.stdout.write(check.head(4).to_string(index=False) + "\n")


if __name__ == "__main__":
    main()
