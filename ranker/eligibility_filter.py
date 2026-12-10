"""Eligibility Filter: removes jobs that do not fit the student.

Open/Closed Principle: every check is its own EligibilityRule class. To add a new check
you write a new rule and add it to the list in bootstrap.py. EligibilityFilter is not edited.
"""
import re

from collector.posting_cleaner import UNCERTAIN
from core.interfaces import EligibilityRule
from core.models import RuleResult

YEARS_LIMIT = 3   # drop jobs asking for this many years of experience or more
YEARS_PATTERN = re.compile(r"(\d{1,2})\s*\+?\s*(?:-|to)?\s*(?:\d{1,2})?\s*years?", re.IGNORECASE)
YEAR = re.compile(r"\b(20[2-3]\d)\b")
TITLE_PHD = re.compile(r"\bph\.?d\b|\bdoctoral\b", re.IGNORECASE)
TITLE_MASTERS = re.compile(r"\bmaster['’]?s\b", re.IGNORECASE)


def title_needs_advanced_degree(title):
    """True for titles like "PhD Intern" or "Master's Data Scientist"."""
    return bool(TITLE_PHD.search(title) or TITLE_MASTERS.search(title))


def mentions_advanced_degree(description):
    """A line about a degree that names Master's/PhD but not Bachelor's."""
    for line in description.split("\n"):
        low = line.lower()
        if "degree" in low and re.search(r"master|ph\.?d", low) and "bachelor" not in low:
            return True
    return False


def years_required(description):
    """Smallest "N years" figure found on lines that talk about experience (0 if none)."""
    numbers = []
    for line in description.split("\n"):
        if "experience" in line.lower():
            numbers += [int(m.group(1)) for m in YEARS_PATTERN.finditer(line)]
    return min(numbers) if numbers else 0


def graduation_years_mentioned(description):
    years = set()
    for line in description.split("\n"):
        if re.search(r"graduat|class of", line, re.IGNORECASE):
            years.update(int(y) for y in YEAR.findall(line))
    return years


class LocationRule(EligibilityRule):
    """Drops jobs outside the places the student typed. Warns when the location is unclear."""

    def evaluate(self, job, preferences):
        if not self._location_ok(job, preferences.locations, preferences.remote):
            return RuleResult.drop()
        if job["location_status"] == UNCERTAIN:
            return RuleResult.warn("location_unclear")
        return RuleResult.ok()

    @staticmethod
    def _location_ok(job, wanted, remote_ok):
        # An empty wanted list means "anywhere in the US".
        if not wanted:
            return True
        text = job["location"].lower()
        if any(place.lower() in text for place in wanted):
            return True
        if job["location_status"] == UNCERTAIN:
            return True    # country unknown: keep it, flagged as unclear
        return remote_ok and "remote" in text


class ExperienceYearsRule(EligibilityRule):
    """Drops jobs that ask for many years of experience."""

    def __init__(self, limit=YEARS_LIMIT):
        self._limit = limit

    def evaluate(self, job, preferences):
        if years_required(job["description"]) >= self._limit:
            return RuleResult.drop()
        return RuleResult.ok()


class GraduationYearRule(EligibilityRule):
    """Only a warning: the posting mentions graduation years that do not include yours."""

    def evaluate(self, job, preferences):
        years = graduation_years_mentioned(job["description"])
        if preferences.graduation_year and years and preferences.graduation_year not in years:
            return RuleResult.warn("graduation_year_differs")
        return RuleResult.ok()


class AdvancedDegreeRule(EligibilityRule):
    """The project is for bachelor's students: drop Master's/PhD titles, warn on text mentions."""

    def evaluate(self, job, preferences):
        if title_needs_advanced_degree(job["title"]):
            return RuleResult.drop()
        if mentions_advanced_degree(job["description"]):
            return RuleResult.warn("advanced_degree_mentioned")
        return RuleResult.ok()


class EligibilityFilter:
    def __init__(self, rules):
        self._rules = list(rules)

    def filter(self, jobs, preferences):
        """Return copies of the suitable jobs, each with a "flags" list of warnings."""
        suitable = []
        for job in jobs:
            flags = []
            keep = True
            for rule in self._rules:
                result = rule.evaluate(job, preferences)
                if not result.keep:
                    keep = False
                    break
                if result.flag:
                    flags.append(result.flag)
            if keep:
                job = dict(job)
                job["flags"] = flags
                suitable.append(job)
        return suitable


def default_rules():
    """The rules used by the real app. The order decides the order of the warnings."""
    return [LocationRule(), ExperienceYearsRule(), GraduationYearRule(), AdvancedDegreeRule()]
