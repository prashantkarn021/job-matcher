import html
import re
import time
from collections import Counter

from bs4 import BeautifulSoup

# words in the TITLE that suggest a student / early-career role
INCLUDE_WORDS = re.compile(
    r"\b(intern|interns|internship|internships|co-?op|new grad|new graduate|"
    r"university|early career|entry[- ]level|graduate|junior)\b",
    re.IGNORECASE,
)
# words in the title that mean it is not for students
EXCLUDE_WORDS = re.compile(
    r"\b(senior|sr|staff|principal|director|lead|head|vp|high school|recruit\w*)\b",
    re.IGNORECASE,
)

US = "us"
UNCERTAIN = "uncertain"
NON_US = "non_us"

US_STATES = {
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA", "HI", "ID",
    "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS",
    "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH", "OK",
    "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV",
    "WI", "WY", "DC",
}

US_STATE_NAMES = [
    "alabama", "alaska", "arizona", "arkansas", "california", "colorado",
    "connecticut", "delaware", "florida", "georgia", "hawaii", "idaho",
    "illinois", "indiana", "iowa", "kansas", "kentucky", "louisiana", "maine",
    "maryland", "massachusetts", "michigan", "minnesota", "mississippi",
    "missouri", "montana", "nebraska", "nevada", "new hampshire", "new jersey",
    "new mexico", "new york", "north carolina", "north dakota", "ohio",
    "oklahoma", "oregon", "pennsylvania", "rhode island", "south carolina",
    "south dakota", "tennessee", "texas", "utah", "vermont", "virginia",
    "washington", "west virginia", "wisconsin", "wyoming", "district of columbia",
]
US_CITIES = [
    "san francisco", "new york city", "nyc", "seattle", "los angeles", "austin",
    "boston", "chicago", "denver", "atlanta", "mountain view", "sunnyvale",
    "palo alto", "san jose", "oakland", "bellevue", "redmond", "irvine",
    "san diego", "portland", "dallas", "houston", "miami", "pittsburgh",
    "san mateo", "menlo park", "santa clara", "costa mesa", "hawthorne",
    "boulder", "raleigh", "philadelphia", "minneapolis", "salt lake city",
    "brooklyn",
]
US_PLACE_WORDS = re.compile(
    r"\b(" + "|".join(US_STATE_NAMES + US_CITIES) + r")\b", re.IGNORECASE
)


def html_to_text(raw_html):
    # Greenhouse sends escaped HTML, so unescape first, then strip tags.
    decoded = html.unescape(raw_html or "")
    soup = BeautifulSoup(decoded, "html.parser")
    text = soup.get_text(separator="\n")
    lines = [line.strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def is_student_role(title):
    return bool(INCLUDE_WORDS.search(title)) and not EXCLUDE_WORDS.search(title)


def location_status(location_name):
    # Return 'US', 'UNCERTAIN' or 'NON_US'.
    text = location_name or ""
    # 1) the country is written out
    if re.search(r"United\s?States|\bUSA\b|\bUS\b", text):
        return US
    # 2) a two-letter state code after a comma, like "Seattle, WA"
    for code in re.findall(r",\s*([A-Z]{2})\b", text):
        if code in US_STATES:
            return US
    # 3) a full state name or a well-known US city anywhere in the text
    if US_PLACE_WORDS.search(text):
        return US
    # 4) nothing left except the word "remote" -> country unknown
    leftover = re.sub(r"remote|anywhere|[^A-Za-z]", "", text, flags=re.IGNORECASE)
    if leftover == "":
        return UNCERTAIN
    return NON_US


# section headings whose text is company boilerplate, not about the job itself
BOILERPLATE_HEADING = re.compile(
    r"pay range|compensation|salary|benefits|perks|our commitment|diversity|"
    r"equal opportunity|applicant privacy|privacy|compliance|why (join|work)|"
    r"about (?!you\b|the role|the team|this role|the job|the position)",
    re.IGNORECASE,
)


def looks_like_heading(line):
    return len(line) <= 60 and not line.endswith((".", ",", ";"))


def strip_boilerplate(text):
    # Drop company-intro, benefits and legal sections so they add no fake skills.
    kept = []
    skipping = False
    for line in text.split("\n"):
        if looks_like_heading(line):
            skipping = bool(BOILERPLATE_HEADING.match(line))
        if not skipping:
            kept.append(line)
    cleaned = "\n".join(kept)
    return cleaned if len(cleaned) > 200 else text  # safety: never end up empty

MIN_REPEATS = 8 
MIN_SHARE = 0.3        
MIN_LINE_LENGTH = 60   

def find_repeated_lines(raw_jobs):
    # Find long lines that appear in many postings of the same board.
    counts = Counter()
    for raw in raw_jobs:
        text = html_to_text(raw.get("content"))
        for line in set(text.split("\n")):   # set(): count each line once per posting
            if len(line) >= MIN_LINE_LENGTH:
                counts[line] += 1
    needed = max(MIN_REPEATS, MIN_SHARE * len(raw_jobs))
    return {line for line, n in counts.items() if n >= needed}

def clean_job(token, raw, repeated_lines=frozenset()):
    # Return (record, reason). record is None when the job is dropped.
    job_id = raw.get("id")
    title = (raw.get("title") or "").strip()
    url = raw.get("absolute_url")
    text = html_to_text(raw.get("content"))
    text = "\n".join(line for line in text.split("\n") if line not in repeated_lines)
    description = strip_boilerplate(text)
    if not (job_id and title and url and description):
        return None, "invalid"
    if not is_student_role(title):
        return None, "not_student"

    location_name = (raw.get("location") or {}).get("name", "")
    status = location_status(location_name)
    if status == NON_US:
        return None, "not_us"

    record = {
        "board": token,
        "job_id": job_id,
        "company": raw.get("company_name") or token,
        "title": title,
        "location": location_name,
        "location_status": status,
        "url": url,
        "description": description,
        "updated_at": raw.get("updated_at"),
    }
    return record, "kept"


if __name__ == "__main__":
    from collector.api_fetcher import fetch_board
    from collector.config_loader import load_tokens

    for token in load_tokens():
        raw_jobs = fetch_board(token)
        if raw_jobs is None:
            print(f"{token}: FAILED")
            continue
        repeated = find_repeated_lines(raw_jobs)
        counts = Counter()
        kept = []
        for raw in raw_jobs:
            record, reason = clean_job(token, raw, repeated)
            counts[reason] += 1
            if record:
                kept.append(record)
        print(token, dict(counts))
        for r in kept[:6]:
            print("   ", r["title"], "|", r["location"], "|", r["location_status"])
        time.sleep(1)