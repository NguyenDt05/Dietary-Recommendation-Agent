"""Train three intent classifiers locally with one fixed split and dev-only selection."""

from __future__ import annotations

import argparse
import importlib.metadata
import platform
import shutil
import time
from collections import Counter
from pathlib import Path

import numpy as np
import torch
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, log_loss, precision_recall_fscore_support
from torch import nn

from chatbot_dataset import CATALOG, PARTITIONS, ROOT, WORK, exclusions, jsonl, read, validate, write
from app.catalog import FoodCatalog
from app.chat_language import EDITS, LABELS
from app.chat_nlu import ARTIFACT_VERSION, LocalNLU, encode, sha, tokens, torch_model, vectorize, vectorizers

IDS = np.arange(len(LABELS))
EDIT_IDS = np.array([LABELS.index(x) for x in sorted(EDITS)])
SEEDS = (813, 814, 815)
KINDS = ("logreg", "mlp", "bilstm")


def metrics(y, p):
    predicted = p.argmax(axis=1)
    precision, recall, f1, counts = precision_recall_fscore_support(y, predicted, labels=IDS, zero_division=0)
    return {"accuracy": float(accuracy_score(y, predicted)), "precision_macro": float(precision.mean()),
            "recall_macro": float(recall.mean()), "f1_macro": float(f1.mean()), "loss": float(log_loss(y, p, labels=IDS)),
            "edit_recall": float(recall[EDIT_IDS].mean()), "confusion_matrix": confusion_matrix(y, predicted, labels=IDS).tolist(),
            "per_intent": {label: {"precision": float(precision[i]), "recall": float(recall[i]),
                                   "f1": float(f1[i]), "n": int(counts[i])} for i, label in enumerate(LABELS)}}


def score(m):
    return (m["f1_macro"] * 0.7 + m["edit_recall"] * 0.3, -m["loss"])


def threshold(y, p):
    predicted = p.argmax(axis=1)
    truth_edit = np.isin(y, EDIT_IDS)
    pred_edit = np.isin(predicted, EDIT_IDS)
    trials = []
    for candidate in np.arange(0.20, 0.81, .05):
        accept = p.max(axis=1) >= candidate
        correct = (y == predicted) & accept
        coverage = float(accept.mean())
        wrong_edits = int((accept & pred_edit & (predicted != y)).sum())
        edit_correct = float(correct[truth_edit].mean())
        utility = float(correct.mean()) + .3 * edit_correct - 2 * wrong_edits / len(y)
        trials.append({"threshold": round(float(candidate), 2), "coverage": coverage,
                       "correct_and_accepted": float(correct.mean()), "edit_correct_and_accepted": edit_correct,
                       "wrong_edit_intents": wrong_edits, "utility": utility})
    return max(trials, key=lambda r: (r["utility"], r["threshold"])), trials


def encode_batch(x, idx):
    batch = x[idx]
    if hasattr(batch, "toarray"):
        batch = batch.toarray().astype(np.float32)
    return torch.from_numpy(batch)


def torch_prob(model, x):
    model.eval()
    with torch.inference_mode():
        return torch.cat([model(encode_batch(x, slice(i, i + 96))).softmax(dim=1)
                          for i in range(0, x.shape[0], 96)]).numpy()


def train_torch(kind, config, x, y, devx, devy, seed, epochs):
    torch.manual_seed(seed)
    order = np.random.default_rng(seed)
    model = torch_model(kind, config)
    weights = np.sqrt(len(y) / (len(LABELS) * np.bincount(y, minlength=len(LABELS))))
    loss_fn = nn.CrossEntropyLoss(weight=torch.as_tensor(weights, dtype=torch.float32))
    optim = torch.optim.AdamW(model.parameters(), lr=config["lr"])
    target = torch.from_numpy(y)
    best, history = None, []
    for epoch in range(1, epochs + 1):
        model.train()
        loss_sum = 0.0
        shuffled = order.permutation(len(y))
        for offset in range(0, len(y), 48):
            batch = shuffled[offset:offset + 48]
            optim.zero_grad(set_to_none=True)
            loss = loss_fn(model(encode_batch(x, batch)), target[batch])
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 2.)
            optim.step()
            loss_sum += loss.item() * len(batch)
        current = metrics(devy, torch_prob(model, devx))
        history.append({"epoch": epoch, "train_loss": loss_sum / len(y), "validation_loss": current["loss"],
                        "validation_f1": current["f1_macro"], "validation_edit_recall": current["edit_recall"]})
        if best is None or score(current) > score(best["dev"]):
            best = {"dev": current, "epoch": epoch, "weights": {k: v.detach().clone() for k, v in model.state_dict().items()}}
        elif epoch - best["epoch"] >= 5:
            break
    model.load_state_dict(best["weights"])
    return {**best, "seed": seed, "architecture": config, "history": history,
            "dev_probs": torch_prob(model, devx)}


def summarize_run(run):
    return {key: value for key, value in run.items() if key not in {"weights", "dev_probs"}}


def save_model(root, kind, run, saved_vectorizers, vocab, chosen_threshold):
    folder = root / kind
    folder.mkdir(parents=True, exist_ok=True)
    if kind == "logreg":
        clf = run["weights"]
        np.savez_compressed(folder / "weights.npz", coef=clf.coef_, bias=clf.intercept_)
        files = ["weights.npz"]
    else:
        torch.save(run["weights"], folder / "weights.pt")
        files = ["weights.pt"]
    aux = "vocab.json" if kind == "bilstm" else "tfidf.json"
    write(folder / aux, vocab if kind == "bilstm" else saved_vectorizers)
    files.append(aux)
    write(folder / "config.json", {"version": ARTIFACT_VERSION, "kind": kind, "labels": list(LABELS),
                                   "seed": run["seed"], "architecture": run["architecture"],
                                   "tokenizer": "nfc-lower-word-punctuation-v1" if kind == "bilstm" else "tfidf-word-char-v1",
                                   "threshold": chosen_threshold["threshold"],
                                   "files": {file: sha(folder / file) for file in files}})


def plot(root, reports, runs, deployment):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    for axis, name in zip(axes, ("mlp", "bilstm")):
        history = runs[name]["history"]
        axis.plot([r["epoch"] for r in history], [r["train_loss"] for r in history], label="Train (weighted)")
        axis.plot([r["epoch"] for r in history], [r["validation_loss"] for r in history], label="Validation")
        axis.axvline(runs[name]["epoch"], color="gray", linestyle=":")
        axis.set(title=name.upper(), xlabel="Epoch", ylabel="Cross-entropy")
        axis.legend()
    fig.tight_layout()
    fig.savefig(root / "training_loss.png", dpi=150)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(12, 9))
    mat = np.asarray(reports[deployment]["test"]["confusion_matrix"])
    ax.imshow(mat, cmap="Blues")
    ax.set(xticks=IDS, yticks=IDS, xticklabels=LABELS, yticklabels=LABELS,
           xlabel="Predicted", ylabel="Gold", title=f"{deployment.upper()} - locked classifier test split")
    ax.tick_params(axis="x", labelrotation=65, labelsize=8)
    ax.tick_params(axis="y", labelsize=8)
    for i, j in np.ndindex(mat.shape):
        if mat[i, j]:
            ax.text(j, i, str(mat[i, j]), ha="center", va="center", fontsize=7,
                    color="white" if mat[i, j] > mat.max() / 2 else "black")
    fig.tight_layout()
    fig.savefig(root / "confusion_matrix.png", dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=WORK / "processed")
    parser.add_argument("--output", type=Path, default=ROOT / "models/chatbot")
    parser.add_argument("--epochs", type=int, default=22)
    parser.add_argument("--threads", type=int, default=2)
    args = parser.parse_args()
    torch.set_num_threads(args.threads)
    manifest = read(args.data / "manifest.json")
    data = {}
    for part in PARTITIONS:
        path = args.data / f"{part}.jsonl"
        if sha(path) != manifest["files"][part]:
            raise ValueError(f"Unverified training split: {part}")
        data[part] = jsonl(path)
    validate([r for rows in data.values() for r in rows], FoodCatalog(CATALOG), exclusions(), splits=True)
    if any({r["intent"] for r in rows} != set(LABELS) for rows in data.values()):
        raise ValueError("Each split must cover all 15 classes")
    x = {part: [r["text_vi"] for r in rows] for part, rows in data.items()}
    y = {part: np.asarray([LABELS.index(r["intent"]) for r in rows], dtype=np.int64) for part, rows in data.items()}
    tfidf = vectorizers()
    tf = {"train": vectorize(tfidf, x["train"], fit=True), "dev": vectorize(tfidf, x["dev"])}
    vocab = {"<pad>": 0, "<unk>": 1, **{word: i for i, (word, _) in enumerate(
        Counter(t for text in x["train"] for t in tokens(text)).most_common(12000), 2)}}
    seq = {p: encode(x[p], vocab, 48) for p in ("train", "dev")}
    saved_tf = [{"vocab": {token: int(i) for token, i in v.vocabulary_.items()}, "idf": v.idf_.tolist()}
                for v in tfidf]
    histories, winners, thresholds = {}, {}, {}
    for kind in KINDS:
        tried = []
        if kind == "logreg":
            for c in (.1, 1., 10.):
                clf = LogisticRegression(C=c, max_iter=500, class_weight="balanced", random_state=SEEDS[0])
                clf.fit(tf["train"], y["train"])
                p = clf.predict_proba(tf["dev"])
                tried.append({"architecture": {"C": c}, "seed": SEEDS[0], "weights": clf, "dev_probs": p,
                              "train_log_loss": float(log_loss(y["train"], clf.predict_proba(tf["train"]), labels=IDS)),
                              "dev": metrics(y["dev"], p)})
        else:
            for index, seed in np.ndindex(2, len(SEEDS)):
                config = ({"hidden": (128, 256)[index], "input_size": tf["train"].shape[1], "lr": .001}
                          if kind == "mlp" else {"hidden": (64, 128)[index], "embedding": (100, 200)[index],
                                                 "vocab_size": len(vocab), "length": 48, "lr": .002})
                features = tf if kind == "mlp" else seq
                tried.append(train_torch(kind, config, features["train"], y["train"], features["dev"], y["dev"],
                                         SEEDS[seed], args.epochs))
                print(kind, config["hidden"], SEEDS[seed], tried[-1]["epoch"], round(tried[-1]["dev"]["f1_macro"], 4), flush=True)
        # Pick hyperparameters on mean dev utility across seeds, then checkpoint on dev.
        groups = {}
        for run in tried:
            groups.setdefault(tuple(run["architecture"].items()), []).append(run)
        configs = max(groups.values(), key=lambda runs: np.asarray([score(r["dev"]) for r in runs]).mean(axis=0).tolist())
        winners[kind] = max(configs, key=lambda r: score(r["dev"]))
        histories[kind] = [summarize_run(r) for r in tried]
        thresholds[kind], trials = threshold(y["dev"], winners[kind]["dev_probs"])
        thresholds[kind] = {**thresholds[kind], "trials": trials}
        save_model(args.output, kind, winners[kind], saved_tf, vocab, thresholds[kind])
    deployed = max(KINDS, key=lambda kind: score(winners[kind]["dev"]))
    write(args.output / "deployment.json", {"model": deployed,
          "config_sha256": sha(args.output / deployed / "config.json"),
          "dataset_manifest_sha256": sha(args.data / "manifest.json"),
          "selection": "0.70 validation macro F1 + 0.30 validation macro recall on edits; tie: validation log loss"})
    reports = {}
    for kind in KINDS:
        nlu = LocalNLU(args.output, kind)
        predictions = np.vstack([nlu.probabilities(x["test"][i:i + 96]) for i in range(0, len(x["test"]), 96)])
        perf = metrics(y["test"], predictions)
        slices = {}
        for name, predicate in {
            "accented_or_original": lambda r: not r.get("parent_id"),
            "accent_variants": lambda r: bool(r.get("parent_id")),
            "public": lambda r: r["origin"] != "project_synthetic",
            "synthetic": lambda r: r["origin"] == "project_synthetic",
            "amount": lambda r: any(c.isdecimal() for c in r["text_vi"]),
        }.items():
            ix = [i for i, r in enumerate(data["test"]) if predicate(r)]
            if ix:
                slices[name] = {"n": len(ix), "accuracy": float(accuracy_score(y["test"][ix], predictions[ix].argmax(axis=1))),
                                "macro_f1_supported": float(f1_score(y["test"][ix], predictions[ix].argmax(axis=1),
                                                                    average="macro", labels=np.unique(y["test"][ix]), zero_division=0))}
        nlu.predict(x["test"][0])
        timings = []
        for i in range(96):
            start = time.perf_counter_ns()
            nlu.predict(x["test"][i % len(x["test"])])
            timings.append((time.perf_counter_ns() - start) / 1e6)
        reports[kind] = {"validation": winners[kind]["dev"], "test": perf, "test_slices": slices,
                         "threshold": thresholds[kind], "test_coverage": float((predictions.max(axis=1) >= nlu.threshold).mean()),
                         "seed": winners[kind]["seed"], "architecture": winners[kind]["architecture"],
                         "bytes": sum(p.stat().st_size for p in (args.output / kind).iterdir() if p.is_file()),
                         "p50_ms": float(np.median(timings)), "p95_ms": float(np.percentile(timings, 95))}
    write(args.output / "metrics.json", {"models": reports, "labels": list(LABELS), "platform": platform.platform(),
                                        "threads": args.threads, "deployed": deployed, "seeds": SEEDS,
                                        "libraries": {name: importlib.metadata.version(name) for name in ("torch", "numpy", "scikit-learn")},
                                        "dataset_manifest_sha256": sha(args.data / "manifest.json")})
    write(args.output / "training_logs.json", histories)
    shutil.copyfile(args.data / "manifest.json", args.output / "dataset_manifest.json")
    plot(args.output, reports, winners, deployed)
    print(f"Selected on validation: {deployed}")


if __name__ == "__main__":
    main()
