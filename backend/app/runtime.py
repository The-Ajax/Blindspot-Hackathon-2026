from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any

from fastapi import Request

from backend.app.config import Settings
from backend.app.core.discrepancy_model import DiscrepancyClassifier
from backend.app.core.ner_extractor import NERExtractor
from backend.app.core.reconciler import Reconciler

log = logging.getLogger("recorddiff.runtime")


@dataclass(frozen=True)
class Runtime:
    ner: NERExtractor
    classifier: DiscrepancyClassifier
    reconciler: Reconciler
    demo_cases: dict[str, dict[str, Any]]


def load_demo_cases(settings: Settings) -> dict[str, dict[str, Any]]:
    if not settings.demo_cases_path.is_file():
        log.warning("Demo cases file missing: %s", settings.demo_cases_path)
        return {}
    payload = json.loads(settings.demo_cases_path.read_text(encoding="utf-8"))
    cases = payload.get("cases", [])
    return {case["case_id"]: case for case in cases}


def build_runtime(settings: Settings) -> Runtime:
    ner = NERExtractor(settings.models_dir / "xlmr_adoption_ner")
    classifier = DiscrepancyClassifier(settings.models_dir / "xlmr_discrepancy_clf")
    return Runtime(
        ner=ner,
        classifier=classifier,
        reconciler=Reconciler(ner, classifier),
        demo_cases=load_demo_cases(settings),
    )


def get_runtime(request: Request) -> Runtime:
    return request.app.state.runtime


def get_settings(request: Request) -> Settings:
    return request.app.state.settings
