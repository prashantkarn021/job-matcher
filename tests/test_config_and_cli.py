"""The company list file and the command line (collector/cli.py)."""
import json

import pytest

import bootstrap
from collector import cli
from collector.collection_coordinator import CollectionCoordinator
from collector.config_loader import load_tokens
from collector.embedding_builder import SectionSplitter
from collector.job_repository import SqliteJobRepository
from collector.posting_cleaner import PostingCleaner
from collector.skill_identifier import SkillIdentifier
from tests.fakes import MockEmbedder, MockJobSource, make_raw_job


# ---------- config_loader ----------
def write(tmp_path, content):
    path = tmp_path / "companies.json"
    path.write_text(content, encoding="utf-8")
    return str(path)


def test_a_good_company_list_is_read(tmp_path):
    assert load_tokens(write(tmp_path, json.dumps(["stripe", "figma"]))) == ["stripe", "figma"]


def test_a_missing_company_file_gives_a_clear_error(tmp_path):
    with pytest.raises(RuntimeError, match="Could not read"):
        load_tokens(str(tmp_path / "missing.json"))


def test_a_broken_company_file_gives_a_clear_error(tmp_path):
    with pytest.raises(RuntimeError, match="Could not read"):
        load_tokens(write(tmp_path, "[not json"))


@pytest.mark.parametrize("content", ['{"a": 1}', '"stripe"', "[1, 2]", '["ok", 5]', "null"])
def test_a_company_file_that_is_not_a_list_of_names_is_refused(tmp_path, content):
    with pytest.raises(RuntimeError, match="must be a JSON list of strings"):
        load_tokens(write(tmp_path, content))


# ---------- command line ----------
@pytest.fixture
def wired_cli(monkeypatch):
    """The command line, wired to fakes instead of the internet and the AI model."""
    embedder = MockEmbedder()
    source = MockJobSource({"acme": [make_raw_job(1), make_raw_job(2, "Data Intern")]})
    repo = SqliteJobRepository(":memory:")
    coordinator = CollectionCoordinator(
        source, PostingCleaner(), SkillIdentifier({"python": ["python"]}), SectionSplitter(embedder),
        embedder, repo, sleep=lambda s: None)
    monkeypatch.setattr(bootstrap, "build_collection_coordinator", lambda: (coordinator, repo))
    monkeypatch.setattr(bootstrap, "load_company_boards", lambda: ["acme"])
    return source, embedder


def test_the_command_collects_and_reports_the_job_count(wired_cli, capsys):
    cli.main([])
    out = capsys.readouterr().out
    assert "acme" in out and "available jobs in database: 2" in out


def test_if_needed_collects_the_first_time_and_skips_when_data_is_fresh(wired_cli, capsys):
    source, _ = wired_cli
    cli.main(["--if-needed"])
    assert source.calls == ["acme"]
    cli.main(["--if-needed"])
    assert source.calls == ["acme"]                          # not asked again
    assert "Data is fresh enough, nothing to do." in capsys.readouterr().out


def test_full_processes_every_job_again(wired_cli):
    _, embedder = wired_cli
    cli.main([])
    calls = embedder.embed_calls
    cli.main([])
    assert embedder.embed_calls == calls                     # normal run: nothing changed
    cli.main(["--full"])
    assert embedder.embed_calls > calls                      # --full: embedded again


def test_an_unknown_option_is_refused(wired_cli):
    with pytest.raises(SystemExit):
        cli.main(["--nonsense"])
