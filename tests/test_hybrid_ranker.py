from unittest.mock import Mock

import numpy as np
import pytest

from collector.embedding_builder import SectionSplitter
from core.models import ResumeProfile
from ranker.hybrid_ranker import HybridRanker, SemanticScorer, SkillScorer
from tests.fakes import MockEmbedder, make_job


# ---------- SkillScorer ----------
def test_all_skills_of_a_big_posting_matched_gives_one():
    result = SkillScorer().score(["a", "b", "c", "d"], ["a", "b", "c"])
    assert result.score == 1.0 and result.matched == ["a", "b", "c"] and result.missing == []


def test_part_of_the_skills_matched():
    result = SkillScorer().score(["python"], ["python", "sql", "docker", "aws"])
    assert result.score == 0.25
    assert result.matched == ["python"] and result.missing == ["aws", "docker", "sql"]


def test_a_posting_with_one_skill_is_scored_as_if_it_had_three():
    assert SkillScorer().score(["llm"], ["llm"]).score == pytest.approx(1 / 3)


def test_the_minimum_number_of_skills_can_be_changed():
    assert SkillScorer(min_job_skills=1).score(["llm"], ["llm"]).score == 1.0


def test_a_posting_without_skills_scores_zero_and_is_flagged():
    result = SkillScorer().score(["python"], [])
    assert result.score == 0.0 and result.no_skills is True


def test_duplicate_skills_in_a_posting_count_once():
    assert SkillScorer().score(["a"], ["a", "a", "b", "c"]).score == pytest.approx(1 / 3)


# ---------- SemanticScorer ----------
def test_identical_vectors_have_similarity_one():
    v = np.array([[1.0, 0.0]])
    assert SemanticScorer.score(v, v) == pytest.approx(1.0)


def test_opposite_vectors_are_counted_as_zero():
    assert SemanticScorer.score(np.array([[1.0, 0.0]]), np.array([[-1.0, 0.0]])) == 0.0


def test_the_best_matching_pair_of_sections_counts():
    resume = np.array([[1.0, 0.0], [0.0, 1.0]])
    job = np.array([[0.0, 1.0], [0.6, 0.8]])
    assert SemanticScorer.score(resume, job) == pytest.approx(1.0)


def test_a_job_without_vectors_scores_zero():
    assert SemanticScorer.score(np.array([[1.0, 0.0]]), np.zeros((0, 2))) == 0.0


def test_resume_text_is_split_and_embedded():
    embedder = MockEmbedder()
    scorer = SemanticScorer(embedder, SectionSplitter(embedder))
    vectors = scorer.embed_resume("python sql\ndocker")
    assert vectors.shape == (1, 384) and embedder.embed_calls == 1


# ---------- HybridRanker ----------
def stub_semantic(scores):
    """A fake SemanticScorer that returns the given scores one after another."""
    semantic = Mock()
    semantic.embed_resume.return_value = "resume-vectors"
    semantic.score.side_effect = list(scores)
    return semantic


def test_final_score_is_seventy_percent_skills_plus_thirty_percent_meaning():
    ranker = HybridRanker(SkillScorer(), stub_semantic([0.5]))
    job = make_job(skills=["a", "b", "c", "d"], flags=[])
    result = ranker.rank(ResumeProfile("text", ["a", "b"]), [job])[0]
    assert result["skill_score"] == 0.5 and result["semantic_score"] == 0.5
    assert result["final_score"] == pytest.approx(0.7 * 0.5 + 0.3 * 0.5)


def test_jobs_are_sorted_from_best_to_worst():
    ranker = HybridRanker(SkillScorer(), stub_semantic([0.1, 0.9, 0.5]))
    jobs = [make_job(title=t, flags=[], skills=["a", "b", "c"]) for t in ("low", "high", "mid")]
    titles = [r["title"] for r in ranker.rank(ResumeProfile("text", []), jobs)]
    assert titles == ["high", "mid", "low"]


def test_only_top_n_results_are_returned():
    ranker = HybridRanker(SkillScorer(), stub_semantic([0.1, 0.2, 0.3]))
    jobs = [make_job(title=str(i), flags=[]) for i in range(3)]
    assert len(ranker.rank(ResumeProfile("text", []), jobs, top_n=2)) == 2


def test_the_weights_can_be_changed():
    ranker = HybridRanker(SkillScorer(), stub_semantic([0.9, 0.1]), skill_weight=1.0, semantic_weight=0.0)
    jobs = [make_job(title="first", skills=["a", "b", "c"], flags=[]),
            make_job(title="second", skills=["a", "b", "c"], flags=[])]
    result = ranker.rank(ResumeProfile("text", ["a", "b", "c"]), jobs)
    assert [r["final_score"] for r in result] == [1.0, 1.0]


def test_a_job_without_listed_skills_gets_a_warning():
    ranker = HybridRanker(SkillScorer(), stub_semantic([0.4]))
    result = ranker.rank(ResumeProfile("text", ["python"]), [make_job(skills=[], flags=["location_unclear"])])[0]
    assert result["flags"] == ["location_unclear", "no_skills_listed"]
    assert result["skill_score"] == 0.0


def test_the_result_has_everything_the_page_needs():
    ranker = HybridRanker(SkillScorer(), stub_semantic([0.4]))
    result = ranker.rank(ResumeProfile("text", ["python"]), [make_job(flags=[])])[0]
    assert set(result) == {"company", "title", "location", "url", "last_checked", "flags",
                           "skill_score", "semantic_score", "final_score",
                           "matched_skills", "missing_skills"}


def test_with_the_mock_embedder_a_job_that_shares_words_with_the_resume_wins():
    embedder = MockEmbedder()
    ranker = HybridRanker(SkillScorer(), SemanticScorer(embedder, SectionSplitter(embedder)))
    close = make_job(title="close", skills=[], description="python data pipelines", flags=[])
    far = make_job(title="far", skills=[], description="cooking pasta recipes", flags=[])
    result = ranker.rank(ResumeProfile("I build python data pipelines", []), [far, close])
    assert [r["title"] for r in result] == ["close", "far"]
    assert result[0]["semantic_score"] > result[1]["semantic_score"]
