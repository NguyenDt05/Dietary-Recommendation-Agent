"""Prepare participant-disjoint CGMacros meal records for 120-minute glucose prediction.

The input is the original PhysioNet ZIP. No model is trained here.
"""

from __future__ import annotations

import argparse
import bisect
import csv
import io
import json
import math
import random
import re
import statistics
import zipfile
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path


DEFAULT_ZIP = Path(__file__).resolve().parents[2] / "data/datasets/cgmacros/raw/CGMacros_dateshifted365.zip"
DEFAULT_OUTPUT = Path(__file__).resolve().parents[2] / "data/datasets/cgmacros/processed/glucose_120m"
PREMEAL_LAG_MINUTES = 15
NUTRIENTS = ("Calories", "Carbs", "Protein", "Fat", "Fiber")
LIMITS = {"Calories": 3000.0, "Carbs": 500.0, "Protein": 500.0, "Fat": 500.0, "Fiber": 100.0}
NUMERIC_FEATURES = ("glucose_pre_mg_dl", "calories_kcal", "carbs_g", "protein_g", "fat_g", "fiber_g")
MISSING_FEATURES = tuple(f"{name}_missing" for name in NUMERIC_FEATURES[1:])
MEAL_FEATURES = tuple(f"meal_{name}" for name in ("breakfast", "lunch", "dinner", "snack"))
FEATURES = NUMERIC_FEATURES + MISSING_FEATURES + MEAL_FEATURES
REQUIRED_COLUMNS = {"Timestamp", "Libre GL", "Meal Type", *NUTRIENTS}
PARTICIPANT_CSV = re.compile(r"^CGMacros/(CGMacros-\d{3})/\1\.csv$")


def _number(value: str | None) -> float | None:
    if value is None or not value.strip():
        return None
    try:
        result = float(value)
    except ValueError:
        return None
    return result if math.isfinite(result) else None


def _meal_type(value: str) -> str | None:
    name = value.strip().lower()
    if name in {"snack", "snacks", "snack 1"}:
        return "snack"
    return name if name in {"breakfast", "lunch", "dinner"} else None


def _nearest_glucose(times: list[datetime], glucose: list[float | None], moment: datetime,
                     *, before_only: bool) -> float | None:
    lower = bisect.bisect_left(times, moment - timedelta(minutes=5))
    upper = bisect.bisect_right(times, moment if before_only else moment + timedelta(minutes=5))
    valid = [(abs((times[i] - moment).total_seconds()), i) for i in range(lower, upper)
             if glucose[i] is not None]
    if not valid:
        return None
    _, i = min(valid)
    return glucose[i]


def extract_meals(archive: Path) -> tuple[list[dict], Counter, int, list[str]]:
    """Read only participant CSVs; return eligible meals and rejection counts."""
    records: list[dict] = []
    reasons: Counter = Counter()
    meal_count = 0
    participants: list[str] = []
    with zipfile.ZipFile(archive) as source:
        files = sorted((match.group(1), name) for name in source.namelist()
                       if (match := PARTICIPANT_CSV.fullmatch(name)))
        if not files:
            raise ValueError("No CGMacros participant CSV files found in ZIP")
        for participant, name in files:
            participants.append(participant)
            with source.open(name) as raw:
                reader = csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig", newline=""))
                headers = {column.strip() for column in (reader.fieldnames or [])}
                missing = REQUIRED_COLUMNS - headers
                if missing:
                    raise ValueError(f"{name}: missing columns {sorted(missing)}")
                rows = [{key.strip(): (value or "").strip() for key, value in row.items() if key}
                        for row in reader]
            timestamps: list[datetime] = []
            glucose: list[float | None] = []
            for row in rows:
                try:
                    timestamp = datetime.fromisoformat(row["Timestamp"])
                except ValueError as exc:
                    raise ValueError(f"{name}: invalid Timestamp {row['Timestamp']!r}") from exc
                timestamps.append(timestamp)
                value = _number(row["Libre GL"])
                glucose.append(value if value is not None and 40 <= value <= 400 else None)
            if timestamps != sorted(set(timestamps)):
                raise ValueError(f"{name}: timestamps must be unique and ascending")
            meal_indices = [i for i, row in enumerate(rows) if row["Meal Type"]]
            meal_count += len(meal_indices)
            for offset, index in enumerate(meal_indices):
                start = timestamps[index]
                if (offset > 0 and start - timestamps[meal_indices[offset - 1]] < timedelta(minutes=120)) or (
                    offset + 1 < len(meal_indices) and
                    timestamps[meal_indices[offset + 1]] - start < timedelta(minutes=120)
                ):
                    reasons["overlapping_meal_120m"] += 1
                    continue
                meal = _meal_type(rows[index]["Meal Type"])
                if meal is None:
                    reasons["unknown_meal_type"] += 1
                    continue
                # Source values are minute-level interpolations of CGM readings. A
                # 15-minute lag limits use of interpolation spanning meal onset.
                before = _nearest_glucose(timestamps, glucose,
                                          start - timedelta(minutes=PREMEAL_LAG_MINUTES), before_only=True)
                if before is None:
                    reasons["missing_or_invalid_premeal_glucose"] += 1
                    continue
                after = _nearest_glucose(timestamps, glucose, start + timedelta(minutes=120), before_only=False)
                if after is None:
                    reasons["missing_or_invalid_120m_glucose"] += 1
                    continue
                nutrient_values = {key: _number(rows[index][key]) for key in NUTRIENTS}
                if any(rows[index][key] and nutrient_values[key] is None for key in NUTRIENTS):
                    reasons["invalid_nutrient"] += 1
                    continue
                if any(value is not None and not 0 <= value <= LIMITS[key]
                       for key, value in nutrient_values.items()):
                    reasons["out_of_range_nutrient"] += 1
                    continue
                feature_values = {"glucose_pre_mg_dl": before}
                feature_values.update({feature: nutrient_values[column] for feature, column in
                                       zip(NUMERIC_FEATURES[1:], NUTRIENTS)})
                records.append({"participant_id": participant, "meal_timestamp": start.isoformat(),
                                "meal_type": meal, "target_glucose_120m_mg_dl": after,
                                "features": feature_values})
    return records, reasons, meal_count, participants


def split_participants(participants: list[str], seed: int = 42) -> dict[str, list[str]]:
    """A fixed seed controls only participant allocation, never meal allocation."""
    ids = sorted(set(participants))
    if len(ids) < 3:
        raise ValueError("At least three participants are required for train/validation/test")
    random.Random(seed).shuffle(ids)
    n_train = max(1, int(len(ids) * 0.7))
    n_validation = max(1, int(len(ids) * 0.15))
    return {"train": sorted(ids[:n_train]), "validation": sorted(ids[n_train:n_train + n_validation]),
            "test": sorted(ids[n_train + n_validation:])}


def fit_preprocessor(train: list[dict]) -> dict:
    """Fit imputation medians and scaling statistics exclusively on training meals."""
    if not train:
        raise ValueError("No eligible training meals")
    medians = {}
    for feature in NUMERIC_FEATURES[1:]:
        observed = [row["features"][feature] for row in train if row["features"][feature] is not None]
        if not observed:
            raise ValueError(f"Training set has no observed values for {feature}")
        medians[feature] = statistics.median(observed)
    means, scales = {}, {}
    for feature in NUMERIC_FEATURES:
        values = [row["features"][feature] if row["features"][feature] is not None else medians[feature]
                  for row in train]
        means[feature] = statistics.fmean(values)
        scales[feature] = statistics.pstdev(values) or 1.0
    return {"imputation_median": medians, "mean": means, "scale": scales}


def transform(row: dict, parameters: dict) -> dict:
    values = {"participant_id": row["participant_id"], "meal_timestamp": row["meal_timestamp"],
              "target_glucose_120m_mg_dl": row["target_glucose_120m_mg_dl"]}
    values.update(transform_input(row["features"], row["meal_type"], parameters))
    return values


def transform_input(features: dict, meal_type: str, parameters: dict) -> dict:
    """Apply training-only preprocessing to one meal available at prediction time."""
    if meal_type not in {"breakfast", "lunch", "dinner", "snack"}:
        raise ValueError(f"Unknown meal type: {meal_type!r}")
    values = {}
    for feature in NUMERIC_FEATURES:
        original = features[feature]
        if original is not None and (not isinstance(original, (int, float)) or not math.isfinite(original)):
            raise ValueError(f"Invalid {feature}")
        if feature == "glucose_pre_mg_dl" and (original is None or not 40 <= original <= 400):
            raise ValueError("glucose_pre_mg_dl must be within 40–400 mg/dL")
        if feature != "glucose_pre_mg_dl" and original is not None:
            nutrient = NUTRIENTS[NUMERIC_FEATURES.index(feature) - 1]
            if not 0 <= original <= LIMITS[nutrient]:
                raise ValueError(f"Out-of-range {feature}")
        filled = original if original is not None else parameters["imputation_median"][feature]
        values[feature] = (filled - parameters["mean"][feature]) / parameters["scale"][feature]
    for feature, missing_name in zip(NUMERIC_FEATURES[1:], MISSING_FEATURES):
        values[missing_name] = int(features[feature] is None)
    for feature in MEAL_FEATURES:
        values[feature] = int(meal_type == feature.removeprefix("meal_"))
    return values


def prepare(archive: Path = DEFAULT_ZIP, output: Path = DEFAULT_OUTPUT, seed: int = 42) -> dict:
    records, reasons, meal_count, participants = extract_meals(Path(archive))
    groups = split_participants(participants, seed)
    assignments = {person: name for name, people in groups.items() for person in people}
    split_rows = {name: [row for row in records if assignments[row["participant_id"]] == name]
                  for name in groups}
    if any(not rows for rows in split_rows.values()):
        raise ValueError("Every split must contain at least one eligible meal")
    parameters = fit_preprocessor(split_rows["train"])
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    for name, rows in split_rows.items():
        with (output / f"{name}.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=["participant_id", "meal_timestamp", *FEATURES,
                                                       "target_glucose_120m_mg_dl"])
            writer.writeheader()
            writer.writerows(transform(row, parameters) for row in rows)
    metadata = {"source": str(Path(archive).resolve()), "seed": seed,
                "target": "Libre GL at meal start + 120 minutes (mg/dL)",
                "target_column": "target_glucose_120m_mg_dl", "features": list(FEATURES),
                "feature_timing": "Meal log and premeal CGM only; no postmeal inputs",
                "sensor": "Libre GL", "glucose_window_minutes": 5,
                "premeal_lag_minutes": PREMEAL_LAG_MINUTES, "meal_exclusion_minutes": 120,
                "meal_count": meal_count, "eligible_count": len(records),
                "excluded_count": meal_count - len(records), "exclusion_reasons": dict(sorted(reasons.items())),
                "splits": {name: {"participants": people, "participant_count": len(people),
                                   "sample_count": len(split_rows[name])} for name, people in groups.items()},
                "preprocessor_fitted_on": "train", "preprocessor": parameters,
                "notes": ["Source CGM is already interpolated to one-minute intervals; long interpolation gaps cannot be ruled out.",
                          "Amount Consumed and postmeal activity are excluded because unavailable at prediction time.",
                          "Research use only; not clinically validated."]}
    (output / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=DEFAULT_ZIP)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    metadata = prepare(args.archive, args.output, args.seed)
    print(json.dumps({key: metadata[key] for key in
                      ("meal_count", "eligible_count", "excluded_count", "exclusion_reasons", "splits")},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
