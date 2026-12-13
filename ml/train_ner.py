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
from seqeval.metrics import classification_report, f1_score, precision_score, recall_score
from transformers import (
    AutoModelForTokenClassification,
    AutoTokenizer,
    DataCollatorForTokenClassification,
    Trainer,
    TrainingArguments,
)

ML_DIR = Path(__file__).resolve().parent
REPO_ROOT = ML_DIR.parent
NER_ENTITY_TYPES = ["CHILD_NAME", "DOB", "LOCATION", "PARENT_NAME", "ORIGIN_STATUS", "AGENCY_ID", "REDACTED"]
NER_LABELS = ["O"] + [f"{p}-{t}" for t in NER_ENTITY_TYPES for p in ("B", "I")]
LABEL2ID = {l: i for i, l in enumerate(NER_LABELS)}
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
    """TrainingArguments renamed evaluation_strategy -> eval_strategy in transformers 4.41."""
    params = inspect.signature(TrainingArguments.__init__).parameters
    if "eval_strategy" not in params and "eval_strategy" in kwargs:
        kwargs["evaluation_strategy"] = kwargs.pop("eval_strategy")
    return TrainingArguments(**{k: v for k, v in kwargs.items() if k in params or k == "evaluation_strategy"})


def tokenize_and_align(batch: Dict, tokenizer, max_length: int) -> Dict:
    enc = tokenizer(batch["tokens"], is_split_into_words=True, truncation=True, max_length=max_length)
    all_labels = []
    for i, tags in enumerate(batch["ner_tags"]):
        word_ids = enc.word_ids(batch_index=i)
        prev = None
        labels = []
        for wid in word_ids:
            if wid is None:
                labels.append(-100)
            elif wid != prev:
                labels.append(LABEL2ID[tags[wid]])
            else:
                labels.append(-100)          # only the first sub-token of each word is scored
            prev = wid
        all_labels.append(labels)
    enc["labels"] = all_labels
    return enc


def build_compute_metrics():
    def compute(eval_pred) -> Dict[str, float]:
        logits, labels = eval_pred
        preds = np.argmax(logits, axis=-1)
        y_true: List[List[str]] = []
        y_pred: List[List[str]] = []
        for p_row, l_row in zip(preds, labels):
            t_seq, p_seq = [], []
            for p, l in zip(p_row, l_row):
                if l == -100:
                    continue
                t_seq.append(ID2LABEL[int(l)])
                p_seq.append(ID2LABEL[int(p)])
            y_true.append(t_seq)
            y_pred.append(p_seq)
        return {
            "precision": precision_score(y_true, y_pred),
            "recall": recall_score(y_true, y_pred),
            "f1": f1_score(y_true, y_pred),
        }
    return compute


def main(argv: Optional[Sequence[str]] = None) -> Dict:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", type=Path, default=ML_DIR / "data")
    ap.add_argument("--output-dir", type=Path, default=REPO_ROOT / "models" / "xlmr_adoption_ner")
    ap.add_argument("--base-model", default="xlm-roberta-base")
    ap.add_argument("--epochs", type=float, default=5)
    ap.add_argument("--batch-size", type=int, default=16)
    ap.add_argument("--lr", type=float, default=3e-5)
    ap.add_argument("--max-length", type=int, default=192)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args(argv)

    set_seed(args.seed)
    device = detect_device()
    fp16 = torch.cuda.is_available()
    print(f"[train_ner] device={device} fp16={fp16} base={args.base_model}")

    train_rows = load_jsonl(args.data_dir / "ner_train.jsonl")
    test_rows = load_jsonl(args.data_dir / "ner_test.jsonl")
    tokenizer = AutoTokenizer.from_pretrained(args.base_model)

    def to_ds(rows: List[Dict]) -> Dataset:
        ds = Dataset.from_dict({"tokens": [r["tokens"] for r in rows], "ner_tags": [r["ner_tags"] for r in rows]})
        return ds.map(lambda b: tokenize_and_align(b, tokenizer, args.max_length), batched=True,
                      remove_columns=["tokens", "ner_tags"])

    train_ds, test_ds = to_ds(train_rows), to_ds(test_rows)
    model = AutoModelForTokenClassification.from_pretrained(
        args.base_model, num_labels=len(NER_LABELS), id2label=ID2LABEL, label2id=LABEL2ID)

    run_dir = ML_DIR / "runs" / "ner"
    targs = training_args_compat(
        output_dir=str(run_dir),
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
        metric_for_best_model="f1",
        greater_is_better=True,
        logging_steps=20,
        fp16=fp16,
        report_to="none",
        seed=args.seed,
        dataloader_pin_memory=torch.cuda.is_available(),
    )
    trainer = Trainer(
        model=model,
        args=targs,
        train_dataset=train_ds,
        eval_dataset=test_ds,
        data_collator=DataCollatorForTokenClassification(tokenizer),
        compute_metrics=build_compute_metrics(),
    )
    t0 = time.time()
    trainer.train()
    train_seconds = time.time() - t0

    # Final held-out evaluation with full per-entity report
    pred = trainer.predict(test_ds)
    preds = np.argmax(pred.predictions, axis=-1)
    y_true, y_pred = [], []
    for p_row, l_row in zip(preds, pred.label_ids):
        y_true.append([ID2LABEL[int(l)] for p, l in zip(p_row, l_row) if l != -100])
        y_pred.append([ID2LABEL[int(p)] for p, l in zip(p_row, l_row) if l != -100])
    report_dict = classification_report(y_true, y_pred, output_dict=True, zero_division=0)
    report_txt = classification_report(y_true, y_pred, zero_division=0)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    trainer.save_model(str(args.output_dir))
    tokenizer.save_pretrained(str(args.output_dir))
    (args.output_dir / "recorddiff_labels.json").write_text(
        json.dumps({"labels": NER_LABELS, "task": "token-classification", "base_model": args.base_model}, indent=2))

    def clean(d: Dict) -> Dict:
        return {k: ({kk: float(vv) for kk, vv in v.items()} if isinstance(v, dict) else float(v)) for k, v in d.items()}

    metrics = {
        "task": "ner",
        "base_model": args.base_model,
        "device": device,
        "fp16": fp16,
        "epochs": args.epochs,
        "train_size": len(train_rows),
        "test_size": len(test_rows),
        "train_seconds": round(train_seconds, 1),
        "entity_f1_micro": float(f1_score(y_true, y_pred)),
        "entity_precision_micro": float(precision_score(y_true, y_pred)),
        "entity_recall_micro": float(recall_score(y_true, y_pred)),
        "per_entity": clean(report_dict),
        "log_history": trainer.state.log_history,
        "model_dir": str(args.output_dir),
    }
    out = ML_DIR / "ner_train_metrics.json"
    out.write_text(json.dumps(metrics, indent=2, default=float))
    print("\n" + report_txt)
    print(f"[train_ner] entity micro-F1 = {metrics['entity_f1_micro']:.4f}  saved -> {args.output_dir}")
    print(f"[train_ner] metrics -> {out}")
    return metrics


if __name__ == "__main__":
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    main()
