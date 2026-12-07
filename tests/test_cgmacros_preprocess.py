"""Leakage and alignment checks for the CGMacros preprocessing pipeline."""

import csv
import io
import json
import statistics
import zipfile
from datetime import datetime, timedelta

from app.deep_learning.preprocess import FEATURES, extract_meals, fit_preprocessor, prepare, split_participants, transform


HEADERS = ["Timestamp", "Libre GL", "Meal Type", "Calories", "Carbs", "Protein", "Fat", "Fiber",
           "Amount Consumed"]


def _row(moment, glucose="100", meal="", carbs="", amount=""):
    return {"Timestamp": moment.isoformat(sep=" "), "Libre GL": str(glucose), "Meal Type": meal,
            "Calories": "400" if meal else "", "Carbs": carbs if meal else "",
            "Protein": "20" if meal else "", "Fat": "10" if meal else "",
            "Fiber": "4" if meal else "", "Amount Consumed": amount}


def _archive(path, subjects):
    with zipfile.ZipFile(path, "w") as archive:
        for person, rows in subjects.items():
            stream = io.StringIO()
            writer = csv.DictWriter(stream, fieldnames=HEADERS)
            writer.writeheader()
            writer.writerows(rows)
            archive.writestr(f"CGMacros/{person}/{person}.csv", stream.getvalue())
    return path


def test_participant_disjoint_fit_and_no_future_feature(tmp_path):
    people = [f"CGMacros-{i:03d}" for i in range(1, 7)]
    allocation = split_participants(people, 42)
    heldout = allocation["test"][0]
    start = datetime(2025, 1, 1, 12)
    subjects = {}
    for person in people:
        carbs = "" if person == heldout else str(20 + int(person[-3:]))
        subjects[person] = [_row(start - timedelta(minutes=15), "100"),
                            _row(start, "250" if person == heldout else "100", "Lunch", carbs, "100"),
                            _row(start + timedelta(minutes=120), "300" if person == heldout else "130")]
    archive = _archive(tmp_path / "source.zip", subjects)
    metadata = prepare(archive, tmp_path / "output")
    assert metadata["meal_count"] == metadata["eligible_count"] == len(people)
    split_sets = [set(metadata["splits"][name]["participants"]) for name in ("train", "validation", "test")]
    assert not (split_sets[0] & split_sets[1] or split_sets[0] & split_sets[2] or split_sets[1] & split_sets[2])
    assert metadata["preprocessor"]["mean"]["glucose_pre_mg_dl"] == 100
    expected = statistics.median(20 + int(person[-3:]) for person in allocation["train"])
    assert metadata["preprocessor"]["imputation_median"]["carbs_g"] == expected
    assert "Amount Consumed" not in FEATURES and "target_glucose_120m_mg_dl" not in FEATURES
    with (tmp_path / "output/test.csv").open(newline="", encoding="utf-8") as stream:
        test_rows = {row["participant_id"]: row for row in csv.DictReader(stream)}
    assert float(test_rows[heldout]["target_glucose_120m_mg_dl"]) == 300
    assert float(test_rows[heldout]["glucose_pre_mg_dl"]) == 0
    assert int(test_rows[heldout]["carbs_g_missing"]) == 1
    expected_scaled = (expected - metadata["preprocessor"]["mean"]["carbs_g"]) / metadata["preprocessor"]["scale"]["carbs_g"]
    assert float(test_rows[heldout]["carbs_g"]) == expected_scaled
    assert json.loads((tmp_path / "output/metadata.json").read_text())["splits"] == metadata["splits"]


def test_meal_overlap_missing_sensor_and_outliers_are_counted(tmp_path):
    t = datetime(2025, 1, 1, 8)
    rows = [_row(t - timedelta(minutes=15), "100"),
            _row(t, "100", "Breakfast", "40"),
            _row(t + timedelta(minutes=60), "120", "Snack", "10"),
            _row(t + timedelta(hours=3, minutes=45), "100"),
            _row(t + timedelta(hours=4), "100", "Lunch", "30"),
            _row(t + timedelta(hours=6), "", "", ""),
            _row(t + timedelta(hours=7, minutes=45), "100"),
            _row(t + timedelta(hours=8), "100", "Dinner", "999"),
            _row(t + timedelta(hours=10), "140")]
    archive = _archive(tmp_path / "source.zip", {"CGMacros-001": rows})
    records, reasons, meals, _ = extract_meals(archive)
    assert meals == 4 and records == []
    assert reasons == {"overlapping_meal_120m": 2, "missing_or_invalid_120m_glucose": 1,
                       "out_of_range_nutrient": 1}


def test_premeal_glucose_never_uses_postmeal_reading(tmp_path):
    t = datetime(2025, 1, 1, 12)
    archive = _archive(tmp_path / "source.zip", {"CGMacros-001": [
        _row(t, "", "Lunch", "35"), _row(t + timedelta(minutes=1), "90"),
        _row(t + timedelta(minutes=120), "140")]})
    records, reasons, _, _ = extract_meals(archive)
    assert records == []
    assert reasons["missing_or_invalid_premeal_glucose"] == 1


def test_target_matches_nearest_valid_reading_within_five_minutes(tmp_path):
    t = datetime(2025, 1, 1, 12)
    archive = _archive(tmp_path / "source.zip", {"CGMacros-001": [
        _row(t - timedelta(minutes=15), "95"), _row(t, "100", "Lunch", "35"),
        _row(t + timedelta(minutes=119), "", ""),
        _row(t + timedelta(minutes=122), "145")]})
    records, reasons, _, _ = extract_meals(archive)
    assert reasons == {}
    assert records[0]["features"]["glucose_pre_mg_dl"] == 95
    assert records[0]["target_glucose_120m_mg_dl"] == 145


def test_transform_uses_training_parameters_only():
    base = {"participant_id": "CGMacros-001", "meal_timestamp": "2025-01-01T12:00:00",
            "meal_type": "lunch", "target_glucose_120m_mg_dl": 130.0,
            "features": {"glucose_pre_mg_dl": 100.0, "calories_kcal": 400.0, "carbs_g": None,
                         "protein_g": 20.0, "fat_g": 10.0, "fiber_g": 4.0}}
    observed = {**base, "features": {**base["features"], "carbs_g": 30.0}}
    parameters = fit_preprocessor([observed])
    transformed = transform(base, parameters)
    assert transformed["carbs_g"] == 0
    assert transformed["carbs_g_missing"] == 1
    assert transformed["meal_lunch"] == 1
    assert transformed["target_glucose_120m_mg_dl"] == 130
