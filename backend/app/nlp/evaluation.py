from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

from app.nlp.extractor import get_skill_extractor
from app.nlp.taxonomy import SKILL_TAXONOMY


@dataclass(frozen=True, slots=True)
class EvaluationMetrics:
    samples: int
    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float
    recall: float
    f1_score: float


def evaluate_cases(cases: list[dict[str, Any]]) -> EvaluationMetrics:
    extractor = get_skill_extractor()
    known_skills = {definition.canonical_name for definition in SKILL_TAXONOMY}
    true_positives = false_positives = false_negatives = 0

    for case in cases:
        expected = set(case["expected_skills"])
        unknown = expected - known_skills
        if unknown:
            raise ValueError(f"Unknown expected skill labels in {case.get('id', '<unknown>')}: {sorted(unknown)}")
        predicted = {skill.canonical_name for skill in extractor.extract(case["description"])}
        true_positives += len(expected & predicted)
        false_positives += len(predicted - expected)
        false_negatives += len(expected - predicted)

    precision = true_positives / (true_positives + false_positives) if true_positives + false_positives else 0.0
    recall = true_positives / (true_positives + false_negatives) if true_positives + false_negatives else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return EvaluationMetrics(
        samples=len(cases),
        true_positives=true_positives,
        false_positives=false_positives,
        false_negatives=false_negatives,
        precision=round(precision, 4),
        recall=round(recall, 4),
        f1_score=round(f1, 4),
    )


def evaluate_file(path: Path | None = None) -> EvaluationMetrics:
    dataset_path = path or (
        Path(__file__).resolve().parents[2]
        / "tests"
        / "fixtures"
        / "skill_extraction_cases.json"
    )
    cases = json.loads(dataset_path.read_text(encoding="utf-8"))
    return evaluate_cases(cases)


def main() -> None:
    metrics = evaluate_file()
    print(json.dumps(metrics.__dict__ if hasattr(metrics, "__dict__") else {
        "samples": metrics.samples,
        "true_positives": metrics.true_positives,
        "false_positives": metrics.false_positives,
        "false_negatives": metrics.false_negatives,
        "precision": metrics.precision,
        "recall": metrics.recall,
        "f1_score": metrics.f1_score,
    }, indent=2))


if __name__ == "__main__":
    main()
