import json

from collector.json_file_source import JsonFileJobSource


def test_returns_the_postings_of_a_known_board(tmp_path):
    path = tmp_path / "jobs.json"
    path.write_text(json.dumps({"acme": [{"id": 1}, {"id": 2}]}), encoding="utf-8")
    assert JsonFileJobSource(str(path)).fetch_jobs("acme") == [{"id": 1}, {"id": 2}]


def test_unknown_board_counts_as_failed(tmp_path):
    path = tmp_path / "jobs.json"
    path.write_text(json.dumps({"acme": []}), encoding="utf-8")
    assert JsonFileJobSource(str(path)).fetch_jobs("other") is None


def test_missing_file_counts_as_failed(tmp_path):
    assert JsonFileJobSource(str(tmp_path / "nope.json")).fetch_jobs("acme") is None


def test_broken_json_counts_as_failed(tmp_path):
    path = tmp_path / "jobs.json"
    path.write_text("{not json", encoding="utf-8")
    assert JsonFileJobSource(str(path)).fetch_jobs("acme") is None
