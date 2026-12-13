"""Property-based tests: instead of a few hand-picked examples, the library invents hundreds of
random (and nasty) inputs and we check rules that must ALWAYS be true."""
from unittest.mock import Mock

from hypothesis import given, strategies as st

from collector.embedding_builder import SectionSplitter
from collector.posting_cleaner import HtmlTextExtractor, LocationClassifier, NON_US, PostingCleaner, UNCERTAIN, US
from collector.skill_identifier import SkillIdentifier
from core.models import Preferences, ResumeProfile
from ranker.eligibility_filter import EligibilityFilter, default_rules, years_required
from ranker.hybrid_ranker import HybridRanker, SkillScorer
from resume.resume_reader import ResumeTextCleaner
from tests.fakes import MockEmbedder, make_job

SKILLS = ["python", "sql", "java", "docker", "aws", "react", "git", "linux"]
anything = st.one_of(st.none(), st.integers(), st.floats(allow_nan=False), st.text(max_size=40),
                     st.lists(st.text(max_size=5), max_size=3),
                     st.dictionaries(st.text(max_size=5), st.text(max_size=5), max_size=3))


@given(anything)
def test_html_to_text_accepts_anything_without_crashing(value):
    assert isinstance(HtmlTextExtractor().to_text(value), str)


@given(st.text())
def test_a_location_is_always_classified_as_one_of_three_things(text):
    assert LocationClassifier().classify(text) in {US, UNCERTAIN, NON_US}


@given(st.text())
def test_years_required_is_always_a_small_non_negative_whole_number(text):
    value = years_required(text)
    assert isinstance(value, int) and 0 <= value <= 99


@given(st.text())
def test_found_skills_are_sorted_unique_and_from_the_known_list(text):
    found = SkillIdentifier({name: [name] for name in SKILLS}).find_skills(text)
    assert found == sorted(set(found)) and set(found) <= set(SKILLS)


@given(st.lists(st.sampled_from(SKILLS)), st.lists(st.sampled_from(SKILLS)))
def test_skill_score_rules_always_hold(resume_skills, job_skills):
    score, matched, missing, no_skills = SkillScorer().score(resume_skills, job_skills)
    job_set = set(job_skills)
    assert 0.0 <= score <= 1.0
    assert set(matched) | set(missing) == job_set and not set(matched) & set(missing)
    assert no_skills == (not job_set)


@given(st.lists(st.tuples(st.lists(st.sampled_from(SKILLS), max_size=6), st.floats(0, 1)), max_size=15),
       st.integers(1, 20))
def test_ranking_is_sorted_bounded_and_follows_the_formula(jobs_and_meaning, top_n):
    semantic = Mock()
    semantic.embed_resume.return_value = "vectors"
    semantic.score.side_effect = [meaning for _skills, meaning in jobs_and_meaning]
    jobs = [make_job(skills=skills, flags=[]) for skills, _meaning in jobs_and_meaning]
    results = HybridRanker(SkillScorer(), semantic).rank(ResumeProfile("text", ["python", "sql"]), jobs, top_n)
    scores = [r["final_score"] for r in results]
    assert scores == sorted(scores, reverse=True)
    assert len(results) <= top_n and all(0.0 <= s <= 1.0 + 1e-9 for s in scores)
    for r in results:
        assert abs(r["final_score"] - (0.7 * r["skill_score"] + 0.3 * r["semantic_score"])) < 1e-9


@given(st.text(), st.integers(1, 12))
def test_splitting_keeps_every_word_in_order_and_respects_the_limit(text, limit):
    sections = SectionSplitter(MockEmbedder(), max_tokens=limit).split(text)
    assert "\n".join(sections).split() == text.split()
    assert all(len(section.split()) <= limit for section in sections)


@given(st.text())
def test_cleaning_a_resume_twice_changes_nothing_more(text):
    cleaner = ResumeTextCleaner()
    once = cleaner.clean(text)
    assert cleaner.clean(once) == once


raw_postings = st.one_of(
    anything,
    st.fixed_dictionaries({}, optional={key: anything for key in
        ["id", "title", "absolute_url", "content", "location", "updated_at", "company_name"]}),
)


@given(raw_postings)
def test_the_cleaner_never_crashes_and_only_keeps_safe_records(raw):
    record, reason = PostingCleaner().clean("acme", raw)
    assert reason in {"invalid", "not_student", "not_us", "kept"}
    assert (record is not None) == (reason == "kept")
    if record:
        assert record["url"].startswith(("https://", "http://"))
        assert isinstance(record["job_id"], int) and isinstance(record["title"], str)
        assert isinstance(record["company"], str) and record["description"]


@given(st.lists(st.tuples(st.text(max_size=30), st.text(max_size=30)), max_size=12))
def test_the_eligibility_filter_only_removes_jobs_and_keeps_their_order(pairs):
    jobs = [make_job(title=t, location=loc, description="Work with python.", job_id=i)
            for i, (t, loc) in enumerate(pairs)]          # every job gets its own unique id
    flt = EligibilityFilter(default_rules())
    kept = flt.filter(jobs, Preferences())
    ids = [k["job_id"] for k in kept]
    assert ids == sorted(ids) and set(ids) <= {j["job_id"] for j in jobs}      # order kept, nothing invented
    assert all(isinstance(k["flags"], list) for k in kept)
    assert [k["job_id"] for k in flt.filter(kept, Preferences())] == ids         # filtering again changes nothing
