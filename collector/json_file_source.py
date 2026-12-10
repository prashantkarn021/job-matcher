"""A second job source that reads postings from a local JSON file.

It exists to show the Open/Closed Principle: a new source is a NEW class, and the
CollectionCoordinator does not change. It also lets the app run offline (demo, Docker).
File format: {"board name": [raw posting, raw posting, ...], ...}
"""
import json

from core.interfaces import JobSource


class JsonFileJobSource(JobSource):
    def __init__(self, path):
        self._path = path

    def fetch_jobs(self, board):
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return None
        jobs = data.get(board) if isinstance(data, dict) else None
        return jobs if isinstance(jobs, list) else None
