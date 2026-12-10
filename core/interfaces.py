"""Abstractions ("plug shapes") the rest of the project depends on.

High-level classes (the coordinator, the matching service, the ranker) only know
these interfaces. The real tools (Greenhouse, MiniLM, SQLite, pypdf) are plugged in
from the outside, in bootstrap.py. Tests plug in fakes instead.
"""
from abc import ABC, abstractmethod


class JobSource(ABC):
    """Where raw job postings come from (Greenhouse, a JSON file, Adzuna later...)."""

    @abstractmethod
    def fetch_jobs(self, board):
        """Return a list of raw job dicts for one company board, or None if it failed."""


class TokenCounter(ABC):
    """Counts how many word pieces (tokens) a text has."""

    @abstractmethod
    def count_tokens(self, text):
        """Return the number of tokens in text."""


class Embedder(ABC):
    """Turns pieces of text into vectors (lists of numbers that stand for meaning)."""

    @property
    @abstractmethod
    def model_name(self):
        """Name saved with each job, so we know which model made its vectors."""

    @abstractmethod
    def embed(self, sections):
        """Return a (len(sections), N) array: one normalized vector per section."""


class SkillFinder(ABC):
    """Finds known skills mentioned in a text."""

    @abstractmethod
    def find_skills(self, text):
        """Return a sorted list of skill names found in text."""


class JobReader(ABC):
    """The read-only side of the job store (what the website needs)."""

    @abstractmethod
    def load_available_jobs(self):
        """Return all available jobs, each with its skills and a matrix of vectors."""


class JobWriter(ABC):
    """The write side of the job store (what the collector needs)."""

    @abstractmethod
    def get_existing(self, board):
        """Return {job_id: updated_at} for jobs already stored for this board."""

    @abstractmethod
    def save_board(self, board, prepared, unchanged_ids, checked_at, model_name):
        """Save one company's results as one all-or-nothing batch."""

    @abstractmethod
    def last_success_times(self):
        """Return {board: ISO time of its last successful collection}."""


class ResumeTextExtractor(ABC):
    """Pulls plain text out of a resume file (pypdf today, OCR tomorrow)."""

    @abstractmethod
    def extract_text(self, pdf_bytes):
        """Return the text found in the file; raise ResumeError if it cannot be read."""


class EligibilityRule(ABC):
    """One check used by the eligibility filter (location, years, degree...)."""

    @abstractmethod
    def evaluate(self, job, preferences):
        """Return a RuleResult: keep the job, drop it, or keep it with a warning."""
