import re

from collector.posting_cleaner import UNCERTAIN

YEARS_LIMIT = 3   # drop jobs asking for this many years of experience or more
YEARS_PATTERN = re.compile(r"(\d{1,2})\s*\+?\s*(?:-|to)?\s*(?:\d{1,2})?\s*years?", re.IGNORECASE)
YEAR = re.compile(r"\b(20[2-3]\d)\b")
DEGREE_RANK = {"bachelors": 1, "masters": 2, "phd": 3}
TITLE_PHD = re.compile(r"\bph\.?d\b|\bdoctoral\b", re.IGNORECASE)
TITLE_MASTERS = re.compile(r"\bmaster['’]?s\b", re.IGNORECASE)


def degree_required_by_title(title):
    if TITLE_PHD.search(title):
        return 3
    if TITLE_MASTERS.search(title):
        return 2
    return 1


def mentions_advanced_degree(description):
    # a line about a degree that names Master's/PhD but not Bachelor's
    for line in description.split("\n"):
        low = line.lower()
        if "degree" in low and re.search(r"master|ph\.?d", low) and "bachelor" not in low:
            return True
    return False


def years_required(description):
    # Smallest "N years" figure found on lines that talk about experience (0 if none).
    numbers = []
    for line in description.split("\n"):
        if "experience" in line.lower():
            numbers += [int(m.group(1)) for m in YEARS_PATTERN.finditer(line)]
    return min(numbers) if numbers else 0


def graduation_years_mentioned(description):
    years = set()
    for line in description.split("\n"):
        if re.search(r"graduat|class of", line, re.IGNORECASE):
            years.update(int(y) for y in YEAR.findall(line))
    return years


def location_ok(job, wanted, remote_ok):
    # An empty wanted list means "anywhere in the US".
    if not wanted:
        return True
    text = job["location"].lower()
    if any(place.lower() in text for place in wanted):
        return True
    if job["location_status"] == UNCERTAIN:
        return True    # country unknown: keep it, flagged below
    return remote_ok and "remote" in text


def filter_jobs(jobs, preferences):
    wanted = preferences.get("locations", [])
    remote_ok = preferences.get("remote", True)
    grad_year = preferences.get("graduation_year")
    degree_rank = DEGREE_RANK.get(preferences.get("degree", "bachelors"), 1)
    suitable = []
    for job in jobs:
        if not location_ok(job, wanted, remote_ok):
            continue
        if years_required(job["description"]) >= YEARS_LIMIT:
            continue
        if degree_required_by_title(job["title"]) > degree_rank:
            continue
        flags = []
        if job["location_status"] == UNCERTAIN:
            flags.append("location_unclear")
        years = graduation_years_mentioned(job["description"])
        if grad_year and years and grad_year not in years:
            flags.append("graduation_year_differs")
        if degree_rank < 2 and mentions_advanced_degree(job["description"]):
            flags.append("advanced_degree_mentioned")
        job = dict(job)
        job["flags"] = flags
        suitable.append(job)
    return suitable