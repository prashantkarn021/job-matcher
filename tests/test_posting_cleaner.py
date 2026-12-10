import pytest

from collector.posting_cleaner import (
    BoilerplateRemover, HtmlTextExtractor, LocationClassifier, NON_US, PostingCleaner,
    StudentRoleClassifier, UNCERTAIN, US,
)
from tests.fakes import make_raw_job

LONG_BODY = ("We are looking for a student who likes building software with Python and SQL. "
             "You will work with a friendly team on real projects every week during the summer. ")


# ---------- HtmlTextExtractor ----------
def test_html_to_text_unescapes_and_removes_tags():
    escaped = "&lt;div&gt;&lt;p&gt;Hello &amp; welcome&lt;/p&gt;&lt;p&gt;Python&lt;/p&gt;&lt;/div&gt;"
    assert HtmlTextExtractor().to_text(escaped) == "Hello & welcome\nPython"


def test_html_to_text_handles_none():
    assert HtmlTextExtractor().to_text(None) == ""


# ---------- StudentRoleClassifier ----------
@pytest.mark.parametrize("title", [
    "Software Engineering Intern (2027)", "New Grad Software Engineer",
    "2026 Early Career Mechanical Engineer", "Summer Co-op Developer", "Junior Data Analyst",
])
def test_student_titles_are_accepted(title):
    assert StudentRoleClassifier().is_student_role(title)


@pytest.mark.parametrize("title", [
    "Account Executive", "Senior Software Engineer", "University Recruiter",
    "Staff Intern Manager", "High School Internship, Software Engineering",
])
def test_other_titles_are_rejected(title):
    assert not StudentRoleClassifier().is_student_role(title)


def test_internal_is_not_intern():
    assert not StudentRoleClassifier().is_student_role("Internal Tools Engineer")


# ---------- LocationClassifier ----------
@pytest.mark.parametrize("location", [
    "United States", "Remote - USA", "Seattle, WA", "San Francisco, CA • New York, NY",
    "Mountain View, California; San Francisco, California", "Bellevue, Washington",
    "New York City",
])
def test_us_locations(location):
    assert LocationClassifier().classify(location) == US


@pytest.mark.parametrize("location", ["Remote", "remote", "Anywhere", "", None])
def test_plain_remote_is_uncertain(location):
    assert LocationClassifier().classify(location) == UNCERTAIN


@pytest.mark.parametrize("location", ["Toronto", "Berlin, Germany", "London, United Kingdom", "Remote - Canada"])
def test_foreign_locations(location):
    assert LocationClassifier().classify(location) == NON_US


# ---------- BoilerplateRemover ----------
def test_benefits_section_is_removed_but_job_text_stays():
    text = "\n".join([
        "About the role",
        LONG_BODY * 3,
        "Benefits",
        "Free lunch and a gym membership for every employee.",
        "What you will do",
        "Write Python code and review SQL queries.",
    ])
    cleaned = BoilerplateRemover().strip_sections(text)
    assert "Free lunch" not in cleaned
    assert "Write Python code" in cleaned
    assert "student who likes building software" in cleaned


def test_stripping_never_returns_an_empty_text():
    only_boilerplate = "Benefits\nFree lunch.\nPay Range\n$50 an hour."
    assert BoilerplateRemover().strip_sections(only_boilerplate) == only_boilerplate


def test_line_repeated_in_many_postings_is_found():
    intro = "Acme builds rockets and wants every new employee to love rockets as much as we do."
    texts = [intro + "\nJob %d is about Python." % i for i in range(10)]
    assert intro in BoilerplateRemover().find_repeated_lines(texts)


def test_line_repeated_in_only_a_few_postings_is_kept():
    line = "This long line is only used in three of the twenty postings, so it is real content."
    texts = [line] * 3 + ["other text number %d" % i for i in range(17)]
    assert BoilerplateRemover().find_repeated_lines(texts) == set()


def test_repeated_line_must_also_be_a_big_share_of_the_board():
    line = "This long line appears in ten postings, but there are a hundred postings in total."
    texts = [line] * 10 + ["different text %d" % i for i in range(90)]
    assert BoilerplateRemover().find_repeated_lines(texts) == set()


def test_short_repeated_lines_are_never_removed():
    texts = ["Python"] * 20
    assert BoilerplateRemover().find_repeated_lines(texts) == set()


# ---------- PostingCleaner ----------
def test_good_job_is_kept_with_all_fields():
    raw = make_raw_job(job_id=7, title="Data Intern", location="Seattle, WA")
    record, reason = PostingCleaner().clean("acme", raw)
    assert reason == "kept"
    assert record["board"] == "acme" and record["job_id"] == 7
    assert record["company"] == "Acme" and record["title"] == "Data Intern"
    assert record["location_status"] == US
    assert "Python" in record["description"]
    assert record["updated_at"] == raw["updated_at"]


def test_job_without_link_is_invalid():
    raw = make_raw_job()
    del raw["absolute_url"]
    assert PostingCleaner().clean("acme", raw) == (None, "invalid")


def test_job_without_description_is_invalid():
    raw = make_raw_job()
    raw["content"] = ""
    assert PostingCleaner().clean("acme", raw).reason == "invalid"


def test_non_student_title_is_dropped():
    raw = make_raw_job(title="Account Executive")
    assert PostingCleaner().clean("acme", raw) == (None, "not_student")


def test_job_outside_the_us_is_dropped():
    raw = make_raw_job(location="Berlin, Germany")
    assert PostingCleaner().clean("acme", raw) == (None, "not_us")


def test_remote_job_without_country_is_kept_as_uncertain():
    record, reason = PostingCleaner().clean("acme", make_raw_job(location="Remote"))
    assert reason == "kept" and record["location_status"] == UNCERTAIN


def test_repeated_company_lines_are_removed_from_the_description():
    company_line = "Acme is a company that builds rockets and satellites for customers all over the world."
    raw = make_raw_job(body=company_line + "\nYou will write Python tools.")
    record, _ = PostingCleaner().clean("acme", raw, repeated_lines={company_line})
    assert company_line not in record["description"]
    assert "write Python tools" in record["description"]


def test_cleaner_finds_repeated_lines_across_raw_postings():
    company_line = "Acme is a company that builds rockets and satellites for customers all over the world."
    raws = [make_raw_job(job_id=i, body=company_line + f"\nJob number {i}.") for i in range(10)]
    assert company_line in PostingCleaner().find_repeated_lines(raws)


def test_cleaner_helpers_can_be_replaced_by_stubs():
    class AlwaysNonUs:
        def classify(self, _location):
            return NON_US

    cleaner = PostingCleaner(locations=AlwaysNonUs())
    assert cleaner.clean("acme", make_raw_job()).reason == "not_us"
