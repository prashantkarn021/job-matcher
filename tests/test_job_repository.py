"""SqliteJobRepository tested against a real SQLite database kept in memory (or a temp file)."""
import numpy as np
import pytest

from collector.job_repository import SqliteJobRepository


def prepared_job(job_id=1, title="Data Intern", updated_at="2026-11-01", skills=("python",),
                 sections=("Python and SQL", "Docker")):
    return {
        "job_id": job_id, "company": "Acme", "title": title, "location": "Seattle, WA",
        "location_status": "us", "url": f"https://example.org/{job_id}",
        "description": "Work with Python.", "updated_at": updated_at, "skills": list(skills),
        "sections": [(text, np.full(384, float(i + 1), dtype="float32"))
                     for i, text in enumerate(sections)],
    }


@pytest.fixture
def repo():
    repository = SqliteJobRepository(":memory:")
    yield repository
    repository.close()


def test_saved_job_can_be_loaded_with_skills_and_vectors(repo):
    repo.save_board("acme", [prepared_job()], [], "2026-11-10T00:00:00", "test-model")
    jobs = repo.load_available_jobs()
    assert len(jobs) == 1
    job = jobs[0]
    assert job["title"] == "Data Intern" and job["company"] == "Acme"
    assert job["skills"] == ["python"]
    assert job["vectors"].shape == (2, 384)
    assert job["vectors"][1][0] == 2.0
    assert job["last_checked"] == "2026-11-10T00:00:00"
    assert job["model_name"] == "test-model"


def test_get_existing_returns_the_stored_update_times(repo):
    repo.save_board("acme", [prepared_job(1, updated_at="A"), prepared_job(2, updated_at="B")],
                    [], "t", "m")
    assert repo.get_existing("acme") == {1: "A", 2: "B"}
    assert repo.get_existing("other") == {}


def test_saving_the_same_job_again_updates_it_and_replaces_its_sections(repo):
    repo.save_board("acme", [prepared_job(1, title="Old", sections=("a", "b", "c"))], [], "t1", "m")
    repo.save_board("acme", [prepared_job(1, title="New", sections=("only one",))], [], "t2", "m")
    jobs = repo.load_available_jobs()
    assert len(jobs) == 1 and jobs[0]["title"] == "New"
    assert jobs[0]["vectors"].shape == (1, 384)


def test_unchanged_jobs_keep_their_vectors_and_get_a_new_check_time(repo):
    repo.save_board("acme", [prepared_job(1)], [], "t1", "m")
    repo.save_board("acme", [], [1], "t2", "m")
    job = repo.load_available_jobs()[0]
    assert job["last_checked"] == "t2"
    assert job["vectors"].shape == (2, 384)


def test_jobs_missing_from_the_latest_collection_are_hidden_not_deleted(repo):
    repo.save_board("acme", [prepared_job(1), prepared_job(2)], [], "t1", "m")
    repo.save_board("acme", [], [1], "t2", "m")
    assert [j["job_id"] for j in repo.load_available_jobs()] == [1]
    assert repo.get_existing("acme") == {1: "2026-11-01", 2: "2026-11-01"}   # job 2 still stored


def test_a_job_that_comes_back_is_available_again(repo):
    repo.save_board("acme", [prepared_job(1)], [], "t1", "m")
    repo.save_board("acme", [], [], "t2", "m")
    assert repo.load_available_jobs() == []
    repo.save_board("acme", [prepared_job(1)], [], "t3", "m")
    assert len(repo.load_available_jobs()) == 1


def test_other_boards_are_not_touched_when_one_board_is_saved(repo):
    repo.save_board("acme", [prepared_job(1)], [], "t1", "m")
    repo.save_board("beta", [prepared_job(1, title="Beta Intern")], [], "t1", "m")
    repo.save_board("acme", [], [], "t2", "m")
    assert [j["title"] for j in repo.load_available_jobs()] == ["Beta Intern"]


def test_last_success_times_are_recorded_per_board(repo):
    repo.save_board("acme", [], [], "t1", "m")
    repo.save_board("beta", [], [], "t2", "m")
    assert repo.last_success_times() == {"acme": "t1", "beta": "t2"}


def test_count_available(repo):
    repo.save_board("acme", [prepared_job(1), prepared_job(2)], [], "t", "m")
    assert repo.count_available() == 2


def test_a_failed_save_is_rolled_back_completely(repo):
    good = prepared_job(1)
    broken = prepared_job(2)
    del broken["sections"]                      # makes the save fail halfway
    with pytest.raises(KeyError):
        repo.save_board("acme", [good, broken], [], "t", "m")
    assert repo.load_available_jobs() == []     # not even the good job was saved
    assert repo.last_success_times() == {}


def test_database_file_and_folder_are_created_on_first_use(tmp_path):
    db_file = tmp_path / "data" / "jobs.db"
    repository = SqliteJobRepository(str(db_file))
    repository.save_board("acme", [prepared_job(1)], [], "t", "m")
    assert db_file.exists()
    assert len(SqliteJobRepository(str(db_file)).load_available_jobs()) == 1   # survives a restart
