"""Small data classes passed between the modules."""
from dataclasses import dataclass, field
from typing import NamedTuple, Optional


@dataclass
class Preferences:
    """What the student typed on the form."""
    locations: list = field(default_factory=list)
    remote: bool = True
    graduation_year: Optional[int] = None


@dataclass
class ResumeProfile:
    """What we learned from the resume. It only lives in memory."""
    text: str
    skills: list = field(default_factory=list)


@dataclass
class RuleResult:
    """The answer of one eligibility rule for one job."""
    keep: bool = True
    flag: Optional[str] = None

    @classmethod
    def ok(cls):
        return cls()

    @classmethod
    def drop(cls):
        return cls(keep=False)

    @classmethod
    def warn(cls, flag):
        return cls(keep=True, flag=flag)


@dataclass
class SearchOutcome:
    """Everything the results page needs."""
    results: list
    suitable_count: int
    skill_gaps: list


class CleanResult(NamedTuple):
    """Answer of the posting cleaner: a clean job record, or None plus the reason."""
    record: Optional[dict]
    reason: str
