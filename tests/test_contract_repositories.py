"""Contract tests: the REAL repository (SQLite) and the FAKE one used in other tests must behave
the same. If the fake drifted away from the real thing, many other tests would prove nothing.
Each test below runs twice: once for SQLite, once for the in-memory fake."""
import numpy as np
import pytest

from collector.job_repository import SqliteJobRepository
from tests.fakes import InMemoryJobRepository


@pytest.fixture(params=["sqlite", "in_memory"])
def repo(request):
    if request.param == "sqlite":
        repository = SqliteJobRepository(":memory:")
        yield repository
        repository.close()
    else:
        yield InMemoryJobRepository()


def job(job_id=1, title="Data Intern", updated_at="v1", skills=("python",), sections=("one", "two")):
    return {
        "job_id": job_id, "company": "Acme", "title": title, "location": "Seattle, WA",
        "location_status": "us", "url": f"https://example.org/{job_id}", "description": "d",
        "updated_at": updated_at, "skills": list(skills),
        "sections": [(t, np.full(384, float(i + 1), dtype="float32")) for i, t in enumerate(sections)],
    }


def titles(repository):
    return sorted(j["title"] for j in repository.load_available_jobs())


def test_a_saved_job_comes_back_with_its_data(repo):
    repo.save_board("acme", [job()], [], "t1", "model-x")
    (loaded,) = repo.load_available_jobs()
    assert loaded["title"] == "Data Intern" and loaded["company"] == "Acme"
    assert loaded["skills"] == ["python"] and loaded["last_checked"] == "t1"
    assert loaded["vectors"].shape == (2, 384) and loaded["vectors"][1][0] == 2.0


def test_existing_jobs_are_reported_with_their_update_time(repo):
    repo.save_board("acme", [job(1, updated_at="A"), job(2, updated_at="B")], [], "t", "m")
    assert repo.get_existing("acme") == {1: "A", 2: "B"}
    assert repo.get_existing("other") == {}


def test_saving_again_replaces_the_job_and_its_sections(repo):
    repo.save_board("acme", [job(1, title="Old", sections=("a", "b", "c"))], [], "t1", "m")
    repo.save_board("acme", [job(1, title="New", sections=("only",))], [], "t2", "m")
    (loaded,) = repo.load_available_jobs()
    assert loaded["title"] == "New" and loaded["vectors"].shape == (1, 384)


def test_unchanged_jobs_keep_their_vectors_and_get_a_new_check_time(repo):
    repo.save_board("acme", [job(1)], [], "t1", "m")
    repo.save_board("acme", [], [1], "t2", "m")
    (loaded,) = repo.load_available_jobs()
    assert loaded["last_checked"] == "t2" and loaded["vectors"].shape == (2, 384)


def test_jobs_that_vanish_are_hidden_but_remembered(repo):
    repo.save_board("acme", [job(1, title="A"), job(2, title="B")], [], "t1", "m")
    repo.save_board("acme", [], [1], "t2", "m")
    assert titles(repo) == ["A"]
    assert set(repo.get_existing("acme")) == {1, 2}


def test_a_job_that_comes_back_is_visible_again(repo):
    repo.save_board("acme", [job(1)], [], "t1", "m")
    repo.save_board("acme", [], [], "t2", "m")
    assert titles(repo) == []
    repo.save_board("acme", [job(1)], [], "t3", "m")
    assert titles(repo) == ["Data Intern"]


def test_boards_do_not_affect_each_other(repo):
    repo.save_board("acme", [job(1, title="Acme job")], [], "t1", "m")
    repo.save_board("beta", [job(1, title="Beta job")], [], "t1", "m")
    repo.save_board("acme", [], [], "t2", "m")
    assert titles(repo) == ["Beta job"]


def test_last_success_is_remembered_per_board(repo):
    repo.save_board("acme", [], [], "t1", "m")
    repo.save_board("beta", [], [], "t2", "m")
    assert repo.last_success_times() == {"acme": "t1", "beta": "t2"}


def test_a_new_repository_is_empty(repo):
    assert repo.load_available_jobs() == [] and repo.last_success_times() == {}
