"""The Flask pages tested with a fake MatchingService (no model, no database, no real PDF)."""
import io
from unittest.mock import Mock

import pytest

from core.models import Preferences, SearchOutcome
from resume.resume_reader import ResumeError
from web.app import create_app, parse_preferences


def one_result():
    return {
        "company": "Acme", "title": "Data Intern", "location": "Seattle, WA",
        "url": "https://example.org/jobs/1", "last_checked": "2026-11-10T00:00:00+00:00",
        "flags": [], "skill_score": 1.0, "semantic_score": 0.5, "final_score": 0.85,
        "matched_skills": ["python"], "missing_skills": [], "explanation": "Python matched.",
    }


@pytest.fixture
def service():
    mock = Mock()
    mock.search.return_value = SearchOutcome(results=[one_result()], suitable_count=4,
                                             skill_gaps=[("docker", 1)])
    return mock


@pytest.fixture
def client(service):
    return create_app(service).test_client()


def upload(client, **form):
    data = {"resume": (io.BytesIO(b"%PDF-1.4 fake"), "resume.pdf"), **form}
    return client.post("/", data=data, content_type="multipart/form-data")


# ---------- GET ----------
def test_front_page_shows_the_form(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Find matches" in response.data and b'name="resume"' in response.data


def test_front_page_has_no_degree_question(client):
    assert b'name="degree"' not in client.get("/").data


# ---------- POST: problems ----------
def test_posting_without_a_file_shows_a_message(client, service):
    response = client.post("/", data={}, content_type="multipart/form-data")
    assert b"Please choose a PDF resume." in response.data
    service.search.assert_not_called()


def test_a_bad_graduation_year_is_refused(client, service):
    response = upload(client, graduation_year="20x8")
    assert b"graduation year as 4 digits" in response.data
    service.search.assert_not_called()


def test_an_unreadable_resume_shows_its_error_code(client, service):
    service.search.side_effect = ResumeError("NOT_PDF", "That is not a PDF.")
    response = upload(client)
    assert b"NOT_PDF: That is not a PDF." in response.data


def test_an_unexpected_crash_shows_a_friendly_processing_error(client, service):
    service.search.side_effect = RuntimeError("model exploded")
    response = upload(client)
    assert b"PROCESSING_ERROR" in response.data
    assert b"model exploded" not in response.data


def test_no_suitable_jobs_shows_a_message(client, service):
    service.search.return_value = SearchOutcome(results=[], suitable_count=0, skill_gaps=[])
    assert b"No suitable jobs found." in upload(client).data


def test_a_file_over_five_megabytes_is_refused(client):
    big = io.BytesIO(b"%PDF" + b"0" * (5 * 1024 * 1024 + 10))
    response = client.post("/", data={"resume": (big, "big.pdf")}, content_type="multipart/form-data")
    assert response.status_code == 413 and b"TOO_LARGE" in response.data


# ---------- POST: success ----------
def test_good_upload_shows_the_results_page(client):
    response = upload(client)
    assert response.status_code == 200
    page = response.data.decode()
    assert "Data Intern" in page and "Acme" in page and "Python matched." in page
    assert "4 jobs passed" in page
    assert "docker: asked for in 1 of 1 jobs" in page


def test_the_form_choices_are_passed_to_the_service(client, service):
    upload(client, locations="California, New York", remote="on", graduation_year="2028")
    pdf_bytes, preferences = service.search.call_args.args
    assert pdf_bytes == b"%PDF-1.4 fake"
    assert preferences == Preferences(locations=["California", "New York"], remote=True,
                                      graduation_year=2028)


def test_an_unchecked_remote_box_means_no_remote(client, service):
    upload(client)
    assert service.search.call_args.args[1].remote is False


# ---------- parse_preferences ----------
def test_parse_preferences_splits_and_trims_locations():
    prefs = parse_preferences({"locations": " Seattle ,, Austin ", "remote": "on"})
    assert prefs.locations == ["Seattle", "Austin"] and prefs.remote is True


def test_parse_preferences_allows_an_empty_graduation_year():
    assert parse_preferences({}).graduation_year is None


@pytest.mark.parametrize("bad", ["abcd", "202", "20288", "2o28"])
def test_parse_preferences_rejects_bad_years(bad):
    with pytest.raises(ValueError):
        parse_preferences({"graduation_year": bad})
