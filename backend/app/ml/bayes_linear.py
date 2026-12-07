"""Hồi quy tuyến tính Bayes với nhiễu đã biết.

Dùng chung cho:
- M0: dự báo mức tăng đường huyết sau ăn (cập nhật dần theo từng bữa của người dùng);
- mô hình mức hài lòng trong Thompson Sampling (bandit).

Prior:      w ~ N(mu0, diag(var0))
Likelihood: y = x·w + e,  e ~ N(0, noise_sd²)
Posterior lưu dạng (precision, b) với precision = Λ0 + XᵀX/σ², b = Λ0·mu0 + Xᵀy/σ².
"""

from __future__ import annotations

import numpy as np


class BayesLinearRegression:
    def __init__(self, mu0: np.ndarray, var0: np.ndarray, noise_sd: float):
        mu0 = np.asarray(mu0, dtype=float)
        var0 = np.asarray(var0, dtype=float)
        if mu0.shape != var0.shape:
            raise ValueError("mu0 và var0 phải cùng kích thước")
        self.dim = mu0.shape[0]
        self.noise_var = float(noise_sd) ** 2
        self.precision = np.diag(1.0 / var0)
        self.b = self.precision @ mu0
        self.n_obs = 0
        self._cache: tuple[np.ndarray, np.ndarray] | None = None

    # ------------------------------------------------------------ posterior
    def _posterior(self) -> tuple[np.ndarray, np.ndarray]:
        if self._cache is None:
            cov = np.linalg.inv(self.precision)
            cov = (cov + cov.T) / 2.0
            mean = cov @ self.b
            self._cache = (mean, cov)
        return self._cache

    @property
    def mean(self) -> np.ndarray:
        return self._posterior()[0]

    @property
    def cov(self) -> np.ndarray:
        return self._posterior()[1]

    # ------------------------------------------------------------ dự báo
    def predict(self, X: np.ndarray, include_noise: bool = True) -> tuple[np.ndarray, np.ndarray]:
        """Trả về (trung bình, độ lệch chuẩn) của phân phối dự báo cho từng hàng của X."""
        X = np.atleast_2d(np.asarray(X, dtype=float))
        mean, cov = self._posterior()
        mu = X @ mean
        var = np.einsum("ij,jk,ik->i", X, cov, X)
        if include_noise:
            var = var + self.noise_var
        return mu, np.sqrt(np.maximum(var, 1e-12))

    def sample_weights(self, rng: np.random.Generator, scale: float = 1.0) -> np.ndarray:
        """Lấy mẫu trọng số từ posterior. `scale` < 1 thu hẹp biên độ khám phá."""
        mean, cov = self._posterior()
        try:
            chol = np.linalg.cholesky(cov + 1e-10 * np.eye(self.dim))
        except np.linalg.LinAlgError:
            return mean.copy()
        return mean + scale * (chol @ rng.standard_normal(self.dim))

    # ------------------------------------------------------------ cập nhật
    def update(self, x: np.ndarray, y: float) -> None:
        x = np.asarray(x, dtype=float).reshape(-1)
        self.precision = self.precision + np.outer(x, x) / self.noise_var
        self.b = self.b + x * float(y) / self.noise_var
        self.n_obs += 1
        self._cache = None

    # ------------------------------------------------------------ lưu / nạp
    def to_state(self) -> dict:
        return {
            "dim": self.dim,
            "noise_var": self.noise_var,
            "precision": self.precision.tolist(),
            "b": self.b.tolist(),
            "n_obs": self.n_obs,
        }

    @classmethod
    def from_state(cls, state: dict) -> "BayesLinearRegression":
        obj = cls.__new__(cls)
        obj.dim = int(state["dim"])
        obj.noise_var = float(state["noise_var"])
        obj.precision = np.asarray(state["precision"], dtype=float)
        obj.b = np.asarray(state["b"], dtype=float)
        obj.n_obs = int(state.get("n_obs", 0))
        obj._cache = None
        return obj
