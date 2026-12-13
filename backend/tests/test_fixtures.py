import json
from pathlib import Path

from backend.app.schemas import ExtractedDocument, ExtractedField
from backend.app.services.comparison import compare_documents

FIXTURE_DIRECTORY = Path(__file__).parents[2] / "data" / "synthetic"


def test_demo_pair_validates_and_has_expected_summary() -> None:
    payload = json.loads((FIXTURE_DIRECTORY / "demo_pair.json").read_text())
    documents = [ExtractedDocument.model_validate(item) for item in payload["documents"]]

    response = compare_documents(*documents)

    assert response.summary.model_dump() == {
        "matched": 3,
        "contradictions": 1,
        "missing": 0,
        "uncertain": 0,
    }


def test_every_comparison_scenario_has_expected_status() -> None:
    payload = json.loads(
        (FIXTURE_DIRECTORY / "comparison_scenarios.json").read_text()
    )

    for scenario in payload["scenarios"]:
        ko = ExtractedDocument(
            document_id=f"{scenario['name']}_ko",
            language="ko",
            fields={scenario["field"]: ExtractedField.model_validate(scenario["a"])},
        )
        en = ExtractedDocument(
            document_id=f"{scenario['name']}_en",
            language="en",
            fields={scenario["field"]: ExtractedField.model_validate(scenario["b"])},
        )

        response = compare_documents(ko, en)

        assert response.findings[0].status == scenario["expected"], scenario["name"]
