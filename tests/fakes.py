"""Fake ("mock") versions of the outside world, used by the tests.

Nothing here calls the internet, the AI model, or a real database file:
  MockJobSource          - stands in for the Greenhouse API
  MockEmbedder           - stands in for the MiniLM model (fake but deterministic vectors)
  MockTextExtractor      - stands in for pypdf
  InMemoryJobRepository  - stands in for SQLite
Because the real classes only depend on the interfaces in core/interfaces.py,
these fakes can be plugged in anywhere the real ones go (Liskov Substitution).
"""
import html
import zlib

import numpy as np

from core.interfaces import (
    Embedder, JobReader, JobSource, JobWriter, ResumeTextExtractor, TokenCounter,
)

VECTOR_SIZE = 384


class MockEmbedder(Embedder, TokenCounter):
    """Turns words into a fixed vector: texts that share words get similar vectors."""

    def __init__(self):
        self.embed_calls = 0
        self.embedded_sections = []

    @property
    def model_name(self):
        return "mock-embedder"

    def count_tokens(self, text):
        return len(text.split())

    def embed(self, sections):
        self.embed_calls += 1
        self.embedded_sections.extend(sections)
        if not sections:
            return np.zeros((0, VECTOR_SIZE), dtype="float32")
        return np.vstack([self._vector(s) for s in sections])

    @staticmethod
    def _vector(text):
        vector = np.zeros(VECTOR_SIZE, dtype="float32")
        for word in text.lower().split():
            vector[zlib.crc32(word.encode("utf-8")) % VECTOR_SIZE] += 1.0
        norm = np.linalg.norm(vector)
        return vector / norm if norm else vector


class MockJobSource(JobSource):
    """Returns the postings it was given. A board it does not know counts as "request failed"."""

    def __init__(self, jobs_by_board):
        self._jobs = jobs_by_board
        self.calls = []

    def fetch_jobs(self, board):
        self.calls.append(board)
        result = self._jobs.get(board)
        if isinstance(result, Exception):
            raise result
        return result


class MockTextExtractor(ResumeTextExtractor):
    def __init__(self, text):
        self._text = text

    def extract_text(self, pdf_bytes):
        return self._text


class InMemoryJobRepository(JobReader, JobWriter):
    """Same behavior as the SQLite repository, but only a Python dict."""

    def __init__(self):
        self.jobs = {}          # (board, job_id) -> record
        self.log = {}           # board -> last success time
        self.save_calls = 0

    def get_existing(self, board):
        return {job_id: rec["updated_at"] for (b, job_id), rec in self.jobs.items() if b == board}

    def save_board(self, board, prepared, unchanged_ids, checked_at, model_name):
        self.save_calls += 1
        for job in prepared:
            vectors = np.vstack([v for _text, v in job["sections"]]) if job["sections"] \
                else np.zeros((0, VECTOR_SIZE), dtype="float32")
            record = {k: v for k, v in job.items() if k != "sections"}
            record.update(vectors=vectors, last_checked=checked_at, model_name=model_name,
                          available=1)
            self.jobs[(board, job["job_id"])] = record
        for job_id in unchanged_ids:
            self.jobs[(board, job_id)]["last_checked"] = checked_at
            self.jobs[(board, job_id)]["available"] = 1
        seen = {job["job_id"] for job in prepared} | set(unchanged_ids)
        for (b, job_id), record in self.jobs.items():
            if b == board and job_id not in seen:
                record["available"] = 0
        self.log[board] = checked_at

    def last_success_times(self):
        return dict(self.log)

    def load_available_jobs(self):
        return [dict(rec) for rec in self.jobs.values() if rec["available"] == 1]


# ---------- builders for test data ----------
def make_raw_job(job_id=1, title="Software Engineering Intern", location="Seattle, WA",
                 body="Python and SQL experience. Build data tools with Docker.",
                 updated_at="2026-11-01T10:00:00-04:00", company="Acme"):
    """A posting shaped like the Greenhouse API answer (the HTML is escaped, like the real one)."""
    return {
        "id": job_id,
        "title": title,
        "absolute_url": f"https://example.org/jobs/{job_id}",
        "location": {"name": location},
        "content": html.escape(f"<p>{body}</p>"),
        "updated_at": updated_at,
        "company_name": company,
    }


def make_job(title="Data Intern", skills=("python", "sql"), location="Seattle, WA",
             location_status="us", description="Work with Python and SQL.",
             text_for_vector=None, **extra):
    """A job as the repository returns it (already cleaned, with vectors)."""
    vector = MockEmbedder._vector(text_for_vector or description)
    job = {
        "board": "acme", "job_id": 1, "company": "Acme", "title": title,
        "location": location, "location_status": location_status,
        "url": "https://example.org/jobs/1", "description": description,
        "skills": list(skills), "updated_at": "2026-11-01T10:00:00",
        "last_checked": "2026-11-10T00:00:00+00:00", "vectors": np.vstack([vector]),
    }
    job.update(extra)
    return job
