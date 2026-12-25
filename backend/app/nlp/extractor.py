from dataclasses import dataclass
from functools import lru_cache
from html.parser import HTMLParser
import re
import unicodedata

from app.nlp.taxonomy import SKILL_TAXONOMY, SkillDefinition, taxonomy_aliases

EXTRACTOR_VERSION = "spacy-phrase-rules-v1"
EXTRACTION_METHOD = "spacy_phrase_matcher"


class _TextExtractor(HTMLParser):
    _BLOCK_TAGS = {"br", "div", "li", "p", "section", "tr", "td", "h1", "h2", "h3", "h4"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._hidden_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript"}:
            self._hidden_depth += 1
        elif tag in self._BLOCK_TAGS and not self._hidden_depth:
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript"} and self._hidden_depth:
            self._hidden_depth -= 1
        elif tag in self._BLOCK_TAGS and not self._hidden_depth:
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        if not self._hidden_depth:
            self.parts.append(data)


def clean_description(description: str | None) -> str:
    if not description:
        return ""
    text = unicodedata.normalize("NFKC", description)
    text = re.sub(r"!?\[([^\]]*)\]\([^)]+\)", r"\1", text)
    parser = _TextExtractor()
    try:
        parser.feed(text)
        parser.close()
        text = "".join(parser.parts)
    except (AssertionError, ValueError):
        text = re.sub(r"<[^>]*>", " ", text)
    text = re.sub(r"(?i)\bhttps?://\S+|\bwww\.\S+", " ", text)
    text = re.sub(r"(?m)^\s*(?:[-*\u2022\u25aa\u25cf]+|\d+[.)])\s*", " ", text)
    text = re.sub(r"[`*_~|]+", " ", text)
    text = "".join(
        " " if unicodedata.category(char) == "Cc" and char not in "\n\t" else char
        for char in text
    )
    return re.sub(r"\s+", " ", text).strip()


@dataclass(frozen=True, slots=True)
class ExtractedSkill:
    canonical_name: str
    category: str
    matched_text: str
    confidence: float
    start_char: int
    end_char: int


@dataclass(frozen=True, slots=True)
class _Candidate:
    definition: SkillDefinition
    start_token: int
    end_token: int
    matched_text: str
    start_char: int
    end_char: int


class SkillExtractor:
    def __init__(self, taxonomy: tuple[SkillDefinition, ...] = SKILL_TAXONOMY) -> None:
        # Read-only analytics and saved searches do not need the NLP pipeline.
        import spacy
        from spacy.matcher import PhraseMatcher
        from spacy.tokens import Doc

        self.nlp = spacy.blank("en")
        self.matcher = PhraseMatcher(self.nlp.vocab, attr="LOWER")
        alias_definitions = taxonomy_aliases() if taxonomy is SKILL_TAXONOMY else self._make_alias_map(taxonomy)
        patterns: dict[str, list[Doc]] = {}
        self._label_definitions: dict[str, SkillDefinition] = {}
        for alias, definition in alias_definitions.items():
            doc = self.nlp.make_doc(alias)
            if not len(doc):
                continue
            label = f"skill::{definition.canonical_slug}"
            patterns.setdefault(label, []).append(doc)
            self._label_definitions[label] = definition
        for label, docs in patterns.items():
            self.matcher.add(label, docs)

    @staticmethod
    def _make_alias_map(
        taxonomy: tuple[SkillDefinition, ...],
    ) -> dict[str, SkillDefinition]:
        result: dict[str, SkillDefinition] = {}
        for definition in taxonomy:
            for alias in definition.all_aliases:
                normalized = alias.casefold()
                existing = result.get(normalized)
                if existing and existing.canonical_name != definition.canonical_name:
                    raise ValueError(f"Skill alias {alias!r} maps to multiple canonical skills")
                result[normalized] = definition
        return result

    def extract(self, description: str | None) -> list[ExtractedSkill]:
        cleaned = clean_description(description)
        if not cleaned:
            return []
        doc = self.nlp.make_doc(cleaned)
        candidates: list[_Candidate] = []
        for match_id, start, end in self.matcher(doc):
            span = doc[start:end]
            candidates.append(
                _Candidate(
                    definition=self._label_definitions[self.nlp.vocab.strings[match_id]],
                    start_token=start,
                    end_token=end,
                    matched_text=span.text,
                    start_char=span.start_char,
                    end_char=span.end_char,
                )
            )

        selected: list[_Candidate] = []
        seen_canonical: set[str] = set()
        for candidate in sorted(
            candidates,
            key=lambda item: (-(item.end_token - item.start_token), item.start_token, item.definition.canonical_name),
        ):
            canonical = candidate.definition.canonical_name
            if canonical in seen_canonical:
                continue
            if any(
                candidate.start_token < existing.end_token
                and existing.start_token < candidate.end_token
                for existing in selected
            ):
                continue
            selected.append(candidate)
            seen_canonical.add(canonical)

        selected.sort(key=lambda item: (item.start_token, item.end_token))
        return [
            ExtractedSkill(
                canonical_name=item.definition.canonical_name,
                category=item.definition.category,
                matched_text=item.matched_text,
                confidence=1.0,
                start_char=item.start_char,
                end_char=item.end_char,
            )
            for item in selected
        ]


@lru_cache(maxsize=1)
def get_skill_extractor() -> SkillExtractor:
    return SkillExtractor()
