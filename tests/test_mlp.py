"""M1 architecture, participant isolation, and raw-meal inference checks."""

import json
import hashlib

import pytest
import torch

from app.deep_learning.mlp import GlucoseMLP, MLPInference
from app.deep_learning.preprocess import DEFAULT_OUTPUT, FEATURES, fit_preprocessor, transform_input
from app.deep_learning.train_mlp import load_splits


def test_mlp_architecture_and_shape():
    model = GlucoseMLP()
    layers = list(model.network)
    assert [layer.out_features for layer in layers if isinstance(layer, torch.nn.Linear)] == [64, 32, 1]
    assert sum(isinstance(layer, torch.nn.ReLU) for layer in layers) == 2
    assert sum(isinstance(layer, torch.nn.Dropout) for layer in layers) == 2
    assert model(torch.zeros(3, len(FEATURES))).shape == (3,)


def test_trained_artifact_matches_training_preprocessing_and_splits():
    predictor = MLPInference()
    metadata = json.loads((DEFAULT_OUTPUT / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["preprocessor_fitted_on"] == "train"
    assert predictor.features == metadata["features"]
    assert predictor.preprocessor == metadata["preprocessor"]
    assert predictor.metadata["splits"] == metadata["splits"]
    for split, digest in predictor.metadata["split_sha256"].items():
        assert hashlib.sha256((DEFAULT_OUTPUT / f"{split}.csv").read_bytes()).hexdigest() == digest


def test_inference_reuses_training_scaler_and_missing_flags(tmp_path):
    raw = {"glucose_pre_mg_dl": 100.0, "calories_kcal": 400.0, "carbs_g": 40.0,
           "protein_g": 20.0, "fat_g": 10.0, "fiber_g": 4.0}
    params = fit_preprocessor([{"features": raw}])
    model = GlucoseMLP()
    for parameter in model.parameters():
        torch.nn.init.zeros_(parameter)
    with torch.no_grad():
        model.network[0].weight[0, FEATURES.index("carbs_g_missing")] = 1
        model.network[0].weight[0, FEATURES.index("meal_lunch")] = 2
        model.network[3].weight[0, 0] = 1
        model.network[6].weight[0, 0] = 1
    path = tmp_path / "mlp.pt"
    torch.save({"format_version": 1, "state_dict": model.state_dict(), "features": list(FEATURES),
                "preprocessor": params, "delta_mean": 12.0, "delta_scale": 20.0,
                "dropout": 0.15, "metadata": {"seed": 42}}, path)
    predictor = MLPInference(path)
    assert predictor.predict(glucose_pre_mg_dl=100, meal_type="lunch", calories_kcal=400,
                             carbs_g=None, protein_g=20, fat_g=10, fiber_g=4) == pytest.approx(172)
    transformed = transform_input({**raw, "carbs_g": None}, "lunch", params)
    assert transformed["carbs_g_missing"] == 1
    assert transformed["meal_lunch"] == 1
    assert transformed["carbs_g"] == 0
    with pytest.raises(ValueError):
        predictor.predict(glucose_pre_mg_dl=100, meal_type="unknown")
    with pytest.raises(ValueError):
        predictor.predict(glucose_pre_mg_dl=100, meal_type="lunch", carbs_g=600)


def test_load_splits_rejects_participant_leakage(tmp_path):
    splits = {name: {"participants": [person], "sample_count": 1}
              for name, person in (("train", "p1"), ("validation", "p2"), ("test", "p1"))}
    metadata = {"features": list(FEATURES), "preprocessor_fitted_on": "train", "splits": splits}
    (tmp_path / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
    with pytest.raises(ValueError, match="Participant leakage"):
        load_splits(tmp_path)
