"""The CollectionCoordinator tested WITHOUT internet, WITHOUT the AI model and WITHOUT a real DB.
We plug in MockJobSource, MockEmbedder and InMemoryJobRepository instead (Dependency Inversion)."""
from datetime import datetime, timedelta, timezone

import pytest

from collector.collection_coordinator import CollectionCoordinator
from collector.embedding_builder import SectionSplitter
from collector.job_repository import SqliteJobRepository
from collector.posting_cleaner import PostingCleaner
from collector.skill_identifier import SkillIdentifier
from tests.fakes import InMemoryJobRepository, MockEmbedder, MockJobSource, make_raw_job

NOW = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)


def make_coordinator(jobs_by_board, repo=None, embedder=None, clock=lambda: NOW):
    repo = repo or InMemoryJobRepository()
    embedder = embedder or MockEmbedder()
    source = MockJobSource(jobs_by_board)
    coordinator = CollectionCoordinator(
        source=source,
        cleaner=PostingCleaner(),
        skills=SkillIdentifier({"python": ["python"], "sql": ["sql"], "docker": ["docker"]}),
        splitter=SectionSplitter(embedder),
        embedder=embedder,
        writer=repo,
        clock=clock,
        sleep=lambda _seconds: None,       # no waiting in tests
        report=lambda *args: None,         # no printing in tests
    )
    return coordinator, source, repo, embedder


def three_jobs():
    return [
        make_raw_job(1, "Software Engineering Intern", "Seattle, WA"),
        make_raw_job(2, "Account Executive", "Seattle, WA"),          # not a student job
        make_raw_job(3, "Data Intern", "Berlin, Germany"),            # not in the US
    ]


def test_only_student_jobs_in_the_us_are_saved():
    coordinator, _, repo, _ = make_coordinator({"acme": three_jobs()})
    assert coordinator.collect_board("acme") == {"new_or_changed": 1, "unchanged": 0}
    saved = repo.load_available_jobs()
    assert [j["title"] for j in saved] == ["Software Engineering Intern"]


def test_saved_job_has_skills_vectors_and_the_model_name():
    coordinator, _, repo, _ = make_coordinator({"acme": three_jobs()})
    coordinator.collect_board("acme")
    job = repo.load_available_jobs()[0]
    assert job["skills"] == ["docker", "python", "sql"]
    assert job["vectors"].shape[1] == 384
    assert job["model_name"] == "mock-embedder"


def test_second_run_skips_unchanged_jobs_and_does_not_embed_again():
    coordinator, _, repo, embedder = make_coordinator({"acme": three_jobs()})
    coordinator.collect_board("acme")
    calls_after_first_run = embedder.embed_calls
    result = coordinator.collect_board("acme")
    assert result == {"new_or_changed": 0, "unchanged": 1}
    assert embedder.embed_calls == calls_after_first_run


def test_a_changed_job_is_processed_again():
    jobs = {"acme": [make_raw_job(1, updated_at="v1")]}
    coordinator, source, repo, _ = make_coordinator(jobs)
    coordinator.collect_board("acme")
    source._jobs["acme"] = [make_raw_job(1, updated_at="v2", body="Now it needs Docker too.")]
    assert coordinator.collect_board("acme") == {"new_or_changed": 1, "unchanged": 0}
    assert "docker" in repo.load_available_jobs()[0]["skills"]


def test_full_mode_processes_everything_again():
    coordinator, _, _, embedder = make_coordinator({"acme": three_jobs()})
    coordinator.collect_board("acme")
    calls = embedder.embed_calls
    assert coordinator.collect_board("acme", full=True) == {"new_or_changed": 1, "unchanged": 0}
    assert embedder.embed_calls == calls + 1


def test_a_job_without_an_update_time_is_always_processed():
    raw = make_raw_job(1)
    raw["updated_at"] = None
    coordinator, _, _, _ = make_coordinator({"acme": [raw]})
    coordinator.collect_board("acme")
    assert coordinator.collect_board("acme") == {"new_or_changed": 1, "unchanged": 0}


def test_a_failed_request_returns_none_and_saves_nothing():
    coordinator, _, repo, _ = make_coordinator({})      # the source does not know "acme"
    assert coordinator.collect_board("acme") is None
    assert repo.save_calls == 0 and repo.last_success_times() == {}


def test_a_failed_request_keeps_the_old_records():
    coordinator, source, repo, _ = make_coordinator({"acme": three_jobs()})
    coordinator.collect_board("acme")
    del source._jobs["acme"]                              # Greenhouse is "down" now
    assert coordinator.collect_board("acme") is None
    assert len(repo.load_available_jobs()) == 1           # nothing was hidden or deleted


def test_a_job_that_disappears_from_the_board_becomes_unavailable():
    coordinator, source, repo, _ = make_coordinator({"acme": three_jobs()})
    coordinator.collect_board("acme")
    source._jobs["acme"] = []                             # a valid answer: zero jobs
    coordinator.collect_board("acme")
    assert repo.load_available_jobs() == []


def test_collect_all_goes_on_after_one_board_crashes():
    jobs = {"bad": RuntimeError("boom"), "good": three_jobs()}
    coordinator, source, repo, _ = make_coordinator(jobs)
    summary = coordinator.collect_all(["bad", "good"])
    assert summary["bad"] is None
    assert summary["good"] == {"new_or_changed": 1, "unchanged": 0}
    assert source.calls == ["bad", "good"]
    assert len(repo.load_available_jobs()) == 1


def test_collect_all_reports_a_failed_board_as_none():
    coordinator, _, _, _ = make_coordinator({"good": three_jobs()})
    summary = coordinator.collect_all(["missing", "good"])
    assert summary["missing"] is None and summary["good"] is not None


def test_collect_all_waits_between_boards():
    pauses = []
    coordinator, _, _, _ = make_coordinator({"a": [], "b": []})
    coordinator._sleep = pauses.append
    coordinator.collect_all(["a", "b"])
    assert pauses == [1, 1]


# ---------- needs_refresh ----------
def test_refresh_is_needed_when_a_board_was_never_collected():
    coordinator, _, _, _ = make_coordinator({"acme": []})
    assert coordinator.needs_refresh(["acme"]) is True


def test_refresh_is_not_needed_right_after_collecting():
    coordinator, _, _, _ = make_coordinator({"acme": []})
    coordinator.collect_board("acme")
    assert coordinator.needs_refresh(["acme"]) is False


def test_refresh_is_needed_when_the_data_is_older_than_six_hours():
    repo = InMemoryJobRepository()
    repo.log["acme"] = (NOW - timedelta(hours=7)).isoformat()
    coordinator, _, _, _ = make_coordinator({"acme": []}, repo=repo)
    assert coordinator.needs_refresh(["acme"]) is True
    assert coordinator.needs_refresh(["acme"], max_age_hours=8) is False


def test_refresh_is_needed_if_just_one_of_the_boards_is_old():
    repo = InMemoryJobRepository()
    repo.log["fresh"] = NOW.isoformat()
    repo.log["old"] = (NOW - timedelta(hours=10)).isoformat()
    coordinator, _, _, _ = make_coordinator({}, repo=repo)
    assert coordinator.needs_refresh(["fresh", "old"]) is True


# ---------- the same coordinator with the REAL SQLite repository ----------
def test_coordinator_works_with_the_real_sqlite_repository():
    repo = SqliteJobRepository(":memory:")
    coordinator, _, _, _ = make_coordinator({"acme": three_jobs()}, repo=repo)
    coordinator.collect_board("acme")
    jobs = repo.load_available_jobs()
    assert len(jobs) == 1 and jobs[0]["vectors"].shape[1] == 384
    assert coordinator.collect_board("acme") == {"new_or_changed": 0, "unchanged": 1}
