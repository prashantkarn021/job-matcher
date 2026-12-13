import html
import re
from collections import Counter

from bs4 import BeautifulSoup

from core.models import CleanResult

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

# section headings whose text is company boilerplate, not about the job itself
BOILERPLATE_HEADING = re.compile(
    r"pay range|compensation|salary|benefits|perks|our commitment|diversity|"
    r"equal opportunity|applicant privacy|privacy|compliance|why (join|work)|"
    r"about (?!you\b|the role|the team|this role|the job|the position)",
    re.IGNORECASE,
)


MIN_REPEATS = 8        # a long line seen in this many postings of one board = boilerplate
MIN_SHARE = 0.3        # ...and in at least 30% of that board's postings
MIN_LINE_LENGTH = 60   # short lines (headings, bullets) are never removed this way


class HtmlTextExtractor:
    """Greenhouse sends escaped HTML, so unescape first, then strip the tags."""

    def to_text(self, raw_html):
        if not isinstance(raw_html, str):
            return ""
        decoded = html.unescape(raw_html)
        soup = BeautifulSoup(decoded, "html.parser")
        text = soup.get_text(separator="\n")
        lines = [line.strip() for line in text.splitlines()]
        return "\n".join(line for line in lines if line)


class StudentRoleClassifier:
    """Looks only at the job title."""

    def is_student_role(self, title):
        return bool(INCLUDE_WORDS.search(title)) and not EXCLUDE_WORDS.search(title)


class LocationClassifier:
    """Returns US, UNCERTAIN or NON_US for a location text."""

    def classify(self, location_name):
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


class BoilerplateRemover:
    """Removes company text that is not about the job itself."""

    def find_repeated_lines(self, texts):
        """texts = the plain text of every posting of ONE board.
        Returns the long lines that show up in many of them (company intros)."""
        counts = Counter()
        for text in texts:
            for line in set(text.split("\n")):   # set(): count each line once per posting
                if len(line) >= MIN_LINE_LENGTH:
                    counts[line] += 1
        needed = max(MIN_REPEATS, MIN_SHARE * len(texts))
        return {line for line, n in counts.items() if n >= needed}

    def remove_lines(self, text, repeated_lines):
        return "\n".join(line for line in text.split("\n") if line not in repeated_lines)

    def strip_sections(self, text):
        """Drop benefits / legal / "about us" sections so they add no fake skills."""
        kept = []
        skipping = False
        for line in text.split("\n"):
            if self._looks_like_heading(line):
                skipping = bool(BOILERPLATE_HEADING.match(line))
            if not skipping:
                kept.append(line)
        cleaned = "\n".join(kept)
        return cleaned if len(cleaned) > 200 else text  # safety: never end up empty

    @staticmethod
    def _looks_like_heading(line):
        return len(line) <= 60 and not line.endswith((".", ",", ";"))


class PostingCleaner:
    """Runs the helper classes in order. The helpers can be replaced (e.g. by test stubs)."""

    def __init__(self, extractor=None, boilerplate=None, roles=None, locations=None):
        self._extractor = extractor or HtmlTextExtractor()
        self._boilerplate = boilerplate or BoilerplateRemover()
        self._roles = roles or StudentRoleClassifier()
        self._locations = locations or LocationClassifier()

    def find_repeated_lines(self, raw_jobs):
        """Company paragraphs that repeat across the postings of one board."""
        texts = [self._extractor.to_text(raw.get("content")) for raw in raw_jobs if isinstance(raw, dict)]
        return self._boilerplate.find_repeated_lines(texts)

    def clean(self, board, raw, repeated_lines=frozenset()):
        """Return CleanResult(record, reason). record is None when the job is dropped.
        Postings come from outside, so a wrong type or a strange link means "invalid"."""
        if not isinstance(raw, dict):
            return CleanResult(None, "invalid")
        job_id = raw.get("id")
        title = raw.get("title")
        url = raw.get("absolute_url")
        content = raw.get("content")
        if not (isinstance(job_id, int) and isinstance(title, str)
                and isinstance(url, str) and isinstance(content, str)):
            return CleanResult(None, "invalid")
        title = title.strip()
        if not url.startswith(("https://", "http://")):   # blocks javascript: and file: links
            return CleanResult(None, "invalid")

        text = self._extractor.to_text(content)
        text = self._boilerplate.remove_lines(text, repeated_lines)
        description = self._boilerplate.strip_sections(text)
        if not (job_id and title and description):
            return CleanResult(None, "invalid")
        if not self._roles.is_student_role(title):
            return CleanResult(None, "not_student")

        location = raw.get("location")
        location_name = location.get("name") if isinstance(location, dict) else ""
        if not isinstance(location_name, str):
            location_name = ""
        status = self._locations.classify(location_name)
        if status == NON_US:
            return CleanResult(None, "not_us")

        company = raw.get("company_name")
        updated_at = raw.get("updated_at")
        record = {
            "board": board,
            "job_id": job_id,
            "company": company if isinstance(company, str) and company else board,
            "title": title,
            "location": location_name,
            "location_status": status,
            "url": url,
            "description": description,
            "updated_at": updated_at if isinstance(updated_at, str) else None,
        }
        return CleanResult(record, "kept")
