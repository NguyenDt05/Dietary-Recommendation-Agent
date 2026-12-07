"""Train and evaluate M1 on the existing participant-disjoint CGMacros splits."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
from torch import nn

from app.ml.bayes_linear import BayesLinearRegression
from app.ml.features import predictor_prior, predictor_x

from .mlp import DEFAULT_MODEL, GlucoseMLP
from .preprocess import DEFAULT_OUTPUT, FEATURES, NUMERIC_FEATURES


TARGET = "target_glucose_120m_mg_dl"
DEFAULT_EVALUATION = Path(__file__).resolve().parents[3] / "evaluation/mlp_cgmacros.json"


def _read_split(path: Path, participants: list[str], features: list[str]) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        expected = ["participant_id", "meal_timestamp", *features, TARGET]
        if reader.fieldnames != expected:
            raise ValueError(f"Unexpected feature schema in {path}")
        rows = list(reader)
    if not rows or {row["participant_id"] for row in rows} != set(participants):
        raise ValueError(f"Participant allocation mismatch in {path}")
    for row in rows:
        if not all(math.isfinite(float(row[key])) for key in [*features, TARGET]):
            raise ValueError(f"Non-finite value in {path}")
    return rows


def load_splits(directory: Path) -> tuple[dict, dict[str, list[dict]]]:
    metadata = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
    if metadata["features"] != list(FEATURES) or metadata["preprocessor_fitted_on"] != "train":
        raise ValueError("Incompatible preprocessing metadata")
    allocations = [set(metadata["splits"][name]["participants"])
                   for name in ("train", "validation", "test")]
    if any(allocations[i] & allocations[j] for i, j in ((0, 1), (0, 2), (1, 2))):
        raise ValueError("Participant leakage between splits")
    rows = {name: _read_split(directory / f"{name}.csv",
                              metadata["splits"][name]["participants"], metadata["features"])
            for name in ("train", "validation", "test")}
    for name, records in rows.items():
        if len(records) != metadata["splits"][name]["sample_count"]:
            raise ValueError(f"Sample count mismatch in {name}")
    return metadata, rows


def _arrays(rows: list[dict], metadata: dict) -> tuple[torch.Tensor, torch.Tensor, np.ndarray, np.ndarray]:
    x = np.array([[float(row[name]) for name in metadata["features"]] for row in rows], dtype=np.float32)
    y = np.array([float(row[TARGET]) for row in rows], dtype=np.float64)
    p = metadata["preprocessor"]
    gpre = np.array([float(row["glucose_pre_mg_dl"]) * p["scale"]["glucose_pre_mg_dl"]
                     + p["mean"]["glucose_pre_mg_dl"] for row in rows], dtype=np.float64)
    return torch.from_numpy(x), torch.from_numpy((y - gpre).astype(np.float32)), y, gpre


def _metrics(y: np.ndarray, prediction: np.ndarray) -> dict:
    error = prediction - y
    return {"count": len(y), "mae": float(np.mean(np.abs(error))),
            "rmse": float(np.sqrt(np.mean(error ** 2))),
            "bias": float(np.mean(error))}


def _m0_features(rows: list[dict], metadata: dict) -> np.ndarray:
    p = metadata["preprocessor"]
    result = []
    for row in rows:
        raw = {name: float(row[name]) * p["scale"][name] + p["mean"][name]
               for name in NUMERIC_FEATURES}
        meal_type = next(name.removeprefix("meal_") for name in metadata["features"]
                         if name.startswith("meal_") and float(row[name]) == 1)
        # CGMacros does not contain meal GI/GL, medication dose, or a diagnosis label.
        # These unavailable M0 inputs are fixed at zero; prior uses its type2 fallback.
        totals = {"gl": 0.0, "fiber_g": raw["fiber_g"], "protein_g": raw["protein_g"],
                  "fat_g": raw["fat_g"]}
        result.append(predictor_x(totals, meal_type, raw["glucose_pre_mg_dl"], None))
    return np.vstack(result)


def run(directory: Path = DEFAULT_OUTPUT, model_path: Path = DEFAULT_MODEL,
        evaluation_path: Path = DEFAULT_EVALUATION, *, seed: int = 42,
        max_epochs: int = 300, patience: int = 25, dropout: float = 0.15) -> dict:
    if max_epochs < 1 or patience < 1 or not 0 <= dropout < 1:
        raise ValueError("Invalid training configuration")
    metadata, rows = load_splits(Path(directory))
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(1)
    x_train, delta_train, y_train, g_train = _arrays(rows["train"], metadata)
    x_val, _, y_val, g_val = _arrays(rows["validation"], metadata)
    x_test, _, y_test, g_test = _arrays(rows["test"], metadata)
    delta_mean = float((y_train - g_train).mean())
    delta_scale = float((y_train - g_train).std()) or 1.0
    target_train = (delta_train - delta_mean) / delta_scale
    model = GlucoseMLP(len(FEATURES), dropout)
    optimizer = torch.optim.Adam(model.parameters(), lr=0.001)
    criterion = nn.MSELoss()
    generator = torch.Generator().manual_seed(seed)
    best_mae, best_epoch, best_state, stale = math.inf, 0, None, 0
    for epoch in range(1, max_epochs + 1):
        model.train()
        for indices in torch.randperm(len(x_train), generator=generator).split(64):
            optimizer.zero_grad()
            loss = criterion(model(x_train[indices]), target_train[indices])
            loss.backward()
            optimizer.step()
        model.eval()
        with torch.inference_mode():
            val_pred = g_val + delta_mean + delta_scale * model(x_val).numpy()
        val_mae = _metrics(y_val, val_pred)["mae"]
        if val_mae < best_mae - 1e-6:
            best_mae, best_epoch = val_mae, epoch
            best_state = {key: value.detach().cpu().clone() for key, value in model.state_dict().items()}
            stale = 0
        else:
            stale += 1
            if stale >= patience:
                break
    model.load_state_dict(best_state)
    model.eval()
    with torch.inference_mode():
        mlp_prediction = g_test + delta_mean + delta_scale * model(x_test).numpy()
    m0_mu, m0_var, m0_noise = predictor_prior("type2")
    m0 = BayesLinearRegression(m0_mu, m0_var, m0_noise)
    m0_train_x = _m0_features(rows["train"], metadata)
    for x, delta in zip(m0_train_x, y_train - g_train):
        m0.update(x, float(delta))
    m0_prediction = g_test + m0.predict(_m0_features(rows["test"], metadata))[0]
    predictions = {"M1_MLP": mlp_prediction, "M0_available_features": m0_prediction,
                   "premeal_persistence": g_test}
    test_ids = [row["participant_id"] for row in rows["test"]]
    groups = defaultdict(list)
    for index, participant in enumerate(test_ids):
        groups[participant].append(index)
    hashes = {name: hashlib.sha256((directory / f"{name}.csv").read_bytes()).hexdigest()
              for name in rows}
    result = {
        "dataset": "CGMacros v1.0.0", "dataset_doi": "10.13026/3z8q-x658",
        "target": TARGET, "unit": "mg/dL", "seed": seed,
        "splits": {name: metadata["splits"][name] for name in rows}, "split_sha256": hashes,
        "training": {"max_epochs": max_epochs, "epochs_run": epoch, "best_epoch": best_epoch,
                     "patience": patience, "dropout": dropout, "learning_rate": 0.001,
                     "batch_size": 64, "validation_mae": best_mae,
                     "delta_mean": delta_mean, "delta_scale": delta_scale},
        "m0_protocol": "Global M0 posterior trained on the same train meals; type2 prior fallback; unavailable GI/GL and insulin dose fixed to zero. This is a reduced-input M0 comparison, not the full live M0.",
        "baseline_protocol": "Predict 120-minute glucose equal to premeal glucose.",
        "metrics": {name: _metrics(y_test, prediction) for name, prediction in predictions.items()},
        "by_participant": {person: {name: _metrics(y_test[index], prediction[index])
                                     for name, prediction in predictions.items()}
                           for person, index in sorted(groups.items())},
        "limitations": ["CGM values in the source are interpolated to minute intervals.",
                        "Research model; not clinically validated."],
    }
    artifact = {"format_version": 1, "state_dict": best_state, "features": list(FEATURES),
                "preprocessor": metadata["preprocessor"], "delta_mean": delta_mean,
                "delta_scale": delta_scale, "dropout": dropout,
                "metadata": {key: result[key] for key in ("dataset", "dataset_doi", "seed", "splits",
                                                             "split_sha256", "training", "target", "unit")}}
    model_path = Path(model_path)
    evaluation_path = Path(evaluation_path)
    model_path.parent.mkdir(parents=True, exist_ok=True)
    evaluation_path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(artifact, model_path)
    evaluation_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--evaluation", type=Path, default=DEFAULT_EVALUATION)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-epochs", type=int, default=300)
    parser.add_argument("--patience", type=int, default=25)
    args = parser.parse_args()
    result = run(args.data, args.model, args.evaluation, seed=args.seed,
                 max_epochs=args.max_epochs, patience=args.patience)
    print(json.dumps({"training": result["training"], "metrics": result["metrics"]}, indent=2))


if __name__ == "__main__":
    main()
