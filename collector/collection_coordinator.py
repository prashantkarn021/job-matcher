"""Collection Coordinator: the "manager" of the collecting pipeline.

For each company it asks the JobSource for postings, has the cleaner filter them,
finds skills, makes vectors, and saves everything. It never creates its helpers:
they are handed in through the constructor (Dependency Inversion), so tests can
give it a fake source, a fake embedder and an in-memory repository.
"""
import time
from datetime import datetime, timedelta, timezone

from collector.embedding_builder import job_text

REFRESH_HOURS = 6   # same as the 1A schedule


def utc_now():
    return datetime.now(timezone.utc)


class CollectionCoordinator:
    def __init__(self, source, cleaner, skills, splitter, embedder, writer,
                 clock=utc_now, sleep=time.sleep, pause_seconds=1, report=print):
        self._source = source          # JobSource
        self._cleaner = cleaner        # PostingCleaner
        self._skills = skills          # SkillFinder
        self._splitter = splitter      # SectionSplitter
        self._embedder = embedder      # Embedder
        self._writer = writer          # JobWriter
        self._clock = clock
        self._sleep = sleep
        self._pause_seconds = pause_seconds
        self._report = report

    def needs_refresh(self, boards, max_age_hours=REFRESH_HOURS):
        """True if any board was never collected, or last collected too long ago."""
        last = self._writer.last_success_times()
        limit = self._clock() - timedelta(hours=max_age_hours)
        for board in boards:
            if board not in last:
                return True
            if datetime.fromisoformat(last[board]) < limit:
                return True
        return False

    def collect_board(self, board, full=False):
        """Collect one board. Returns a small summary, or None if the request failed."""
        raw_jobs = self._source.fetch_jobs(board)
        if raw_jobs is None:
            return None            # failed: old records and old check times stay as they are

        checked_at = self._clock().isoformat(timespec="seconds")
        repeated = self._cleaner.find_repeated_lines(raw_jobs)
        existing = {} if full else self._writer.get_existing(board)

        prepared, unchanged_ids = [], []
        for raw in raw_jobs:
            record, _reason = self._cleaner.clean(board, raw, repeated)
            if record is None:
                continue
            updated = record["updated_at"]
            if updated is not None and existing.get(record["job_id"]) == updated:
                unchanged_ids.append(record["job_id"])   # same version: reuse stored vectors
                continue
            text = job_text(record)
            record["skills"] = self._skills.find_skills(text)
            sections = self._splitter.split(text)
            vectors = self._embedder.embed(sections)
            record["sections"] = list(zip(sections, vectors))
            prepared.append(record)

        self._writer.save_board(board, prepared, unchanged_ids, checked_at,
                                self._embedder.model_name)
        return {"new_or_changed": len(prepared), "unchanged": len(unchanged_ids)}

    def collect_all(self, boards, full=False):
        """Collect every board. One broken board never stops the others."""
        summary = {}
        for board in boards:
            try:
                result = self.collect_board(board, full)
            except Exception as err:
                self._report(f"[{board}] error, nothing saved for this board: {err}")
                result = None
            summary[board] = result
            self._report(board, result if result is not None else "FAILED (old records kept)")
            self._sleep(self._pause_seconds)   # be gentle with the API
        return summary
