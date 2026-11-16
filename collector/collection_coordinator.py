import argparse
import time
from datetime import datetime, timedelta, timezone

from collector.api_fetcher import fetch_board
from collector.config_loader import load_tokens
from collector.embedding_builder import (
    MODEL_NAME, embed_sections, job_text, split_into_sections,
)
from collector.job_repository import connect, get_existing, save_board
from collector.posting_cleaner import clean_job, find_repeated_lines
from collector.skill_identifier import build_patterns, find_skills, load_skills

REFRESH_HOURS = 6   # same as the 1A schedule


def now_utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def needs_refresh(conn, tokens, max_age_hours=REFRESH_HOURS):
    # True if any board has never been collected or was last collected too long ago.
    rows = conn.execute("SELECT board, last_success FROM collection_log").fetchall()
    last = {row["board"]: row["last_success"] for row in rows}
    limit = datetime.now(timezone.utc) - timedelta(hours=max_age_hours)
    for token in tokens:
        if token not in last:
            return True
        if datetime.fromisoformat(last[token]) < limit:
            return True
    return False


def collect_board(conn, token, patterns, full=False):
    # Collect one board. Returns a small summary, or None if the request failed.
    raw_jobs = fetch_board(token)
    if raw_jobs is None:
        return None            # failed: old records and old check times stay as they are

    checked_at = now_utc()
    repeated = find_repeated_lines(raw_jobs)
    existing = {} if full else get_existing(conn, token)

    prepared, unchanged_ids = [], []
    for raw in raw_jobs:
        record, reason = clean_job(token, raw, repeated)
        if record is None:
            continue
        updated = record["updated_at"]
        if updated is not None and existing.get(record["job_id"]) == updated:
            unchanged_ids.append(record["job_id"])   # same version: reuse stored vectors
            continue
        text = job_text(record)
        record["skills"] = find_skills(text, patterns)
        sections = split_into_sections(text)
        vectors = embed_sections(sections)
        record["sections"] = list(zip(sections, vectors))
        prepared.append(record)

    save_board(conn, token, prepared, unchanged_ids, checked_at, MODEL_NAME)
    return {"new_or_changed": len(prepared), "unchanged": len(unchanged_ids)}


def collect_all(conn, full=False):
    tokens = load_tokens()
    patterns = build_patterns(load_skills())
    summary = {}
    for token in tokens:
        try:
            result = collect_board(conn, token, patterns, full)
        except Exception as err:   # one bad board must not stop the others
            print(f"[{token}] error, nothing saved for this board: {err}")
            result = None
        summary[token] = result
        print(token, result if result is not None else "FAILED (old records kept)")
        time.sleep(1)   # be gentle with the API
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Collect Greenhouse jobs into SQLite")
    parser.add_argument("--full", action="store_true",
                        help="re-process every job, even unchanged ones")
    parser.add_argument("--if-needed", action="store_true",
                        help="only collect when the data is older than 6 hours")
    args = parser.parse_args()

    conn = connect()
    if args.if_needed and not needs_refresh(conn, load_tokens()):
        print("Data is fresh enough, nothing to do.")
    else:
        collect_all(conn, full=args.full)
    total = conn.execute("SELECT COUNT(*) FROM jobs WHERE available = 1").fetchone()[0]
    print("available jobs in database:", total)