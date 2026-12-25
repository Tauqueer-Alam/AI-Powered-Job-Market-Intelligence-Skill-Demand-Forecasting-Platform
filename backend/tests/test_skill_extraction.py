import json
from pathlib import Path

from app.nlp.evaluation import evaluate_cases, evaluate_file
from app.nlp.extractor import SkillExtractor, clean_description
from app.nlp.taxonomy import CATEGORY_NAMES, SKILL_TAXONOMY


FIXTURE_PATH = Path(__file__).parent / "fixtures" / "skill_extraction_cases.json"


def test_description_cleaner_preserves_skill_punctuation_and_removes_markup() -> None:
    cleaned = clean_description(
        "<p>Build with <strong>C++</strong>, C#, .NET, Node.js and Postgre.</p>"
        "<script>FakeSkill</script> [FastAPI](https://example.test)"
    )

    assert "C++" in cleaned
    assert "C#" in cleaned
    assert ".NET" in cleaned
    assert "Node.js" in cleaned
    assert "FastAPI" in cleaned
    assert "FakeSkill" not in cleaned
    assert "https://" not in cleaned


def test_aliases_normalize_and_duplicate_mentions_are_deduplicated() -> None:
    extractor = SkillExtractor()
    extracted = extractor.extract("ML and Machine Learning; NLP (Natural Language Processing), JS, Postgre.")

    assert [skill.canonical_name for skill in extracted] == [
        "Machine Learning",
        "Natural Language Processing",
        "JavaScript",
        "PostgreSQL",
    ]
    assert all(skill.confidence == 1.0 for skill in extracted)
    assert all(skill.start_char < skill.end_char for skill in extracted)


def test_taxonomy_covers_required_categories_and_has_unique_aliases() -> None:
    assert {skill.category for skill in SKILL_TAXONOMY} == set(CATEGORY_NAMES)
    SkillExtractor()


def test_manual_label_evaluation_reports_measured_fixture_metrics() -> None:
    cases = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    metrics = evaluate_cases(cases)
    assert metrics.samples == 29
    assert metrics.true_positives == 78
    assert metrics.false_positives == 0
    assert metrics.false_negatives == 0
    assert metrics.precision == 1.0
    assert metrics.recall == 1.0
    assert metrics.f1_score == 1.0
    assert evaluate_file(FIXTURE_PATH) == metrics
