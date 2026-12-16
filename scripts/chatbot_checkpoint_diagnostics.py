"""Measure split coverage and checkpoint behavior without refitting any model."""

from __future__ import annotations

from collections import Counter

import numpy as np
from scipy.spatial.distance import jensenshannon
from sklearn.metrics import accuracy_score, confusion_matrix, log_loss

from chatbot_dataset import FINAL, PARTITIONS, ROOT, WORK, jsonl, read, sha, write
from app.chat_language import LABELS
from app.chat_nlu import LocalNLU, tokens, vectorize

MODEL_DIR = ROOT / "models/chatbot"
CLASSES = list(range(len(LABELS)))


def coverage(documents, vocabulary):
    parts = [len(row) for row in documents]
    misses = [sum(feature not in vocabulary for feature in row) for row in documents]
    return {"oov": sum(misses), "features": sum(parts), "any_oov": sum(m > 0 for m in misses),
            "no_known_feature": sum(m == n for m, n in zip(misses, parts, strict=True)),
            "documents": len(parts)}


def distributions(data):
    result = {}
    for part, rows in data.items():
        intent = Counter(r["intent"] for r in rows)
        result[part] = {"rows": len(rows), "originals": sum(not r.get("parent_id") for r in rows),
                        "variants": sum(bool(r.get("parent_id")) for r in rows),
                        "groups": len({r["group_id"] for r in rows}), "intent": dict(intent),
                        "source": dict(Counter(r["source"]["dataset"] for r in rows)),
                        "groups_per_intent": {label: len({r["group_id"] for r in rows if r["intent"] == label})
                                              for label in LABELS}}
    distances = {}
    for a, b in (("train", "dev"), ("train", "test"), ("dev", "test")):
        values = {}
        for field in ("intent", "source"):
            p, q = result[a][field], result[b][field]
            keys = sorted(set(p) | set(q))
            values[field] = float(jensenshannon([p.get(k, 0) for k in keys], [q.get(k, 0) for k in keys],
                                               base=2))
        distances[f"{a}-{b}"] = values
    return result, distances


def main():
    manifest = read(MODEL_DIR / "dataset_manifest.json")
    metrics = read(MODEL_DIR / "metrics.json")["models"]
    logs = read(MODEL_DIR / "training_logs.json")
    data = {}
    for part in PARTITIONS:
        path = WORK / "processed" / f"{part}.jsonl"
        if sha(path) != manifest["files"][part]:
            raise ValueError(f"Split hash differs: {part}")
        data[part] = jsonl(path)
    splits, distances = distributions(data)
    models = {}
    for kind, historical in metrics.items():
        model = LocalNLU(MODEL_DIR, kind)
        measurements = {}
        for part, rows in data.items():
            texts = [r["text_vi"] for r in rows]
            gold = np.asarray([LABELS.index(r["intent"]) for r in rows])
            probabilities = np.vstack([model.probabilities(texts[i:i + 96]) for i in range(0, len(texts), 96)])
            predicted = probabilities.argmax(axis=1)
            matrix = confusion_matrix(gold, predicted, labels=CLASSES)
            if part != "train":
                archived = historical["validation" if part == "dev" else "test"]["confusion_matrix"]
                if matrix.tolist() != archived:
                    raise ValueError(f"Confusion matrix does not reproduce: {kind} {part}")
            slices = {}
            for name, choose in {
                "originals": lambda r: not r.get("parent_id"), "variants": lambda r: bool(r.get("parent_id")),
                "numeric": lambda r: any(c.isdecimal() for c in r["text_vi"]),
                "project": lambda r: r["origin"] == "project_synthetic",
                "public": lambda r: r["origin"] != "project_synthetic",
            }.items():
                mask = np.asarray([choose(row) for row in rows])
                slices[name] = {"n": int(mask.sum()), "correct": int((gold[mask] == predicted[mask]).sum())}
            if kind == "bilstm":
                length = model.config["architecture"]["length"]
                tokenized = [tokens(text) for text in texts]
                oov = {"tokens": coverage([row[:length] for row in tokenized], model.vocab),
                       "truncated": sum(len(row) > length for row in tokenized)}
            else:
                oov = {name: coverage([vec.build_analyzer()(t) for t in texts], vec.vocabulary_)
                       for name, vec in zip(("char_ngrams", "word_ngrams"), model.vectorizers, strict=True)}
                oov["all_zero_vectors"] = int((vectorize(model.vectorizers, texts).getnnz(axis=1) == 0).sum())
            errors = {label: {"errors": int(matrix[i].sum() - matrix[i, i]), "n": int(matrix[i].sum()),
                              "destinations": sorted(
                                  [[LABELS[j], int(matrix[i, j])] for j in CLASSES if j != i and matrix[i, j]],
                                  key=lambda x: (-x[1], x[0]))}
                      for i, label in enumerate(LABELS)}
            measurements[part] = {"log_loss": float(log_loss(gold, probabilities, labels=CLASSES)),
                                  "accuracy": float(accuracy_score(gold, predicted)), "coverage": oov,
                                  "slices": slices, "errors": errors}
        winner = next(row for row in logs[kind] if row["seed"] == historical["seed"]
                      and row["architecture"] == historical["architecture"])
        models[kind] = {"splits": measurements, "winner_training_log": winner,
                        "runs": [{k: row[k] for k in ("architecture", "seed")} |
                                 {"dev_f1": row["dev"]["f1_macro"], "dev_edit_recall": row["dev"]["edit_recall"]}
                                 for row in logs[kind]]}
    write(FINAL / "checkpoint_diagnostics.json", {"models": models, "data": splits, "js_distance_base2": distances,
                                                  "dataset_manifest_sha256": sha(MODEL_DIR / "dataset_manifest.json"),
                                                  "historical_metrics_sha256": sha(MODEL_DIR / "metrics.json")})
    print("All six validation/test confusion matrices reproduced")


if __name__ == "__main__":
    main()
