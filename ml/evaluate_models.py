from __future__ import annotations

import argparse
import json
import re
import statistics
import time
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

ML_DIR = Path(__file__).resolve().parent
REPO_ROOT = ML_DIR.parent
LABELS = ["CONSISTENT", "CLERICAL_ERROR", "MATERIAL_CONTRADICTION", "REDACTED_OR_MISSING"]


REDACTION_RE = re.compile(r"\[(REDACTED|WITHHELD|비공개)\]|■{2,}|X{4,}|미상|기재 없음|불명|해당 없음|"
                          r"not recorded|withheld|\bn/a\b|unknown|—|:\s*$", re.IGNORECASE)
ABANDON_RE = re.compile(r"abandon|foundling|found |police box|파출소|기아|발견|노상", re.IGNORECASE)


def _numbers(s: str) -> List[str]:
    return re.findall(r"\d+", s)


def rule_baseline(a: str, b: str) -> int:
    red_a, red_b = bool(REDACTION_RE.search(a)), bool(REDACTION_RE.search(b))
    ab_a, ab_b = bool(ABANDON_RE.search(a)), bool(ABANDON_RE.search(b))
    if ab_a != ab_b:
        return 2
    if red_a != red_b or (red_a and red_b):
        return 3
    na, nb = _numbers(a), _numbers(b)
    if na and nb:
        if sorted(na) == sorted(nb):
            return 0
        diff = len(set(na) ^ set(nb))
        return 1 if diff <= 2 else 2
    ascii_a = re.sub(r"[^a-z]", "", a.lower())
    ascii_b = re.sub(r"[^a-z]", "", b.lower())
    if ascii_a and ascii_b:
        r = SequenceMatcher(None, ascii_a, ascii_b).ratio()
        if r > 0.92:
            return 0
        if r > 0.75:
            return 1
    return 0


def classification_metrics(y_true: Sequence[int], y_pred: Sequence[int], labels: Sequence[str]) -> Dict:
    k = len(labels)
    cm = [[0] * k for _ in range(k)]
    for t, p in zip(y_true, y_pred):
        cm[t][p] += 1
    per_class = {}
    f1s = []
    for i, name in enumerate(labels):
        tp = cm[i][i]
        fp = sum(cm[r][i] for r in range(k)) - tp
        fn = sum(cm[i]) - tp
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        per_class[name] = {"precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1, 4), "support": sum(cm[i])}
        f1s.append(f1)
    acc = sum(cm[i][i] for i in range(k)) / max(1, len(y_true))
    return {"per_class": per_class, "macro_f1": round(sum(f1s) / k, 4), "accuracy": round(acc, 4),
            "confusion_matrix": {"labels": list(labels), "matrix": cm}}


def subgroup_accuracy(rows: List[Dict], preds: List[int], key: str) -> Dict[str, Dict]:
    buckets: Dict[str, List[bool]] = defaultdict(list)
    for r, p in zip(rows, preds):
        buckets[str(r.get(key))].append(r["label"] == p)
    return {k: {"accuracy": round(sum(v) / len(v), 4), "n": len(v)} for k, v in sorted(buckets.items())}


def load_jsonl(path: Path) -> List[Dict]:
    if not path.exists():
        raise SystemExit(f"Missing {path}. Run: python \"ml/generate_synthetic_data(AI).py\"")
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]

def eval_semantic_fallback(rows: List[Dict]) -> Tuple[Optional[List[int]], Dict]:
    import sys
    if str(REPO_ROOT) not in sys.path:           
        sys.path.insert(0, str(REPO_ROOT))
    try:
        from backend.app.core.discrepancy_model import semantic_fallback  # type: ignore
    except Exception as exc:  # rapidfuzz / metaphone not installed in this environment
        return None, {"status": "not_available", "reason": f"backend import failed: {exc}"}
    t0 = time.perf_counter()
    preds = [LABELS.index(semantic_fallback(r["text_a"], r["text_b"]).label) for r in rows]
    return preds, {"status": "ok", "latency_ms_per_pair_mean": round((time.perf_counter() - t0) * 1000 / max(1, len(rows)), 3)}

def try_import_torch():
    try:
        import torch  # noqa: F401
        import transformers  # noqa: F401
        return True
    except Exception:
        return False


def pick_device():
    import torch
    if torch.cuda.is_available():
        return torch.device("cuda")
    if getattr(torch.backends, "mps", None) is not None and torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


def eval_discrepancy_model(model_dir: Path, rows: List[Dict]) -> Tuple[Optional[List[int]], Dict]:
    if not (model_dir / "config.json").exists():
        return None, {"status": "not_available", "reason": f"no weights at {model_dir}"}
    if not try_import_torch():
        return None, {"status": "not_available", "reason": "torch/transformers not installed"}
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    device = pick_device()
    tok = AutoTokenizer.from_pretrained(str(model_dir))
    model = AutoModelForSequenceClassification.from_pretrained(str(model_dir)).to(device).eval()
    preds: List[int] = []
    latencies: List[float] = []
    with torch.no_grad():
        for i in range(0, len(rows), 32):                                # batched accuracy pass
            batch = rows[i:i + 32]
            enc = tok([r["text_a"] for r in batch], [r["text_b"] for r in batch], truncation=True,
                      max_length=256, padding=True, return_tensors="pt").to(device)
            preds.extend(model(**enc).logits.argmax(-1).cpu().tolist())
        for r in rows[:60]:                                              # single-pair latency pass
            t0 = time.perf_counter()
            enc = tok(r["text_a"], r["text_b"], truncation=True, max_length=256, return_tensors="pt").to(device)
            model(**enc).logits.softmax(-1).cpu()
            latencies.append((time.perf_counter() - t0) * 1000)
    return preds, {"status": "ok", "device": str(device), "latency_ms_per_pair_mean": round(statistics.mean(latencies[5:]), 2),
                   "latency_ms_per_pair_p95": round(sorted(latencies[5:])[int(0.95 * (len(latencies) - 5)) - 1], 2)}


def eval_ner_model(model_dir: Path, rows: List[Dict]) -> Dict:
    if not (model_dir / "config.json").exists():
        return {"status": "not_available", "reason": f"no weights at {model_dir}"}
    if not try_import_torch():
        return {"status": "not_available", "reason": "torch/transformers not installed"}
    import torch
    from seqeval.metrics import classification_report, f1_score, precision_score, recall_score
    from transformers import AutoModelForTokenClassification, AutoTokenizer

    device = pick_device()
    tok = AutoTokenizer.from_pretrained(str(model_dir))
    model = AutoModelForTokenClassification.from_pretrained(str(model_dir)).to(device).eval()
    id2label = {int(k): v for k, v in model.config.id2label.items()}
    y_true, y_pred, latencies = [], [], []
    with torch.no_grad():
        for r in rows:
            t0 = time.perf_counter()
            enc = tok(r["tokens"], is_split_into_words=True, truncation=True, max_length=192, return_tensors="pt")
            word_ids = enc.word_ids(0)
            logits = model(**{k: v.to(device) for k, v in enc.items()}).logits[0].argmax(-1).cpu().tolist()
            latencies.append((time.perf_counter() - t0) * 1000)
            pred_words: Dict[int, str] = {}
            for pos, wid in enumerate(word_ids):
                if wid is not None and wid not in pred_words:
                    pred_words[wid] = id2label[logits[pos]]
            n = max(pred_words) + 1 if pred_words else 0
            y_true.append(r["ner_tags"][:n])
            y_pred.append([pred_words.get(i, "O") for i in range(n)])
    rep = classification_report(y_true, y_pred, output_dict=True, zero_division=0)
    return {
        "status": "ok",
        "device": str(device),
        "entity_precision_micro": round(float(precision_score(y_true, y_pred)), 4),
        "entity_recall_micro": round(float(recall_score(y_true, y_pred)), 4),
        "entity_f1_micro": round(float(f1_score(y_true, y_pred)), 4),
        "per_entity": {k: {kk: round(float(vv), 4) for kk, vv in v.items()} for k, v in rep.items()},
        "latency_ms_per_document_mean": round(statistics.mean(latencies[5:] or latencies), 2),
        "report_text": classification_report(y_true, y_pred, zero_division=0),
    }

#prettyprinting
def print_block(title: str, m: Dict) -> None:
    print(f"\n{title}")
    print(f"  {'class':<22}{'prec':>8}{'recall':>8}{'f1':>8}{'n':>6}")
    for name, v in m["per_class"].items():
        print(f"  {name:<22}{v['precision']:>8.3f}{v['recall']:>8.3f}{v['f1']:>8.3f}{v['support']:>6}")
    print(f"  {'MACRO-F1':<22}{'':>16}{m['macro_f1']:>8.3f}   accuracy={m['accuracy']:.3f}")
    print("  confusion (rows=true, cols=pred):")
    short = ["CONS", "CLER", "SEVR", "REDA"]
    print("  " + " " * 8 + "".join(f"{s:>7}" for s in short))
    for s, row in zip(short, m["confusion_matrix"]["matrix"]):
        print(f"  {s:<8}" + "".join(f"{c:>7}" for c in row))


def main(argv: Optional[Sequence[str]] = None) -> Dict:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", type=Path, default=ML_DIR / "data")
    ap.add_argument("--models-dir", type=Path, default=REPO_ROOT / "models")
    ap.add_argument("--out", type=Path, default=ML_DIR / "eval_report.json")
    args = ap.parse_args(argv)

    pairs = load_jsonl(args.data_dir / "discrepancy_test.jsonl")
    ner_rows = load_jsonl(args.data_dir / "ner_test.jsonl")
    y_true = [int(r["label"]) for r in pairs]

    t0 = time.perf_counter()
    base_preds = [rule_baseline(r["text_a"], r["text_b"]) for r in pairs]
    base_latency = (time.perf_counter() - t0) * 1000 / max(1, len(pairs))
    baseline = classification_metrics(y_true, base_preds, LABELS)
    baseline["accuracy_by_noise"] = subgroup_accuracy(pairs, base_preds, "noisy")
    baseline["accuracy_by_pattern"] = subgroup_accuracy(pairs, base_preds, "pattern")
    baseline["latency_ms_per_pair_mean"] = round(base_latency, 4)

    sem_preds, sem_info = eval_semantic_fallback(pairs)
    semantic: Dict = dict(sem_info)
    if sem_preds is not None:
        semantic.update(classification_metrics(y_true, sem_preds, LABELS))
        semantic["accuracy_by_noise"] = subgroup_accuracy(pairs, sem_preds, "noisy")

    model_preds, model_info = eval_discrepancy_model(args.models_dir / "xlmr_discrepancy_clf", pairs)
    discrepancy_model: Dict = dict(model_info)
    if model_preds is not None:
        discrepancy_model.update(classification_metrics(y_true, model_preds, LABELS))
        discrepancy_model["accuracy_by_noise"] = subgroup_accuracy(pairs, model_preds, "noisy")
        discrepancy_model["accuracy_by_pattern"] = subgroup_accuracy(pairs, model_preds, "pattern")
        discrepancy_model["accuracy_by_lang_pair"] = subgroup_accuracy(pairs, model_preds, "lang_pair")

    ner = eval_ner_model(args.models_dir / "xlmr_adoption_ner", ner_rows)

    comparison: Dict = {"baseline_macro_f1": baseline["macro_f1"]}
    if sem_preds is not None:
        comparison["semantic_fallback_macro_f1"] = semantic["macro_f1"]
    if model_preds is not None:
        comparison.update({
            "model_macro_f1": discrepancy_model["macro_f1"],
            "absolute_macro_f1_gain": round(discrepancy_model["macro_f1"] - baseline["macro_f1"], 4),
            "relative_macro_f1_gain_pct": round(100 * (discrepancy_model["macro_f1"] - baseline["macro_f1"]) / max(1e-9, baseline["macro_f1"]), 1),
            "material_contradiction_recall_model": discrepancy_model["per_class"]["MATERIAL_CONTRADICTION"]["recall"],
            "material_contradiction_recall_baseline": baseline["per_class"]["MATERIAL_CONTRADICTION"]["recall"],
        })
    doc_pair_latency = None
    if model_preds is not None and ner.get("status") == "ok":
        doc_pair_latency = round(2 * ner["latency_ms_per_document_mean"] + discrepancy_model["latency_ms_per_pair_mean"], 2)

    report = {
        "test_set": {"discrepancy_pairs": len(pairs), "ner_snippets": len(ner_rows),
                     "noisy_pairs": sum(1 for r in pairs if r.get("noisy"))},
        "discrepancy_model": discrepancy_model,
        "rule_baseline": baseline,
        "semantic_fallback": semantic,
        "comparison": comparison,
        "ner_model": {k: v for k, v in ner.items() if k != "report_text"},
        "latency_ms_per_document_pair": doc_pair_latency,
    }
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False))

    print("=" * 72)
    print(" The Discretion — Held-out Evaluation Report")
    print("=" * 72)
    print(f" Test pairs: {len(pairs)}  (OCR-noisy: {report['test_set']['noisy_pairs']})   NER snippets: {len(ner_rows)}")
    print_block("Rule / keyword baseline", baseline)
    if sem_preds is not None:
        print_block("Backend semantic fallback (deterministic, used when weights are absent)", semantic)
    if model_preds is not None:
        print_block("Fine-tuned XLM-R discrepancy classifier", discrepancy_model)
        print(f"\n  Macro-F1 gain over baseline: {comparison['absolute_macro_f1_gain']:+.3f} "
              f"({comparison['relative_macro_f1_gain_pct']:+.1f}%)")
        print(f"  MATERIAL_CONTRADICTION recall: model {comparison['material_contradiction_recall_model']:.3f} vs "
              f"baseline {comparison['material_contradiction_recall_baseline']:.3f}")
        print(f"  Latency per claim pair: {discrepancy_model['latency_ms_per_pair_mean']} ms on {discrepancy_model['device']}")
    else:
        print(f"\n  Discrepancy model: {model_info['reason']}")
    if ner.get("status") == "ok":
        print("\nNER (entity-level, seqeval)")
        print(ner["report_text"])
        print(f"  Latency per document: {ner['latency_ms_per_document_mean']} ms")
    else:
        print(f"\n  NER model: {ner['reason']}")
    if doc_pair_latency is not None:
        print(f"\n  Average inference latency per document pair: {doc_pair_latency} ms")
    print(f"\nReport written -> {args.out}")
    return report


if __name__ == "__main__":
    main()
