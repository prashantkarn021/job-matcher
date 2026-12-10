"""MatchingService tested two ways: with Mock collaborators (who is called, in which order)
and with real classes plugged together with fakes for the outside world."""
from unittest.mock import Mock

import pytest

from collector.skill_identifier import SkillIdentifier
from core.models import Preferences, ResumeProfile
from ranker.eligibility_filter import EligibilityFilter, default_rules
from ranker.hybrid_ranker import HybridRanker, SemanticScorer, SkillScorer
from ranker.match_explainer import MatchExplainer
from collector.embedding_builder import SectionSplitter
from resume.resume_reader import ResumeError, ResumeReader
from services.matching_service import MatchingService
from tests.fakes import InMemoryJobRepository, MockEmbedder, MockTextExtractor, make_job

RESUME = ("Alex Student studies computer science and builds python and sql tools. "
          "Projects include a study planner and a housing price model. "
          "Worked as a technical assistant writing scripts to clean data and build reports. " * 2)


def make_mocks():
    mocks = Mock()
    mocks.resume_reader.read.return_value = ResumeProfile("resume text", ["python"])
    mocks.job_reader.load_available_jobs.return_value = ["job1", "job2"]
    mocks.eligibility_filter.filter.return_value = ["job1"]
    mocks.ranker.rank.return_value = [{"missing_skills": ["docker", "sql"]},
                                      {"missing_skills": ["docker"]}]
    mocks.explainer.explain_all.side_effect = lambda results, top_n: results
    service = MatchingService(mocks.job_reader, mocks.resume_reader, mocks.eligibility_filter,
                              mocks.ranker, mocks.explainer)
    return service, mocks


def test_the_service_calls_its_helpers_in_the_right_order():
    service, mocks = make_mocks()
    preferences = Preferences(locations=["Seattle"])
    service.search(b"pdf", preferences)
    names = [c[0] for c in mocks.mock_calls]
    assert names == ["resume_reader.read", "job_reader.load_available_jobs",
                     "eligibility_filter.filter", "ranker.rank", "explainer.explain_all"]
    mocks.resume_reader.read.assert_called_once_with(b"pdf")
    mocks.eligibility_filter.filter.assert_called_once_with(["job1", "job2"], preferences)


def test_the_outcome_counts_suitable_jobs_and_skill_gaps():
    service, _ = make_mocks()
    outcome = service.search(b"pdf", Preferences())
    assert outcome.suitable_count == 1 and len(outcome.results) == 2
    assert outcome.skill_gaps == [("docker", 2), ("sql", 1)]


def test_when_no_job_is_suitable_nothing_is_ranked():
    service, mocks = make_mocks()
    mocks.eligibility_filter.filter.return_value = []
    outcome = service.search(b"pdf", Preferences())
    assert outcome.results == [] and outcome.suitable_count == 0
    mocks.ranker.rank.assert_not_called()


def test_an_unreadable_resume_stops_everything_before_the_database_is_read():
    service, mocks = make_mocks()
    mocks.resume_reader.read.side_effect = ResumeError("NOT_PDF", "nope")
    with pytest.raises(ResumeError):
        service.search(b"pdf", Preferences())
    mocks.job_reader.load_available_jobs.assert_not_called()


def test_the_ranker_keeps_twenty_jobs_by_default():
    service, mocks = make_mocks()
    service.search(b"pdf", Preferences())
    assert mocks.ranker.rank.call_args.kwargs["top_n"] == 20


def test_the_whole_pipeline_works_with_real_classes_and_fakes_for_the_outside_world():
    embedder = MockEmbedder()
    repo = InMemoryJobRepository()
    repo.jobs[("acme", 1)] = {**make_job(title="Python Data Intern", skills=["python", "sql"],
                                        description="python sql data tools", job_id=1), "available": 1}
    repo.jobs[("acme", 2)] = {**make_job(title="Cooking Intern", skills=["cooking"],
                                        description="pasta recipes", job_id=2), "available": 1}
    skills = SkillIdentifier({"python": ["python"], "sql": ["sql"]})
    service = MatchingService(
        job_reader=repo,
        resume_reader=ResumeReader(MockTextExtractor(RESUME), skills),
        eligibility_filter=EligibilityFilter(default_rules()),
        ranker=HybridRanker(SkillScorer(), SemanticScorer(embedder, SectionSplitter(embedder))),
        explainer=MatchExplainer(),
    )
    outcome = service.search(b"%PDF-fake", Preferences())
    assert outcome.suitable_count == 2
    assert outcome.results[0]["title"] == "Python Data Intern"
    assert "python" in outcome.results[0]["explanation"]
    assert ("cooking", 1) in outcome.skill_gaps
