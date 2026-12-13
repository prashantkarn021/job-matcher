"""Security tests: the kind of checks a security reviewer would run.

  1. Untrusted DATA from outside (job postings, uploaded files, form fields) must not break us
  2. Output must be safe to show in a browser (no script injection)
  3. The resume is private: it must never be saved, logged or echoed
  4. Hostile input must not freeze or crash the program
  5. The web pages send safe browser headers
"""
import io
import logging
import time
from unittest.mock import Mock

import pytest

from collector.api_fetcher import GreenhouseJobSource
from collector.collection_coordinator import CollectionCoordinator
from collector.embedding_builder import SectionSplitter
from collector.job_repository import SqliteJobRepository
from collector.posting_cleaner import (
    BoilerplateRemover, HtmlTextExtractor, LocationClassifier, PostingCleaner,
)
from collector.skill_identifier import SkillIdentifier, load_skills
from core.models import SearchOutcome
from ranker.eligibility_filter import EligibilityFilter, default_rules, years_required
from ranker.hybrid_ranker import HybridRanker, SemanticScorer, SkillScorer
from ranker.match_explainer import MatchExplainer
from resume.resume_reader import PypdfTextExtractor, ResumeError, ResumeReader, ResumeTextCleaner
from services.matching_service import MatchingService
from tests.fakes import (
    InMemoryJobRepository, MockEmbedder, MockJobSource, MockTextExtractor, make_job, make_raw_job,
)
from web.app import create_app, parse_preferences

CANARY = "CANARY-9f3a-private-resume-text"
SCRIPT = '<script>alert("x")</script>'


def assert_fast(function, seconds=3.0):
    start = time.perf_counter()
    function()
    elapsed = time.perf_counter() - start
    assert elapsed < seconds, f"took {elapsed:.1f} seconds (limit {seconds})"


def result(**overrides):
    base = {
        "company": "Acme", "title": "Data Intern", "location": "Seattle, WA",
        "url": "https://example.org/jobs/1", "last_checked": "2026-11-10T00:00:00+00:00",
        "flags": [], "skill_score": 1.0, "semantic_score": 0.5, "final_score": 0.85,
        "matched_skills": ["python"], "missing_skills": [], "explanation": "Python matched.",
    }
    base.update(overrides)
    return base


def real_service(repo=None, resume_text=None, extractor=None):
    embedder = MockEmbedder()
    return MatchingService(
        job_reader=repo or InMemoryJobRepository(),
        resume_reader=ResumeReader(extractor or MockTextExtractor(resume_text or ""), SkillIdentifier({"python": ["python"]})),
        eligibility_filter=EligibilityFilter(default_rules()),
        ranker=HybridRanker(SkillScorer(), SemanticScorer(embedder, SectionSplitter(embedder))),
        explainer=MatchExplainer(),
    )


def post(client, data=b"%PDF-1.4 fake", filename="resume.pdf", **form):
    return client.post("/", data={"resume": (io.BytesIO(data), filename), **form},
                       content_type="multipart/form-data")


# ======================================================================
# 1) untrusted job data from outside
# ======================================================================
@pytest.mark.parametrize("url", [
    "javascript:alert(1)", "data:text/html,<script>alert(1)</script>", "file:///etc/passwd",
    "ftp://example.org/job", "//evil.example.org/job", " https://example.org/job", "vbscript:x", "",
])
def test_job_links_must_be_http_or_https(url):
    raw = make_raw_job()
    raw["absolute_url"] = url
    assert PostingCleaner().clean("acme", raw).reason == "invalid"


@pytest.mark.parametrize("field,value", [
    ("title", 123), ("title", ["Intern"]), ("content", 5), ("content", ["x"]), ("content", None),
    ("id", "abc"), ("id", None), ("absolute_url", 5), ("absolute_url", None),
])
def test_wrong_data_types_make_a_posting_invalid_but_never_crash(field, value):
    raw = make_raw_job()
    raw[field] = value
    assert PostingCleaner().clean("acme", raw).reason == "invalid"


@pytest.mark.parametrize("location", ["Seattle, WA", ["Seattle"], 5, None, {"name": 5}, {"name": None}, {}])
def test_a_strange_location_field_never_crashes_the_cleaner(location):
    raw = make_raw_job()
    raw["location"] = location
    assert PostingCleaner().clean("acme", raw).reason in {"kept", "not_us"}


@pytest.mark.parametrize("raw", ["just text", None, 42, ["a"], b"bytes"])
def test_a_posting_that_is_not_even_a_dictionary_is_invalid(raw):
    assert PostingCleaner().clean("acme", raw).reason == "invalid"


def test_odd_optional_fields_are_replaced_by_safe_values():
    raw = make_raw_job()
    raw["company_name"], raw["updated_at"] = 7, {"a": 1}
    record, reason = PostingCleaner().clean("acme", raw)
    assert reason == "kept" and record["company"] == "acme" and record["updated_at"] is None


def test_one_broken_posting_does_not_cost_the_whole_board():
    jobs = [make_raw_job(1), "garbage", None, {"id": "x"}, make_raw_job(2, "Data Intern")]
    embedder = MockEmbedder()
    repo = InMemoryJobRepository()
    coordinator = CollectionCoordinator(
        MockJobSource({"acme": jobs}), PostingCleaner(), SkillIdentifier({"python": ["python"]}),
        SectionSplitter(embedder), embedder, repo, sleep=lambda s: None, report=lambda *a: None)
    assert coordinator.collect_board("acme") == {"new_or_changed": 2, "unchanged": 0}


def test_the_source_returning_something_that_is_not_a_list_counts_as_failed():
    response = Mock(status_code=200)
    response.json.return_value = {"jobs": {"not": "a list"}}
    source = GreenhouseJobSource(http_get=Mock(return_value=response), sleep=Mock())
    assert source.fetch_jobs("acme") is None


# ---------- the board name goes into a web address, so it must be checked ----------
@pytest.mark.parametrize("board", ["../etc/passwd", "a/b", "a?x=1", "a b", "", "a#b", "a\nb", "a%2fb", None, 5])
def test_a_dangerous_board_name_is_never_requested(board):
    http_get = Mock()
    assert GreenhouseJobSource(http_get=http_get, sleep=Mock()).fetch_jobs(board) is None
    http_get.assert_not_called()


@pytest.mark.parametrize("board", ["stripe", "doordashusa", "door-dash_usa1", "A1"])
def test_normal_board_names_are_allowed(board):
    response = Mock(status_code=200)
    response.json.return_value = {"jobs": []}
    assert GreenhouseJobSource(http_get=Mock(return_value=response), sleep=Mock()).fetch_jobs(board) == []


def test_web_requests_always_have_a_timeout_and_keep_certificate_checking_on():
    response = Mock(status_code=200)
    response.json.return_value = {"jobs": []}
    http_get = Mock(return_value=response)
    GreenhouseJobSource(http_get=http_get, sleep=Mock()).fetch_jobs("acme")
    kwargs = http_get.call_args.kwargs
    assert kwargs["timeout"] > 0 and "verify" not in kwargs      # never verify=False


# ======================================================================
# 2) output safety: script injection and SQL injection
# ======================================================================
def test_script_tags_in_job_data_are_escaped_on_the_results_page():
    evil = result(title=SCRIPT, company=SCRIPT, location=SCRIPT, explanation=SCRIPT,
                  matched_skills=[SCRIPT], missing_skills=[SCRIPT])
    service = Mock()
    service.search.return_value = SearchOutcome([evil], 1, [(SCRIPT, 2)])
    page = post(create_app(service).test_client()).get_data(as_text=True)
    assert SCRIPT not in page
    assert "&lt;script&gt;" in page


def test_a_quote_in_a_link_cannot_break_out_of_the_html_attribute():
    evil = result(url='https://example.org/" onmouseover="alert(1)')
    service = Mock()
    service.search.return_value = SearchOutcome([evil], 1, [])
    page = post(create_app(service).test_client()).get_data(as_text=True)
    assert '" onmouseover="' not in page


def test_error_messages_do_not_reflect_what_the_user_typed():
    service = Mock()
    page = post(create_app(service).test_client(), graduation_year=SCRIPT).get_data(as_text=True)
    assert SCRIPT not in page


EVIL_SQL = "x'); DROP TABLE jobs; --"


def prepared(title=EVIL_SQL):
    import numpy as np
    return {"job_id": 1, "company": EVIL_SQL, "title": title, "location": EVIL_SQL,
            "location_status": "us", "url": "https://example.org/1", "description": EVIL_SQL,
            "updated_at": EVIL_SQL, "skills": [EVIL_SQL],
            "sections": [(EVIL_SQL, np.ones(384, dtype="float32"))]}


def test_sql_in_job_data_is_stored_as_plain_text_and_never_run():
    repo = SqliteJobRepository(":memory:")
    repo.save_board(EVIL_SQL, [prepared()], [], "t", "m")
    job = repo.load_available_jobs()[0]
    assert job["title"] == EVIL_SQL and job["skills"] == [EVIL_SQL]
    assert repo.count_available() == 1          # the jobs table still exists


def test_a_clever_board_name_cannot_read_other_boards():
    repo = SqliteJobRepository(":memory:")
    repo.save_board("acme", [prepared("Intern")], [], "t", "m")
    assert repo.get_existing("x' OR '1'='1") == {}
    assert repo.get_existing("acme' --") == {}
    assert list(repo.get_existing("acme")) == [1]


# ======================================================================
# 3) the resume is private
# ======================================================================
LONG_RESUME = (f"Alex Student {CANARY}\nBuilds software with Python. " + "Studies computer science and writes scripts. " * 12)


def test_the_resume_is_never_saved_logged_or_shown_back(tmp_path, monkeypatch, caplog):
    monkeypatch.chdir(tmp_path)                       # any stray file would land in tmp_path
    caplog.set_level(logging.DEBUG)
    repo = SqliteJobRepository(str(tmp_path / "jobs.db"))
    repo.save_board("acme", [prepared("Python Intern")], [], "t", "m")
    page = post(create_app(real_service(repo, LONG_RESUME)).test_client()).get_data(as_text=True)

    assert CANARY not in page                         # not echoed
    assert CANARY not in caplog.text                  # not logged
    for path in tmp_path.rglob("*"):                  # not written to the database or any other file
        if path.is_file():
            assert CANARY.encode() not in path.read_bytes(), f"resume text found in {path.name}"


def test_a_crash_never_puts_resume_text_in_the_page_or_the_log(caplog):
    caplog.set_level(logging.DEBUG)
    service = Mock()
    service.search.side_effect = RuntimeError(f"boom {CANARY}")
    page = post(create_app(service).test_client()).get_data(as_text=True)
    assert "PROCESSING_ERROR" in page
    assert CANARY not in page and CANARY not in caplog.text


def test_resume_error_messages_never_contain_resume_content():
    with pytest.raises(ResumeError) as error:
        PypdfTextExtractor().extract_text(b"%PDF-1.4 " + CANARY.encode())
    assert CANARY not in error.value.message and CANARY not in str(error.value)


# ======================================================================
# 4) upload attacks
# ======================================================================
def test_an_executable_renamed_to_pdf_is_refused(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    client = create_app(real_service(extractor=PypdfTextExtractor())).test_client()
    response = post(client, data=b"MZ\x90\x00\x03\x00" + b"\x00" * 100, filename="resume.pdf")
    assert response.status_code == 200 and b"NOT_PDF" in response.data


def test_a_pdf_header_with_a_garbage_body_is_refused_cleanly():
    client = create_app(real_service(extractor=PypdfTextExtractor())).test_client()
    response = post(client, data=b"%PDF-1.4\n" + b"\x00\xff" * 1000)
    assert response.status_code == 200 and b"UNREADABLE_PDF" in response.data


@pytest.mark.parametrize("name", ["../../evil.pdf", "a\x00b.pdf", "C:\\Windows\\x.pdf", "x" * 500 + ".pdf"])
def test_the_uploaded_file_name_is_never_used_to_touch_the_disk(tmp_path, monkeypatch, name):
    monkeypatch.chdir(tmp_path)
    client = create_app(real_service(extractor=PypdfTextExtractor())).test_client()
    post(client, data=b"%PDF-1.4 junk", filename=name)
    assert list(tmp_path.iterdir()) == []


def test_an_empty_file_name_means_no_file_was_chosen():
    response = post(create_app(Mock()).test_client(), data=b"", filename="")
    assert b"Please choose a PDF resume." in response.data


def test_far_too_many_places_in_the_form_are_cut_down():
    prefs = parse_preferences({"locations": ",".join(f"place{i}" for i in range(5000)) + "," + "x" * 5000})
    assert len(prefs.locations) == 10 and all(len(p) <= 80 for p in prefs.locations)


def test_one_very_long_place_name_is_cut_to_80_characters():
    assert parse_preferences({"locations": "y" * 5000}).locations == ["y" * 80]


# ======================================================================
# 5) hostile text must not freeze the program (regex denial of service)
# ======================================================================
def test_a_digit_followed_by_thousands_of_spaces_does_not_freeze_the_experience_check():
    assert_fast(lambda: years_required("experience 1" + " " * 50_000 + "x"))


def test_one_megabyte_of_numbers_is_checked_quickly():
    assert_fast(lambda: years_required("experience " + "1 " * 500_000))


def test_one_megabyte_of_odd_locations_is_classified_quickly():
    assert_fast(lambda: LocationClassifier().classify(", ZZ" * 250_000))
    assert_fast(lambda: LocationClassifier().classify("a" * 1_000_000))


def test_a_huge_posting_is_cleaned_quickly():
    assert_fast(lambda: HtmlTextExtractor().to_text("&lt;div&gt;" * 100_000 + "x"))
    big = "\n".join("Benefits" if i % 3 == 0 else f"line {i}" for i in range(100_000))
    assert_fast(lambda: BoilerplateRemover().strip_sections(big))


def test_skill_search_on_a_huge_text_is_fast():
    finder = SkillIdentifier(load_skills("config/skills.json"))
    assert_fast(lambda: finder.find_skills("python and c++ and sql " * 45_000))
    assert_fast(lambda: finder.find_skills("c" + "+" * 1_000_000))


def test_cleaning_a_huge_resume_is_fast():
    assert_fast(lambda: ResumeTextCleaner().clean(" " * 2_000_000 + "x"))


# ======================================================================
# 6) safe browser headers
# ======================================================================
@pytest.mark.parametrize("make_request", [
    lambda client: client.get("/"),
    lambda client: post(client, data=b"", filename=""),
    lambda client: post(client, data=b"x" * (5 * 1024 * 1024 + 10)),   # the 413 page
])
def test_every_page_sends_the_safe_headers(make_request):
    headers = make_request(create_app(Mock()).test_client()).headers
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["X-Frame-Options"] == "DENY"
    assert headers["Referrer-Policy"] == "no-referrer"
    assert headers["Cache-Control"] == "no-store"      # results come from a private resume


def test_debug_mode_is_off():
    assert create_app(Mock()).debug is False
