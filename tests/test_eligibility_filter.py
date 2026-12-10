import pytest

from core.interfaces import EligibilityRule
from core.models import Preferences, RuleResult
from ranker.eligibility_filter import (
    AdvancedDegreeRule, EligibilityFilter, ExperienceYearsRule, GraduationYearRule,
    LocationRule, default_rules, graduation_years_mentioned, mentions_advanced_degree,
    title_needs_advanced_degree, years_required,
)
from tests.fakes import make_job


def prefs(**kwargs):
    return Preferences(**kwargs)


def run(jobs, preferences, rules=None):
    return EligibilityFilter(rules or default_rules()).filter(jobs, preferences)


# ---------- helpers ----------
@pytest.mark.parametrize("text,expected", [
    ("3+ years of experience with Python", 3),
    ("At least 5 years of experience", 5),
    ("1-2 years of experience preferred", 1),
    ("Experience: 0 years needed", 0),
    ("We have 10 years of history as a company", 0),     # the line does not say "experience"
    ("No numbers here at all", 0),
])
def test_years_required(text, expected):
    assert years_required(text) == expected


def test_years_required_uses_the_smallest_figure():
    assert years_required("5 years of experience\nOr 2 years of experience with a degree") == 2


def test_graduation_years_are_read_from_graduation_lines_only():
    text = "You will graduate in 2027 or 2028\nOur company started in 2021"
    assert graduation_years_mentioned(text) == {2027, 2028}


@pytest.mark.parametrize("title,expected", [
    ("PhD Data Scientist, Intern", True), ("Machine Learning Intern (Masters)", True),
    ("Master's Software Engineer", True), ("Doctoral Researcher", True),
    ("Software Engineering Intern", False), ("Mastery Learning Intern", False),
])
def test_title_needs_advanced_degree(title, expected):
    assert title_needs_advanced_degree(title) is expected


def test_degree_line_with_master_or_phd_is_an_advanced_degree_mention():
    assert mentions_advanced_degree("Pursuing a Master's or PhD degree in a quantitative field")


def test_degree_line_that_also_names_bachelor_is_not_a_mention():
    assert not mentions_advanced_degree("Pursuing a Bachelor's or Master's degree")


# ---------- LocationRule ----------
def test_no_typed_location_keeps_every_job():
    jobs = [make_job(location="Seattle, WA"), make_job(location="Austin, TX")]
    assert len(run(jobs, prefs())) == 2


def test_typed_location_keeps_only_matching_jobs_ignoring_case():
    jobs = [make_job(title="A", location="Seattle, WA"), make_job(title="B", location="Austin, TX")]
    kept = run(jobs, prefs(locations=["seattle"]))
    assert [j["title"] for j in kept] == ["A"]


def test_remote_jobs_are_kept_when_remote_is_allowed():
    jobs = [make_job(location="Remote - USA")]
    assert len(run(jobs, prefs(locations=["Seattle"], remote=True))) == 1


def test_remote_jobs_are_dropped_when_remote_is_not_allowed():
    jobs = [make_job(location="Remote - USA")]
    assert run(jobs, prefs(locations=["Seattle"], remote=False)) == []


def test_unclear_location_is_kept_with_a_warning_even_with_typed_locations():
    jobs = [make_job(location="Remote", location_status="uncertain")]
    kept = run(jobs, prefs(locations=["Seattle"], remote=False))
    assert kept[0]["flags"] == ["location_unclear"]


# ---------- other rules ----------
def test_jobs_asking_for_three_or_more_years_are_dropped():
    jobs = [make_job(title="A", description="3 years of experience required"),
            make_job(title="B", description="1 year of experience is nice")]
    assert [j["title"] for j in run(jobs, prefs())] == ["B"]


def test_the_years_limit_can_be_changed():
    jobs = [make_job(description="2 years of experience required")]
    assert run(jobs, prefs(), rules=[ExperienceYearsRule(limit=2)]) == []


def test_graduation_year_mismatch_gives_a_warning():
    jobs = [make_job(description="You will graduate in 2027.")]
    assert run(jobs, prefs(graduation_year=2028))[0]["flags"] == ["graduation_year_differs"]


def test_matching_graduation_year_gives_no_warning():
    jobs = [make_job(description="You will graduate in 2028.")]
    assert run(jobs, prefs(graduation_year=2028))[0]["flags"] == []


def test_no_graduation_year_given_gives_no_warning():
    jobs = [make_job(description="You will graduate in 2027.")]
    assert run(jobs, prefs())[0]["flags"] == []


def test_phd_titles_are_dropped():
    assert run([make_job(title="PhD Data Scientist, Intern")], prefs()) == []


def test_master_or_phd_in_the_text_is_only_a_warning():
    jobs = [make_job(description="Pursuing a Master's or PhD degree")]
    assert run(jobs, prefs())[0]["flags"] == ["advanced_degree_mentioned"]


def test_warnings_come_in_a_stable_order():
    job = make_job(location="Remote", location_status="uncertain",
                   description="You will graduate in 2027.\nPursuing a Master's or PhD degree.")
    assert run([job], prefs(graduation_year=2028))[0]["flags"] == [
        "location_unclear", "graduation_year_differs", "advanced_degree_mentioned"]


def test_the_filter_returns_copies_and_does_not_change_the_input_jobs():
    job = make_job()
    run([job], prefs())
    assert "flags" not in job


# ---------- Open/Closed: a NEW rule needs NO change in EligibilityFilter ----------
class NoShortTitlesRule(EligibilityRule):
    def evaluate(self, job, preferences):
        return RuleResult.drop() if len(job["title"]) < 5 else RuleResult.ok()


def test_a_brand_new_rule_can_be_added_without_editing_the_filter():
    jobs = [make_job(title="QA"), make_job(title="Data Intern")]
    kept = run(jobs, prefs(), rules=default_rules() + [NoShortTitlesRule()])
    assert [j["title"] for j in kept] == ["Data Intern"]


def test_a_filter_with_no_rules_keeps_everything():
    assert len(run([make_job(), make_job()], prefs(), rules=[])) == 2


@pytest.mark.parametrize("rule", [LocationRule(), ExperienceYearsRule(), GraduationYearRule(), AdvancedDegreeRule()])
def test_every_rule_is_an_eligibility_rule(rule):
    assert isinstance(rule, EligibilityRule)
