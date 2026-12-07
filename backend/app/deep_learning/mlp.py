"""Research-only M1 inference using the CGMacros training preprocessor."""

from __future__ import annotations

from pathlib import Path

import torch
from torch import nn

from .preprocess import FEATURES, NUMERIC_FEATURES, transform_input


DEFAULT_MODEL = Path(__file__).resolve().parents[3] / "models/mlp.pt"


class GlucoseMLP(nn.Module):
    def __init__(self, input_dim: int = len(FEATURES), dropout: float = 0.15):
        super().__init__()
        self.network = nn.Sequential(
            nn.Linear(input_dim, 64), nn.ReLU(), nn.Dropout(dropout),
            nn.Linear(64, 32), nn.ReLU(), nn.Dropout(dropout),
            nn.Linear(32, 1),
        )

    def forward(self, features: torch.Tensor) -> torch.Tensor:
        return self.network(features).squeeze(-1)


class MLPInference:
    def __init__(self, path: Path = DEFAULT_MODEL):
        artifact = torch.load(path, map_location="cpu", weights_only=True)
        if artifact["format_version"] != 1 or artifact["features"] != list(FEATURES):
            raise ValueError("Incompatible M1 feature schema")
        self.features = artifact["features"]
        self.preprocessor = artifact["preprocessor"]
        self.delta_mean = artifact["delta_mean"]
        self.delta_scale = artifact["delta_scale"]
        self.metadata = artifact["metadata"]
        self.model = GlucoseMLP(len(self.features), artifact["dropout"])
        self.model.load_state_dict(artifact["state_dict"])
        self.model.eval()

    # MLP xử lý đầu vào và chạy PyTorch
    def predict(self, *, glucose_pre_mg_dl: float, meal_type: str,
                calories_kcal: float | None = None, carbs_g: float | None = None,
                protein_g: float | None = None, fat_g: float | None = None,
                fiber_g: float | None = None) -> float:
        raw = dict(zip(NUMERIC_FEATURES, (glucose_pre_mg_dl, calories_kcal, carbs_g,
                                           protein_g, fat_g, fiber_g)))
        values = transform_input(raw, meal_type, self.preprocessor)
        x = torch.tensor([[values[name] for name in self.features]], dtype=torch.float32)
        with torch.inference_mode():
            standardized_delta = self.model(x).item()
        return float(glucose_pre_mg_dl + self.delta_mean + self.delta_scale * standardized_delta)


class DeepLearningPredictor(MLPInference):
    """Production-facing M1 predictor; one instance is built at service startup."""
