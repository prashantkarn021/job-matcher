import re
import time
import requests

from core.interfaces import JobSource

BASE_URL = "https://boards-api.greenhouse.io/v1/boards/{token}/jobs"
VALID_BOARD = re.compile(r"[A-Za-z0-9_-]+")


class GreenhouseJobSource(JobSource):

    def __init__(self, retries=3, timeout=15, http_get=requests.get, sleep=time.sleep):
        self._retries = retries
        self._timeout = timeout
        self._http_get = http_get
        self._sleep = sleep

    def fetch_jobs(self, board):
        """Return the list of raw job dicts for one board, or None if it failed."""
        if not isinstance(board, str) or not VALID_BOARD.fullmatch(board):
            print(f"[{board}] invalid board name, skipping")
            return None
        
        url = BASE_URL.format(token=board)
        for attempt in range(1, self._retries + 1):
            try:
                response = self._http_get(url, params={"content": "true"}, timeout=self._timeout)
                if response.status_code == 404:
                    print(f"[{board}] board not found (404), skipping")
                    return None  # wrong token, retrying will not help
                response.raise_for_status()
                
                jobs = response.json()["jobs"]
                if not isinstance(jobs, list):
                    raise ValueError("'jobs' is not a list")
                return jobs
            except (requests.RequestException, ValueError, KeyError) as err:
                print(f"[{board}] attempt {attempt} failed: {err}")
                self._sleep(2 * attempt)
        return None
