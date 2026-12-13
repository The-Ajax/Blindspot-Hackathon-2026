from __future__ import annotations

import argparse
import inspect
import json
import os
import random
import time
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import numpy as np
import torch
from datasets import Dataset
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from transformers import (
    AutoModelForSequenceClassification,
    AutoTokenizer,
    DataCollatorWithPadding,
    Trainer,
    TrainingArguments,
)

ML_DIR = Path(__file__).resolve().parent
REPO_ROOT = ML_DIR.parent
LABELS = ["CONSISTENT", "CLERICAL_ERROR", "MATERIAL_CONTRADICTION", "REDACTED_OR_MISSING"]
LABEL2ID = {l: i for i, l in enumerate(LABELS)}
ID2LABEL = {i: l for l, i in LABEL2ID.items()}


def detect_device() -> str:
    if torch.cuda.is_available():
        return "cuda"
    if getattr(torch.backends, "mps", None) is not None and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def load_jsonl(path: Path) -> List[Dict]:
    if not path.exists():
        raise SystemExit(f"Missing {path}. Run: python \"ml/generate_synthetic_data(AI).py\"")
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def training_args_compat(**kwargs) -> TrainingArguments:
    params = inspect.signature(TrainingArguments.__init__).parameters
    if "eval_strategy" not in params and "eval_strategy" in kwargs:
        kwargs["evaluation_strategy"] = kwargs.pop("eval_strategy")
    return TrainingArguments(**{k: v for k, v in kwargs.items() if k in params or k == "evaluation_strategy"})


def compute_metrics(eval_pred) -> Dict[str, float]:
    logits, labels = eval_pred
    preds = np.argmax(logits, axis=-1)
    return {"accuracy": accuracy_score(labels, preds), "macro_f1": f1_score(labels, preds, average="macro")}


def main(argv: Optional[Sequence[str]] = None) -> Dict:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", type=Path, default=ML_DIR / "data")
    ap.add_argument("--output-dir", type=Path, default=REPO_ROOT / "models" / "xlmr_discrepancy_clf")
    ap.add_argument("--base-model", default="xlm-roberta-base")
    ap.add_argument("--epochs", type=float, default=6)
    ap.add_argument("--batch-size", type=int, default=16)
    ap.add_argument("--lr", type=float, default=2e-5)
    ap.add_argument("--max-length", type=int, default=256)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args(argv)

    set_seed(args.seed)
    device = detect_device()
    fp16 = torch.cuda.is_available()
    print(f"[train_discrepancy] device={device} fp16={fp16} base={args.base_model}")

    train_rows = load_jsonl(args.data_dir / "discrepancy_train.jsonl")
    test_rows = load_jsonl(args.data_dir / "discrepancy_test.jsonl")
    tokenizer = AutoTokenizer.from_pretrained(args.base_model)

    def to_ds(rows: List[Dict]) -> Dataset:
        ds = Dataset.from_dict({"text_a": [r["text_a"] for r in rows], "text_b": [r["text_b"] for r in rows],
                                "label": [int(r["label"]) for r in rows]})
        return ds.map(lambda b: tokenizer(b["text_a"], b["text_b"], truncation=True, max_length=args.max_length),
                      batched=True, remove_columns=["text_a", "text_b"])

    train_ds, test_ds = to_ds(train_rows), to_ds(test_rows)
    model = AutoModelForSequenceClassification.from_pretrained(
        args.base_model, num_labels=len(LABELS), id2label=ID2LABEL, label2id=LABEL2ID)

    targs = training_args_compat(
        output_dir=str(ML_DIR / "runs" / "discrepancy"),
        num_train_epochs=args.epochs,
        per_device_train_batch_size=args.batch_size,
        per_device_eval_batch_size=args.batch_size * 2,
        learning_rate=args.lr,
        weight_decay=0.01,
        warmup_ratio=0.1,
        eval_strategy="epoch",
        save_strategy="epoch",
        save_total_limit=1,
        load_best_model_at_end=True,
        metric_for_best_model="macro_f1",
        greater_is_better=True,
        logging_steps=20,
        fp16=fp16,
        report_to="none",
        seed=args.seed,
        dataloader_pin_memory=torch.cuda.is_available(),
    )
    trainer = Trainer(model=model, args=targs, train_dataset=train_ds, eval_dataset=test_ds,
                      data_collator=DataCollatorWithPadding(tokenizer), compute_metrics=compute_metrics)
    t0 = time.time()
    trainer.train()
    train_seconds = time.time() - t0

    pred = trainer.predict(test_ds)
    y_pred = np.argmax(pred.predictions, axis=-1)
    y_true = pred.label_ids
    report = classification_report(y_true, y_pred, target_names=LABELS, output_dict=True, zero_division=0)
    cm = confusion_matrix(y_true, y_pred, labels=list(range(len(LABELS)))).tolist()

    args.output_dir.mkdir(parents=True, exist_ok=True)
    trainer.save_model(str(args.output_dir))
    tokenizer.save_pretrained(str(args.output_dir))
    (args.output_dir / "recorddiff_labels.json").write_text(
        json.dumps({"labels": LABELS, "task": "sequence-pair-classification", "base_model": args.base_model,
                    "max_length": args.max_length}, indent=2))

    metrics = {
        "task": "discrepancy",
        "base_model": args.base_model,
        "device": device,
        "fp16": fp16,
        "epochs": args.epochs,
        "train_size": len(train_rows),
        "test_size": len(test_rows),
        "train_seconds": round(train_seconds, 1),
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "macro_f1": float(f1_score(y_true, y_pred, average="macro")),
        "per_class": {k: {kk: float(vv) for kk, vv in v.items()} if isinstance(v, dict) else float(v)
                      for k, v in report.items()},
        "confusion_matrix": {"labels": LABELS, "matrix": cm},
        "log_history": trainer.state.log_history,
        "model_dir": str(args.output_dir),
    }
    out = ML_DIR / "discrepancy_train_metrics.json"
    out.write_text(json.dumps(metrics, indent=2, default=float))
    print("\n" + classification_report(y_true, y_pred, target_names=LABELS, zero_division=0))
    print("Confusion matrix (rows=true, cols=pred):")
    for name, row in zip(LABELS, cm):
        print(f"  {name:<20} {row}")
    print(f"[train_discrepancy] macro-F1 = {metrics['macro_f1']:.4f}  saved -> {args.output_dir}")
    return metrics


if __name__ == "__main__":
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    main()
