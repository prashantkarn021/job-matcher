"""Composition root: the ONE place that chooses the real tools and plugs them together.

Everything else in the project only knows interfaces (core/interfaces.py).
To swap a tool (another model, another database, another job source) you change
a line here, nothing else.
"""
import os
from pathlib import Path

from collector.api_fetcher import GreenhouseJobSource
from collector.collection_coordinator import CollectionCoordinator
from collector.config_loader import load_tokens
from collector.embedding_builder import MiniLMEmbedder, SectionSplitter
from collector.job_repository import SqliteJobRepository
from collector.posting_cleaner import PostingCleaner
from collector.skill_identifier import SkillIdentifier, load_skills
from ranker.eligibility_filter import EligibilityFilter, default_rules
from ranker.hybrid_ranker import HybridRanker, SemanticScorer, SkillScorer
from ranker.match_explainer import MatchExplainer
from resume.resume_reader import PypdfTextExtractor, ResumeReader
from services.matching_service import MatchingService

BASE_DIR = Path(__file__).resolve().parent
COMPANIES_FILE = BASE_DIR / "config" / "companies.json"
SKILLS_FILE = BASE_DIR / "config" / "skills.json"


def database_path():
    """data/jobs.db by default. A Docker container can point JOBMATCHER_DB at a volume."""
    return os.environ.get("JOBMATCHER_DB", str(BASE_DIR / "data" / "jobs.db"))


def load_company_boards():
    return load_tokens(str(COMPANIES_FILE))


def build_skill_identifier():
    return SkillIdentifier(load_skills(str(SKILLS_FILE)))


def build_collection_coordinator(db_path=None):
    """Return (coordinator, repository) wired with the real tools."""
    repository = SqliteJobRepository(db_path or database_path())
    embedder = MiniLMEmbedder()
    coordinator = CollectionCoordinator(
        source=GreenhouseJobSource(),
        cleaner=PostingCleaner(),
        skills=build_skill_identifier(),
        splitter=SectionSplitter(embedder),
        embedder=embedder,
        writer=repository,
    )
    return coordinator, repository


def build_matching_service(db_path=None, warm_up=True):
    """Return a MatchingService wired with the real tools."""
    embedder = MiniLMEmbedder()
    if warm_up:
        embedder.warm_up()   # load the model now, not during the first search
    splitter = SectionSplitter(embedder)
    skills = build_skill_identifier()
    return MatchingService(
        job_reader=SqliteJobRepository(db_path or database_path()),
        resume_reader=ResumeReader(PypdfTextExtractor(), skills),
        eligibility_filter=EligibilityFilter(default_rules()),
        ranker=HybridRanker(SkillScorer(), SemanticScorer(embedder, splitter)),
        explainer=MatchExplainer(),
    )
