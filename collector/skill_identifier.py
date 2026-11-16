import json
import re


def load_skills(path="config/skills.json"):
    # Read the skills file: {canonical name: [synonyms]}.
    try:
        with open(path, "r", encoding="utf-8") as f:
            skills = json.load(f)
    except (OSError, json.JSONDecodeError) as err:
        raise RuntimeError(f"Could not read {path}: {err}")
    if not isinstance(skills, dict):
        raise RuntimeError(f"{path} must be a JSON object")
    return skills


def term_pattern(term):
    # A term written with a capital letter must match exactly (React, Excel);
    # an all-lowercase term matches in any case.
    escaped = re.escape(term)
    if term != term.lower():
        return "(?-i:" + escaped + ")"
    return escaped


def build_patterns(skills):
    # One regex per skill, matching any listed spelling as a whole word.
    patterns = {}
    for name, synonyms in skills.items():
        terms = sorted(set(synonyms), key=len, reverse=True)
        joined = "|".join(term_pattern(t) for t in terms)
        patterns[name] = re.compile(
            r"(?<![A-Za-z0-9+#])(?:" + joined + r")(?![A-Za-z0-9+#])",
            re.IGNORECASE,
        )
    return patterns


def find_skills(text, patterns):
    # Return the sorted list of canonical skill names mentioned in text.
    return sorted(name for name, pattern in patterns.items() if pattern.search(text))


if __name__ == "__main__":
    import time
    from collections import Counter

    from collector.api_fetcher import fetch_board
    from collector.config_loader import load_tokens
    from collector.posting_cleaner import clean_job, find_repeated_lines

    patterns = build_patterns(load_skills())
    skill_counts = Counter()
    no_skills = []
    total = 0

    for token in load_tokens():
        raw_jobs = fetch_board(token)
        if raw_jobs is None:
            continue
        repeated = find_repeated_lines(raw_jobs)
        for raw in raw_jobs:
            record, reason = clean_job(token, raw, repeated)
            if record is None:
                continue
            total += 1
            found = find_skills(record["title"] + "\n" + record["description"], patterns)
            skill_counts.update(found)
            if not found:
                no_skills.append(f'{record["company"]}: {record["title"]}')
        time.sleep(1)

    print("jobs checked:", total)
    print("jobs with NO skills found:", len(no_skills))
    print("top skills:", skill_counts.most_common(25))
    print("examples with no skills:")
    for line in no_skills[:10]:
        print("  ", line)