"""Build a versioned Vietnamese intent dataset from verified public sources."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
import tarfile
import time
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.catalog import FoodCatalog, normalize, strip_accents
from app.chat_language import AMOUNT, EDITS, LABELS, folded, mentions, resolve_amount

HERE = Path(__file__).parent
WORK = ROOT / "backend/data/datasets/chatbot"
CATALOG = ROOT / "backend/data/foods.json"
FINAL = ROOT / "evaluation/chatbot"
RAG = ROOT / "evaluation/project_completion"
PARTITIONS = ("train", "dev", "test")
MASSIVE_LABELS = {"general_greet": "GREETING", **dict.fromkeys(
    ("alarm_query", "alarm_remove", "alarm_set", "weather_query"), "OUT_OF_SCOPE")}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write(path, value, lines=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = ("\n".join(json.dumps(r, ensure_ascii=False, sort_keys=True) for r in value)
               if lines else json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True))
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes((payload + "\n").encode("utf-8"))
    tmp.replace(path)


def fingerprint(text):
    return hashlib.sha256(" ".join(re.findall(r"\w+", folded(text))).encode()).hexdigest()


def lock_final():
    path = FINAL / "final_lock.json"
    if path.exists():
        raise ValueError("Final evaluation is already locked")
    gold = FINAL / "final_dialogues.json"
    turns = [turn for scenario in read(gold)["scenarios"] for turn in scenario["turns"]]
    write(path, {"sha256": sha(gold), "locked_at_utc": datetime.now(timezone.utc).isoformat(),
                 "fingerprints": sorted({fingerprint(t["message"]) for t in turns}), "turns": len(turns)})


def exclusions():
    lock = read(FINAL / "final_lock.json")
    rag = read(RAG / "benchmark_lock.json")
    deny = set(lock["fingerprints"])
    for name in ("rag_questions.jsonl",):
        path = RAG / name
        if sha(path) != rag["snapshot"]["inputs"][name]:
            raise ValueError(f"Historical benchmark input has changed: {name}")
        deny.update(fingerprint(r["question"]) for r in jsonl(path))
    draft = ROOT / "RAG_50_questions_draft.jsonl"
    if sha(draft) != rag["snapshot"]["source_inputs"][draft.name]:
        raise ValueError("Historical RAG draft has changed")
    deny.update(fingerprint(r["question"]) for r in jsonl(draft))
    return deny


def verified(path, source):
    return path.is_file() and path.stat().st_size == source["size"] and sha(path) == source["sha256"]


def download(sources, work):
    log = {}
    for name in ("taskmaster", "massive"):
        source = sources[name]
        dest = work / "raw" / source["file"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        cached = verified(dest, source)
        if not cached:
            tmp = dest.with_suffix(".part")
            for attempt in range(3):
                try:
                    with urlopen(source["url"], timeout=45) as response, tmp.open("wb") as out:
                        if response.url.split(":")[0] != "https" or "text/html" in response.headers.get("Content-Type", ""):
                            raise ValueError("Unexpected download response")
                        for chunk in iter(lambda: response.read(1024 * 1024), b""):
                            out.write(chunk)
                            if out.tell() > source["size"]:
                                raise ValueError("Download exceeds declared size")
                    if not verified(tmp, source):
                        raise ValueError("Source checksum or size mismatch")
                    tmp.replace(dest)
                    break
                except (OSError, ValueError) as exc:
                    tmp.unlink(missing_ok=True)
                    if attempt == 2:
                        write(work / "download.json", {**log, name: {"status": "failed", "error": str(exc)}})
                        raise
                    time.sleep(attempt + 1)
        log[name] = {**source, "status": "verified", "from_cache": cached}
    write(work / "download.json", log)


def load_sources(sources, work):
    for name in ("taskmaster", "massive"):
        if not verified(work / "raw" / sources[name]["file"], sources[name]):
            raise ValueError(f"Run download first to verify {name}")
    task = read(work / "raw" / sources["taskmaster"]["file"])
    source = sources["massive"]
    with tarfile.open(work / "raw" / source["file"], "r:gz") as archive:
        stream = archive.extractfile(source["member"])
        massive = [json.loads(line) for line in stream]
    if any(row["locale"] != "vi-VN" for row in massive):
        raise ValueError("Unexpected MASSIVE locale")
    return task, massive


def inventory(task, massive):
    return {
        "taskmaster": {"dialogues": len(task), "speakers": Counter(turn["speaker"] for d in task for turn in d["utterances"])},
        "massive": {"locale": "vi-VN", "rows": len(massive), "partitions": Counter(r["partition"] for r in massive),
                    "labels": Counter(r["intent"] for r in massive)},
    }


def record(source, key, group, text, original, intent, origin, transforms, **extra):
    return {
        "sample_id": f"{source['dataset']}:{source['revision']}:{key}", "group_id": group,
        "source": source, "text_original": original, "text_vi": normalize(text), "intent": intent,
        "origin": origin, "transforms": transforms, "review": "automatic",
        "history": [], "slots": [], "expected_action": "read_only", **extra,
    }


def massive_records(rows, source, seed):
    pools = defaultdict(list)
    for row in rows:
        if row["intent"] in MASSIVE_LABELS and not re.search(r"https?://|@|\d{7,}", row["utt"]):
            pools[row["partition"], row["intent"]].append(row)
    for (partition, label), items in sorted(pools.items()):
        random.Random(f"{seed}:{partition}:{label}").shuffle(items)
        limit = 60 if label == "general_greet" else {"train": 26, "dev": 8, "test": 8}[partition]
        for row in items[:limit]:
            key = "vi-VN:" + row["id"]
            meta = {**source, "dataset": "massive", "record_id": key, "upstream_split": partition,
                    "source_intent": label}
            yield record(meta, key, key, row["utt"], row["utt"], MASSIVE_LABELS[label],
                         "public_original", ["relabel"], upstream_split=partition)


# Exclude ordering logistics and constrain the source speech act. Context is used in selection,
# stays traceable by ID, and is not a feature in classifier training.
TASK_PATTERNS = [
    ("MEAL_RECOMMENDATION", r"\b(what|which)\b.{0,35}\b(recommend|suggest)\b"),
    ("FOOD_ADDITION", r"^(?:and |also |actually |yes[, ]+)?(?:can (?:i|you)|could (?:i|you)|let(?:'s| us)|i(?:'d| would) like to|please)?\s*add\b"),
    ("FOOD_SUBSTITUTION", r"\b(instead of|replace|substitute)\b"),
    ("CONFIRM_MEAL", r"^(?:yes[, ]+)?that(?:'s| is) (?:right|correct|everything|all)[.! ]*$"),
]
LOGISTICS = re.compile(r"\b(deliver\w*|pickup|pick up|address|payment|credit card|phone|dollars?|topping|coupon)\b")


def food_annotations(turn):
    return sorted({s["text"] for s in turn.get("segments", []) if any(
        a["name"] == "food_order.name.item" for a in s.get("annotations", []))})


def task_candidates(dialogues):
    candidates = []
    for d in dialogues:
        history = []
        for turn in d["utterances"]:
            q = normalize(turn["text"]).replace("’", "'")
            if turn["speaker"] == "USER" and not LOGISTICS.search(q) and not re.search(r"@|\d{4,}|https?://", q):
                current = food_annotations(turn)
                for label, pattern in TASK_PATTERNS:
                    if not re.search(pattern, q):
                        continue
                    context = history[-2:]
                    if label == "FOOD_ADDITION" and (not current or not any(food_annotations(t) for t in history)):
                        continue
                    if label == "FOOD_SUBSTITUTION" and len(current) != 2:
                        continue
                    if label == "CONFIRM_MEAL" and (not history or not food_annotations(history[-1])
                            or LOGISTICS.search(history[-1]["text"].lower())
                            or history[-1]["speaker"] != "ASSISTANT"):
                        continue
                    candidates.append({
                        "id": f"{d['conversation_id']}:{turn['index']}", "dialogue": d["conversation_id"],
                        "instruction_id": d["instruction_id"], "intent": label,
                        "text": turn["text"], "entities": current,
                        "context_ids": [t["index"] for t in context], "group": d["conversation_id"],
                    })
                    break
            history.append(turn)
    return candidates


def translate(candidates, work, source):
    from transformers import MarianMTModel, MarianTokenizer
    import torch

    path = work / "raw" / "translator"
    model_files = sorted(p for p in path.iterdir() if p.is_file())
    model_hashes = {p.name: sha(p) for p in model_files}
    snapshot = hashlib.sha256(json.dumps(model_hashes, sort_keys=True).encode()).hexdigest()
    cache = work / "interim" / "translations.json"
    if cache.exists():
        saved = read(cache)
        if saved["snapshot"] == snapshot and saved["inputs"] == candidates:
            return saved
    torch.set_num_threads(2)
    tokenizer = MarianTokenizer.from_pretrained(path, local_files_only=True)
    model = MarianMTModel.from_pretrained(path, local_files_only=True).eval()
    results = []
    for i in range(0, len(candidates), 16):
        batch = candidates[i:i + 16]
        protected = []
        for row in batch:
            tokens = sorted(set(row["entities"]) | set(re.findall(r"\b\d+(?:[.,/]\d+)?(?:\s?(?:kg|g|oz|lb))?\b",
                                                                  row["text"])), key=lambda value: (-len(value), value))
            mapping = {}
            original = row["text"]
            for j, token in enumerate(tokens):
                mark = f"ZXQ{j}QXZ"
                original, count = re.subn(re.escape(token), mark, original, flags=re.I)
                if count:
                    mapping[mark] = [token, count]
            protected.append((original, mapping))
        tokens = tokenizer([item[0] for item in protected], return_tensors="pt", padding=True, truncation=True)
        with torch.inference_mode():
            generated = model.generate(**tokens, max_new_tokens=96, num_beams=2)
        for row, text, (_, mapping) in zip(batch, tokenizer.batch_decode(generated, skip_special_tokens=True), protected):
            ok = all(len(re.findall(mark, text, flags=re.I)) == occurrence for mark, (_, occurrence) in mapping.items())
            for mark, (value, _) in mapping.items():
                text = re.sub(mark, lambda _: value, text, flags=re.I)
            results.append({"id": row["id"], "translation": text.strip(), "placeholders_ok": ok})
    result = {"snapshot": snapshot, "model_files": model_hashes, "translator": source,
              "inputs": candidates, "results": results}
    write(cache, result)
    return result


def task_records(candidates, translated, source, review_path):
    reviews = read(review_path) if review_path.exists() else {}
    translations = {row["id"]: row for row in translated["results"]} if translated else {}
    rejected = Counter()
    for row in candidates:
        result = translations.get(row["id"])
        approval = reviews.get(row["id"])
        if not result or not result["placeholders_ok"]:
            rejected["translation_pending" if not result else "placeholder_mismatch"] += 1
            continue
        if not approval or approval["translation"] != result["translation"]:
            rejected["review_pending"] += 1
            continue
        meta = {**source, "dataset": "taskmaster", "record_id": row["id"], "dialogue_id": row["dialogue"],
                "instruction_id": row["instruction_id"], "context_turns": row["context_ids"],
                "translator_revision": translated["translator"]["revision"], "translator_sha256": translated["snapshot"]}
        yield record(meta, row["id"], row["group"], approval.get("text_vi", result["translation"]), row["text"],
                     row["intent"], "public_translated", ["translate", "review", "relabel"],
                     review=approval["reviewer"], expected_action="clarify" if row["intent"] in EDITS else "read_only")
    return rejected


def synthetic(catalog, seed, catalog_hash, count=8):
    scenarios = read(HERE / "chatbot_scenarios.json")
    revision = sha(HERE / "chatbot_scenarios.json")
    flex_food = [f for f in catalog.foods if len(f["portions"]) > 1]
    for label, forms in scenarios.items():
        for i, form in enumerate(forms):
            group = f"scenario:{label}:{i:02}"
            rng = random.Random(f"{seed}:{group}")
            draws = count if any(x in form for x in ("{food}", "{other}", "{flex}")) else 1
            for j, food in enumerate(rng.sample(flex_food, draws)):
                other = rng.choice([f for f in catalog.group(food["group"]) if f != food])
                lo, hi = sorted(rng.sample(food["portions"], 2))
                grams = rng.choice(food["portions"])
                slots = {"food": food["name"].lower(), "other": other["name"].lower(), "flex": food["name"].lower(),
                         "g": grams, "kg": f"{grams / 1000:g}".replace(".", ","), "lo": lo, "hi": hi,
                         "delta": hi - lo, "other_g": other["default_portion"]}
                text = form.format(**slots)
                source = {"dataset": "catalog_scenarios", "record_id": group, "revision": revision,
                          "credit": "Dietary Recommendation Agent, scenarios authored for this project",
                          "author_type": "project_synthetic", "license": "project-local",
                          "file": "scripts/chatbot_scenarios.json", "catalog_sha256": catalog_hash, "seed": seed}
                gold = []
                for field, item in (("food", food), ("flex", food), ("other", other)):
                    if "{" + field + "}" not in form:
                        continue
                    surface = item["name"].lower()
                    start = normalize(text).index(surface)
                    role = ("to_food_id" if field == "other" else "from_food_id") if label == "FOOD_SUBSTITUTION" else "food_id"
                    gold.append({"role": role, "food_id": item["id"], "surface": surface,
                                 "span": [start, start + len(surface)], "source": "scenario"})
                target = None
                if gold and label in EDITS:
                    item = catalog.get(gold[-1]["food_id"])
                    current = lo if label == "PORTION_INCREASE" else hi if label == "PORTION_DECREASE" else None
                    target = resolve_amount(text, item, current, label)
                    if target not in item["portions"]:
                        target = None
                action = "read_only"
                if label in EDITS:
                    action = "proposal" if target is not None or (gold and label == "FOOD_REMOVAL") else "clarify"
                yield record(source, f"{group}:{j}", group, text, text, label, "project_synthetic",
                             ["scenario", "catalog_slots"], slots=gold, expected_action=action, target_grams=target)


def save_prepare(args, sources, task, massive, catalog):
    candidates = task_candidates(task)
    if args.dry_run:
        print(json.dumps({"task_candidates": Counter(r["intent"] for r in candidates),
                          "massive_candidates": Counter(r["intent"] for r in massive if r["intent"] in MASSIVE_LABELS)}))
        return
    rows = list(massive_records(massive, sources["massive"], args.seed))
    rows.extend(synthetic(catalog, args.seed, sha(args.catalog)))
    write(args.work_dir / "interim" / "task_candidates.jsonl", candidates, lines=True)
    # Bound translation by distinct text and dialogue. Use saved inputs for repeatable replay.
    selected = {}
    per_label = Counter()
    for row in candidates:
        key = (row["intent"], fingerprint(row["text"]))
        if key not in selected and per_label[row["intent"]] < 30:
            selected[key] = row
            per_label[row["intent"]] += 1
    translated = translate(list(selected.values()), args.work_dir, sources["translator"]) if args.translate else None
    cached = args.work_dir / "interim" / "translations.json"
    if translated is None and cached.exists():
        translated = read(cached)
        if translated["inputs"] != list(selected.values()) or translated["translator"] != sources["translator"]:
            raise ValueError("Translation cache belongs to different inputs")
    gen = task_records(candidates, translated, sources["taskmaster"], args.review)
    while True:
        try:
            rows.append(next(gen))
        except StopIteration as end:
            rejected = end.value
            break
    rejected.update({"task_candidates_total": len(candidates), "translated": len(translated["results"]) if translated else 0})
    deny = exclusions()
    eligible = [row for row in rows if fingerprint(row["text_vi"]) not in deny]
    rejected["locked_fingerprint"] = len(rows) - len(eligible)
    validate(eligible, catalog, deny)
    write(args.work_dir / "interim" / "prepared.jsonl", eligible, lines=True)
    write(args.work_dir / "interim" / "quality.json", dict(rejected))
    print(dict(rejected))


def assign(rows, seed):
    # Union exact duplicates, normalized variants, source dialogues, and semantic families.
    parents = {r["group_id"]: r["group_id"] for r in rows}

    def root(key):
        while parents[key] != key:
            key = parents[key]
        return key

    hashes = {}
    for row in rows:
        keys = [fingerprint(row["text_vi"])]
        if row["origin"] == "public_translated":
            keys.append("source:" + fingerprint(row["text_original"]))
        for key in keys:
            group = root(row["group_id"])
            if key in hashes:
                parents[group] = root(hashes[key])
            else:
                hashes[key] = group
    groups = defaultdict(list)
    for row in rows:
        groups[root(row["group_id"])].append(row)
    strata = defaultdict(list)
    result = {split: [] for split in PARTITIONS}
    seen = set()
    excluded = Counter()

    def emit(group, members, part):
        labels = defaultdict(set)
        for r in members:
            labels[fingerprint(r["text_vi"])].add(r["intent"])
        for r in sorted(members, key=lambda r: -PARTITIONS.index(r.get("upstream_split", "train"))):
            h = fingerprint(r["text_vi"])
            if len(labels[h]) > 1:
                excluded["conflicting_labels"] += 1
            elif h in seen or (r.get("upstream_split") and r["upstream_split"] != part):
                excluded["duplicate_or_upstream_group"] += 1
            else:
                seen.add(h)
                result[part].append({**r, "split": part, "group_id": group})

    for group, members in sorted(groups.items()):
        upstream = [r["upstream_split"] for r in members if "upstream_split" in r]
        if upstream:
            emit(group, members, max(upstream, key=PARTITIONS.index))
        else:
            strata[members[0]["source"]["dataset"], members[0]["intent"]].append((group, members))
    for key, grouped in sorted(strata.items()):
        random.Random(f"{seed}:{key}").shuffle(grouped)
        held = max(1, round(0.15 * len(grouped))) if len(grouped) >= 3 else 0
        for i, (group, members) in enumerate(grouped):
            emit(group, members, "dev" if i < held else "test" if i < 2 * held else "train")
    for part, members in result.items():
        for row in list(members):
            plain = strip_accents(row["text_vi"])
            if plain == row["text_vi"]:
                continue
            slots = [{**slot, "surface": plain[slice(*slot["span"])]} for slot in row["slots"]]
            members.append({**row, "sample_id": row["sample_id"] + ":plain", "parent_id": row["sample_id"],
                            "text_vi": plain, "slots": slots, "transforms": row["transforms"] + ["accent_variant"]})
    return result, excluded


def validate(rows, catalog, deny, splits=False):
    ids, groups, texts = set(), {}, {}
    for r in rows:
        if r["sample_id"] in ids or r["intent"] not in LABELS or not r["text_vi"].strip():
            raise ValueError(f"Invalid or duplicate record {r['sample_id']}")
        ids.add(r["sample_id"])
        for key in ("license", "revision", "record_id", "dataset", "credit"):
            if not r["source"].get(key):
                raise ValueError(f"Missing provenance {key}: {r['sample_id']}")
        f = fingerprint(r["text_vi"])
        if f in deny or unicodedata.normalize("NFC", r["text_vi"]) != r["text_vi"]:
            raise ValueError(f"Invalid or locked text {r['sample_id']}")
        for slot in r["slots"]:
            if not catalog.get(slot["food_id"]) or r["text_vi"][slice(*slot["span"])] != slot["surface"]:
                raise ValueError(f"Bad slot {r['sample_id']}")
        if r.get("target_grams") is not None and r["target_grams"] not in catalog.get(r["slots"][-1]["food_id"])["portions"]:
            raise ValueError(f"Bad catalog portion {r['sample_id']}")
        if splits:
            part = r["split"]
            if part != groups.setdefault(r["group_id"], part) or part != texts.setdefault(f, part):
                raise ValueError(f"Cross-partition leakage {r['sample_id']}")
    if splits and any(r.get("parent_id") and r["parent_id"] not in ids for r in rows):
        raise ValueError("Missing variant parent")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["download", "inventory", "prepare", "validate", "split", "lock-final"])
    parser.add_argument("--manifest", type=Path, default=HERE / "chatbot_sources.json")
    parser.add_argument("--catalog", type=Path, default=CATALOG)
    parser.add_argument("--work-dir", type=Path, default=WORK)
    parser.add_argument("--review", type=Path, default=HERE / "chatbot_taskmaster_review.json")
    parser.add_argument("--seed", type=int, default=813)
    parser.add_argument("--stage", choices=["prepared", "splits"], default="splits")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--translate", action="store_true")
    args = parser.parse_args()
    sources = read(args.manifest)
    if args.command == "lock-final":
        lock_final()
        return
    if args.command == "download":
        download(sources, args.work_dir)
        return
    catalog = FoodCatalog(args.catalog)
    if args.command in {"inventory", "prepare"}:
        task, massive = load_sources(sources, args.work_dir)
        if args.command == "inventory":
            counts = inventory(task, massive)
            write(args.work_dir / "inventory.json", counts)
            print(counts["taskmaster"], counts["massive"]["partitions"])
        else:
            save_prepare(args, sources, task, massive, catalog)
        return
    deny = exclusions()
    if args.command == "split":
        rows = jsonl(args.work_dir / "interim" / "prepared.jsonl")
        result, excluded = assign(rows, args.seed)
        validate([r for rows in result.values() for r in rows], catalog, deny, splits=True)
        dest = args.work_dir / "processed"
        histogram = {}
        for part, rows in result.items():
            histogram[part] = {
                "total": len(rows), "originals": sum(not r.get("parent_id") for r in rows),
                "groups": len({r["group_id"] for r in rows}), "intent": Counter(r["intent"] for r in rows),
                "source": Counter(r["source"]["dataset"] for r in rows),
                "cells": Counter(f"{r['source']['dataset']}|{r['intent']}" for r in rows),
                "semantic_groups": Counter(r["group_id"] for r in rows),
            }
            write(dest / f"{part}.jsonl", rows, lines=True)
        write(dest / "manifest.json", {
            "seed": args.seed, "catalog_sha256": sha(args.catalog), "pipeline_sha256": sha(Path(__file__)),
            "sources_sha256": sha(args.manifest), "scenario_sha256": sha(HERE / "chatbot_scenarios.json"),
            "final_lock_sha256": sha(FINAL / "final_lock.json"), "rag_lock_sha256": sha(RAG / "benchmark_lock.json"),
            "files": {name: sha(dest / f"{name}.jsonl") for name in PARTITIONS},
            "counts": histogram, "excluded": dict(excluded), "quality": read(args.work_dir / "interim" / "quality.json"),
        })
        print({part: (v["total"], v["groups"]) for part, v in histogram.items()})
        return
    splitting = args.stage == "splits"
    rows = ([r for split in PARTITIONS for r in jsonl(args.work_dir / "processed" / f"{split}.jsonl")]
            if splitting else jsonl(args.work_dir / "interim" / "prepared.jsonl"))
    if splitting:
        manifest = read(args.work_dir / "processed" / "manifest.json")
        if any(sha(args.work_dir / "processed" / f"{part}.jsonl") != manifest["files"][part] for part in PARTITIONS):
            raise ValueError("Split checksum mismatch")
    validate(rows, catalog, deny, splits=splitting)
    print(f"Validated {len(rows)} records ({args.stage})")


if __name__ == "__main__":
    main()
