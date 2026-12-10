"""The composition root builds the real objects. We only build them, we never run the AI model."""
import sys

from collector.collection_coordinator import CollectionCoordinator
from collector.job_repository import SqliteJobRepository
from services.matching_service import MatchingService
import bootstrap


def test_the_company_list_in_the_repo_is_valid():
    boards = bootstrap.load_company_boards()
    assert len(boards) >= 1 and all(isinstance(b, str) for b in boards)


def test_the_skills_file_in_the_repo_is_valid():
    finder = bootstrap.build_skill_identifier()
    assert "python" in finder.find_skills("We use Python and SQL")


def test_the_collector_is_wired_with_the_real_parts(tmp_path):
    coordinator, repository = bootstrap.build_collection_coordinator(str(tmp_path / "jobs.db"))
    assert isinstance(coordinator, CollectionCoordinator)
    assert isinstance(repository, SqliteJobRepository)
    assert coordinator.needs_refresh(["acme"]) is True      # empty database


def test_the_matching_service_is_wired_without_loading_the_model(tmp_path):
    service = bootstrap.build_matching_service(str(tmp_path / "jobs.db"), warm_up=False)
    assert isinstance(service, MatchingService)
    assert "sentence_transformers" not in sys.modules       # the heavy library was not imported


def test_the_database_path_can_be_set_with_an_environment_variable(monkeypatch):
    monkeypatch.setenv("JOBMATCHER_DB", "/data/custom.db")
    assert bootstrap.database_path() == "/data/custom.db"
