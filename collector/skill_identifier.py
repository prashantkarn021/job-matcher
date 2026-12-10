"""Skill Identifier: finds known skills (and their other spellings) in a text."""
import json
import re

from core.interfaces import SkillFinder


def load_skills(path="config/skills.json"):
    """Read the skills file: {canonical name: [synonyms]}."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            skills = json.load(f)
    except (OSError, json.JSONDecodeError) as err:
        raise RuntimeError(f"Could not read {path}: {err}")
    if not isinstance(skills, dict):
        raise RuntimeError(f"{path} must be a JSON object")
    return skills


class SkillIdentifier(SkillFinder):
    """Used for job postings AND for resumes, so both sides use the same skill list."""

    def __init__(self, skills):
        self._patterns = self._build_patterns(skills)

    @staticmethod
    def _term_pattern(term):
        # A term written with a capital letter must match exactly (React, Excel);
        # an all-lowercase term matches in any case.
        escaped = re.escape(term)
        if term != term.lower():
            return "(?-i:" + escaped + ")"
        return escaped

    @classmethod
    def _build_patterns(cls, skills):
        """One regex per skill, matching any listed spelling as a whole word."""
        patterns = {}
        for name, synonyms in skills.items():
            terms = sorted(set(synonyms), key=len, reverse=True)
            joined = "|".join(cls._term_pattern(t) for t in terms)
            patterns[name] = re.compile(
                r"(?<![A-Za-z0-9+#])(?:" + joined + r")(?![A-Za-z0-9+#])",
                re.IGNORECASE,
            )
        return patterns

    def find_skills(self, text):
        """Return the sorted list of canonical skill names mentioned in text."""
        return sorted(name for name, pattern in self._patterns.items() if pattern.search(text))
