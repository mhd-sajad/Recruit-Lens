"""
Skill Taxonomy Module

Loads the curated O*NET-backed technology taxonomy (8,700+ skills across 130+ families),
handles canonicalization of aliases, pattern-based phrase matching with boundary guards,
and relation-based skill inference (e.g. Django implies Python).
"""

import json
import logging
import re
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_TAXONOMY_PATH = Path(__file__).resolve().parent.parent / "data" / "skills_taxonomy.json"

# Ambiguity stop-list: generic English nouns/verbs that cause false positive extraction in JDs
AMBIGUOUS_SKILL_STOPLIST: set[str] = {
    "vision",
    "maintenance",
    "email",
    "medical",
    "dental",
    "impact",
    "posting",
    "analyze",
    "labeling",
    "ordering",
    "training",
    "productivity",
    "tiktok",
}

# "The rest of the team" and "excel in this role" are not skills.
ORDINARY_WORD = re.compile(r"(?!REST\b)(?i:rest)\b|excel (?:in|at)\b")

# Programming language context regex for disambiguating "Go"
GO_CONTEXT_REGEX = re.compile(
    r"(?:"
    r"\bgolang\b|"
    r"\bgo\s+(?:programming|language|developer|engineer|backend|dev|code)\b|"
    r"\b(?:programming|language|backend|experience\s+with|proficient\s+in|knowledge\s+of|developed\s+in)\s+go\b|"
    r"\b(?:python|java|c\+\+|rust|ruby|scala|kotlin|typescript|javascript|c#|php)[\s,/]+go\b|"
    r"\bgo[\s,/]+(?:python|java|c\+\+|rust|ruby|scala|kotlin|typescript|javascript|c#|php)\b"
    r")",
    re.IGNORECASE,
)


class SkillTaxonomy:
    """Production skill taxonomy supporting canonical alias resolution and inference."""

    _instance: "SkillTaxonomy | None" = None

    def __init__(self, taxonomy_path: Path | str | None = None) -> None:
        if taxonomy_path is None:
            taxonomy_path = DEFAULT_TAXONOMY_PATH
        self.taxonomy_path = Path(taxonomy_path)

        self._canonical_skills: dict[str, dict[str, Any]] = {}
        self._alias_map: dict[str, str] = {}
        self._inference_map: dict[str, list[dict[str, Any]]] = {}
        self._patterns: list[re.Pattern[str]] = []

        self._load_taxonomy()
        self._compile_matchers()

    @classmethod
    def get_instance(cls, taxonomy_path: Path | str | None = None) -> "SkillTaxonomy":
        """Singleton accessor for in-memory taxonomy."""
        if cls._instance is None:
            cls._instance = SkillTaxonomy(taxonomy_path)
        return cls._instance

    def _load_taxonomy(self) -> None:
        if self.taxonomy_path.exists():
            try:
                with open(self.taxonomy_path, encoding="utf-8") as f:
                    data = json.load(f)
                for item in data.get("skills", []):
                    canon = item["canonical_name"]
                    self._canonical_skills[canon.lower()] = item
                self._alias_map = data.get("alias_to_canonical", {})
                self._inference_map = data.get("inference_relations", {})
                logger.info(
                    "Loaded %d skills from %s", len(self._canonical_skills), self.taxonomy_path
                )
                return
            except Exception as e:
                logger.warning("Failed to load taxonomy from %s: %e", self.taxonomy_path, e)

        # Minimal fallback
        self._canonical_skills = {
            "python": {"canonical_name": "Python", "family": "Programming Languages"},
            "javascript": {"canonical_name": "JavaScript", "family": "Programming Languages"},
            "kubernetes": {"canonical_name": "Kubernetes", "family": "DevOps & Cloud"},
            "docker": {"canonical_name": "Docker", "family": "DevOps & Cloud"},
        }
        self._alias_map = {
            "py": "Python",
            "python": "Python",
            "js": "JavaScript",
            "javascript": "JavaScript",
            "k8s": "Kubernetes",
            "kubernetes": "Kubernetes",
            "docker": "Docker",
        }

    def _compile_matchers(self) -> None:
        """
        Pre-compile regex matchers using batched alternations sorted by length descending
        so multi-word phrases match before substrings.
        """
        sorted_aliases = sorted(self._alias_map.keys(), key=len, reverse=True)
        short_keep = {"c#", "c++", "r", "go", "js", "ts", "py", "ui", "ux", "ai", "ml", "dl", "db"}
        # O*NET has products named Puff, Fear or Tax. A single word that is not a well-known
        # skill is only recognised when a recruiter types it, never picked out of a sentence.
        known = {
            a
            for i in self._canonical_skills.values()
            if i.get("hot_technology")
            for a in i["aliases"]
        } | {a for a, c in self._alias_map.items() if a != c.lower()}
        filtered_aliases = [
            a
            for a in sorted_aliases
            if a in short_keep or (len(a) > 2 and (not a.isalpha() or a in known))
        ]

        # Separate special characters that need custom lookarounds
        # A word boundary does not work next to a sign, as in C++ or .NET.
        special_aliases = [a for a in filtered_aliases if not (a[0].isalnum() and a[-1].isalnum())]
        standard_aliases = [a for a in filtered_aliases if a not in special_aliases]

        self._patterns = []
        for sa in special_aliases:
            escaped = re.escape(sa)
            self._patterns.append(re.compile(rf"(?<!\w){escaped}(?!\w)", re.IGNORECASE))

        # Group standard aliases into chunks of 200 for fast batched matching
        chunk_size = 200
        for i in range(0, len(standard_aliases), chunk_size):
            chunk = standard_aliases[i : i + chunk_size]
            escaped_chunk = [re.escape(a) for a in chunk]
            pattern_str = r"\b(?:" + "|".join(escaped_chunk) + r")\b"
            self._patterns.append(re.compile(pattern_str, re.IGNORECASE))

    @property
    def total_skills(self) -> int:
        return len(self._canonical_skills)

    def canonicalize(self, raw_name: str) -> str | None:
        """Resolve a raw skill string to canonical form."""
        cleaned = raw_name.strip().lower()
        return self._alias_map.get(cleaned)

    def get_family(self, canonical_name: str) -> str:
        """Return the category family of a skill."""
        item = self._canonical_skills.get(canonical_name.lower())
        if item:
            return str(item.get("family", "General Technology"))
        return "General Technology"

    def get_inferred_skills(self, canonical_name: str) -> list[tuple[str, float]]:
        """Return list of (inferred_skill_name, confidence) based on taxonomy relations."""
        norm = canonical_name.lower()
        relations = self._inference_map.get(norm, [])
        return [(r["skill"], float(r["confidence"])) for r in relations]

    def extract_skills_from_text(self, text: str) -> list[dict[str, Any]]:
        """
        Extract all taxonomy-recognized skills from free text with match spans and canonical names.
        """
        if not text.strip():
            return []

        matched_skills: dict[str, dict[str, Any]] = {}

        for pattern in self._patterns:
            for match in pattern.finditer(text):
                matched_text = match.group()
                canon = self._alias_map.get(matched_text.lower())
                if not canon:
                    continue

                norm_canon = canon.lower()
                m_lower = matched_text.lower()

                # 1. Ambiguity stop-list filter: reject generic non-technical words
                if norm_canon in AMBIGUOUS_SKILL_STOPLIST or m_lower in AMBIGUOUS_SKILL_STOPLIST:
                    continue

                if ORDINARY_WORD.match(text, match.start()):
                    continue

                # 2. Context rule for Go programming language
                if norm_canon == "go" or m_lower == "go":
                    if not GO_CONTEXT_REGEX.search(text):
                        continue

                span = match.span()

                if norm_canon not in matched_skills:
                    matched_skills[norm_canon] = {
                        "skill": canon,
                        "family": self.get_family(canon),
                        "first_matched_text": matched_text,
                        "occurrences": 1,
                        "spans": [span],
                    }
                else:
                    matched_skills[norm_canon]["occurrences"] += 1
                    matched_skills[norm_canon]["spans"].append(span)

        return list(matched_skills.values())
