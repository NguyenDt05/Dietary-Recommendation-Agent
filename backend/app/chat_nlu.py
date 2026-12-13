"""Load and run the selected intent classifier from verified local files."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import numpy as np

from .catalog import normalize
from .chat_language import LABELS

ARTIFACT_VERSION = 1
VECTOR_CONFIGS = (
    {"analyzer": "char", "ngram_range": (2, 5), "max_features": 6000, "sublinear_tf": True},
    {"analyzer": "word", "ngram_range": (1, 2), "max_features": 2000, "sublinear_tf": True,
     "token_pattern": r"(?u)\b\w+\b"},
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tokens(text):
    return re.findall(r"\w+|[^\w\s]", normalize(text))


def encode(texts, vocab, length):
    out = np.zeros((len(texts), length), dtype=np.int64)
    for i, text in enumerate(texts):
        row = [vocab.get(token, 1) for token in tokens(text)[:length]] or [1]
        out[i, :len(row)] = row
    return out


def vectorizers(saved=None):
    from sklearn.feature_extraction.text import TfidfVectorizer

    if saved is None:
        return [TfidfVectorizer(**args) for args in VECTOR_CONFIGS]
    result = []
    for args, data in zip(VECTOR_CONFIGS, saved, strict=True):
        vec = TfidfVectorizer(**args, vocabulary=data["vocab"])
        vec.idf_ = np.asarray(data["idf"], dtype=np.float64)
        result.append(vec)
    return result


def vectorize(vectorizer_list, texts, fit=False):
    from scipy.sparse import hstack

    return hstack([v.fit_transform(texts) if fit else v.transform(texts) for v in vectorizer_list],
                  format="csr")


def torch_model(kind, config):
    import torch
    from torch import nn

    if kind == "mlp":
        return nn.Sequential(nn.Linear(config["input_size"], config["hidden"]), nn.ReLU(), nn.Dropout(0.2),
                             nn.Linear(config["hidden"], len(LABELS)))
    if kind != "bilstm":
        raise ValueError("Unsupported torch classifier")

    class BiLSTM(nn.Module):
        def __init__(self):
            super().__init__()
            self.embedding = nn.Embedding(config["vocab_size"], config["embedding"], padding_idx=0)
            self.lstm = nn.LSTM(config["embedding"], config["hidden"], batch_first=True, bidirectional=True)
            self.head = nn.Sequential(nn.Dropout(0.2), nn.Linear(2 * config["hidden"], len(LABELS)))

        def forward(self, ids):
            lengths = (ids != 0).sum(-1).clamp(min=1).cpu()
            packed = nn.utils.rnn.pack_padded_sequence(self.embedding(ids), lengths, batch_first=True,
                                                      enforce_sorted=False)
            _, (state, _) = self.lstm(packed)
            return self.head(torch.cat((state[-2], state[-1]), dim=1))

    return BiLSTM()


class LocalNLU:
    def __init__(self, directory: Path, kind: str | None = None):
        if kind is None:
            selected = json.loads((directory / "deployment.json").read_text(encoding="utf-8"))
            kind = selected["model"]
            if kind not in {"logreg", "mlp", "bilstm"}:
                raise ValueError("Invalid deployment model")
            if sha(directory / kind / "config.json") != selected["config_sha256"]:
                raise ValueError("Deployment model config checksum mismatch")
        folder = directory / kind
        self.config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
        if self.config["version"] != ARTIFACT_VERSION or self.config["labels"] != list(LABELS):
            raise ValueError("Incompatible NLU version or label map")
        for file, digest in self.config["files"].items():
            if sha(folder / file) != digest:
                raise ValueError(f"Artifact checksum mismatch: {file}")
        self.kind = kind
        self.threshold = self.config["threshold"]
        if kind == "bilstm":
            self.vocab = json.loads((folder / "vocab.json").read_text(encoding="utf-8"))
        else:
            saved = json.loads((folder / "tfidf.json").read_text(encoding="utf-8"))
            self.vectorizers = vectorizers(saved)
        if kind == "logreg":
            with np.load(folder / "weights.npz", allow_pickle=False) as weights:
                self.coef, self.bias = weights["coef"], weights["bias"]
        else:
            import torch

            # Small CPU batches benefit from a limited thread count in the API process.
            torch.set_num_threads(min(torch.get_num_threads(), 2))
            self.model = torch_model(kind, self.config["architecture"])
            self.model.load_state_dict(torch.load(folder / "weights.pt", map_location="cpu", weights_only=True))
            self.model.eval()

    def probabilities(self, texts):
        texts = [normalize(text) for text in texts]
        if self.kind == "bilstm":
            x = encode(texts, self.vocab, self.config["architecture"]["length"])
        else:
            x = vectorize(self.vectorizers, texts)
        if self.kind == "logreg":
            logits = x @ self.coef.T + self.bias
            exp = np.exp(logits - logits.max(axis=1, keepdims=True))
            return exp / exp.sum(axis=1, keepdims=True)
        import torch

        if self.kind == "mlp":
            x = x.toarray().astype(np.float32)
        with torch.inference_mode():
            return self.model(torch.from_numpy(x)).softmax(dim=1).numpy()

    def predict(self, text):
        probabilities = self.probabilities([text])[0]
        index = int(probabilities.argmax())
        confidence = float(probabilities[index])
        return LABELS[index], confidence, confidence >= self.threshold
