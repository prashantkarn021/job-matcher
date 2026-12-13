"""End-to-end test: realistic Greenhouse-shaped data goes through the REAL cleaner, skill finder,
splitter, SQLite file and the whole web page. Only the internet and the AI model are faked.

This is also a regression ("golden") test: if a change quietly alters which jobs are kept or how
they are ranked, this test fails and shows it."""
import io
from pathlib import Path

import pytest

from collector.collection_coordinator import CollectionCoordinator
from collector.embedding_builder import SectionSplitter
from collector.job_repository import SqliteJobRepository
from collector.json_file_source import JsonFileJobSource
from collector.posting_cleaner import PostingCleaner
from collector.skill_identifier import SkillIdentifier, load_skills
from ranker.eligibility_filter import EligibilityFilter, default_rules
from ranker.hybrid_ranker import HybridRanker, SemanticScorer, SkillScorer
from ranker.match_explainer import MatchExplainer
from resume.resume_reader import ResumeReader
from services.matching_service import MatchingService
from tests.fakes import MockEmbedder, MockTextExtractor
from web.app import create_app

FIXTURE = Path(__file__).parent / "fixtures" / "greenhouse_sample.json"
INTRO = "Acme Robotics builds delivery robots"

RESUME = (
    "Alex Student\nB.S. in Computer Science, expected May 2028\n"
    "Skills: Python, SQL, Airflow, ETL, Docker, machine learning\n"
    "Built data pipelines with Python and SQL for a campus project and trained a machine learning model.\n"
    "Student technical assistant who wrote scripts to clean data and build weekly reports for staff.\n"
)


@pytest.fixture
def system(tmp_path):
    embedder = MockEmbedder()
    repo = SqliteJobRepository(str(tmp_path / "jobs.db"))
    skills = SkillIdentifier(load_skills("config/skills.json"))
    coordinator = CollectionCoordinator(
        source=JsonFileJobSource(str(FIXTURE)), cleaner=PostingCleaner(), skills=skills,
        splitter=SectionSplitter(embedder), embedder=embedder, writer=repo,
        sleep=lambda s: None, report=lambda *a: None)
    service = MatchingService(
        job_reader=repo,
        resume_reader=ResumeReader(MockTextExtractor(RESUME), skills),
        eligibility_filter=EligibilityFilter(default_rules()),
        ranker=HybridRanker(SkillScorer(), SemanticScorer(embedder, SectionSplitter(embedder))),
        explainer=MatchExplainer())
    return coordinator, repo, service, embedder


def test_collecting_keeps_only_valid_us_student_jobs(system):
    coordinator, repo, _, _ = system
    assert coordinator.collect_board("acme") == {"new_or_changed": 6, "unchanged": 0}
    stored = sorted(j["job_id"] for j in repo.load_available_jobs())
    # 104 senior, 105 Canada, 106 not a student job, 109 javascript link, 111 no link, text entry: all refused
    assert stored == [101, 102, 103, 107, 108, 110]


def test_company_text_and_benefits_are_not_part_of_the_stored_description(system):
    coordinator, repo, _, _ = system
    coordinator.collect_board("acme")
    for job in repo.load_available_jobs():
        assert INTRO not in job["description"] and "Free lunch" not in job["description"]


def test_skills_are_found_in_the_stored_jobs(system):
    coordinator, repo, _, _ = system
    coordinator.collect_board("acme")
    by_id = {j["job_id"]: j for j in repo.load_available_jobs()}
    assert by_id[101]["skills"] == ["airflow", "etl", "python", "sql"]
    assert by_id[108]["skills"] == []


def test_a_second_collection_changes_nothing_and_does_not_embed_again(system):
    coordinator, repo, _, embedder = system
    coordinator.collect_board("acme")
    calls = embedder.embed_calls
    assert coordinator.collect_board("acme") == {"new_or_changed": 0, "unchanged": 6}
    assert embedder.embed_calls == calls


def test_a_board_that_does_not_exist_fails_without_touching_the_database(system):
    coordinator, repo, _, _ = system
    assert coordinator.collect_all(["acme", "nope"]) == {"acme": {"new_or_changed": 6, "unchanged": 0}, "nope": None}
    assert repo.last_success_times().keys() == {"acme"}


def test_the_search_result_is_what_we_expect_golden(system):
    coordinator, _, service, _ = system
    coordinator.collect_board("acme")
    from core.models import Preferences
    outcome = service.search(b"%PDF-1.4 stub", Preferences(graduation_year=2028))
    titles = [r["title"] for r in outcome.results]
    # 103 PhD is removed by the degree rule, 107 asks for 5 years of experience
    assert outcome.suitable_count == 4 and len(titles) == 4
    assert titles[0] == "Data Engineering Intern (Summer 2027)"      # shares 4 of 4 skills with the resume
    assert titles[-1] == "Marketing Intern"                         # no skills found: ranked by meaning only
    assert "PhD Research Intern, AI" not in titles and "Software Engineering Intern" not in titles
    marketing = outcome.results[-1]
    assert marketing["flags"] == ["location_unclear", "no_skills_listed"]
    ml = next(r for r in outcome.results if r["title"] == "Machine Learning Intern")
    assert ml["flags"] == []                                        # the year warning needs a different year
    assert ml["matched_skills"] == ["docker", "machine learning", "python"]
    assert ml["missing_skills"] == ["pytorch"]


def test_a_different_graduation_year_gets_a_warning(system):
    coordinator, _, service, _ = system
    coordinator.collect_board("acme")
    from core.models import Preferences
    outcome = service.search(b"%PDF-1.4 stub", Preferences(graduation_year=2030))
    ml = next(r for r in outcome.results if r["title"] == "Machine Learning Intern")
    assert "graduation_year_differs" in ml["flags"]


def test_typed_locations_narrow_the_results(system):
    coordinator, _, service, _ = system
    coordinator.collect_board("acme")
    from core.models import Preferences
    outcome = service.search(b"%PDF-1.4 stub", Preferences(locations=["Seattle"], remote=False))
    assert [r["title"] for r in outcome.results] == ["Data Engineering Intern (Summer 2027)", "Marketing Intern"]


def test_the_whole_website_shows_the_expected_page(system):
    coordinator, _, service, _ = system
    coordinator.collect_board("acme")
    client = create_app(service).test_client()
    response = client.post("/", data={"resume": (io.BytesIO(b"%PDF-1.4 stub"), "resume.pdf"),
                                      "graduation_year": "2028"}, content_type="multipart/form-data")
    page = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Data Engineering Intern" in page and "PhD Research Intern" not in page
    assert "4 jobs passed the eligibility filter" in page
    assert "The location is unclear" in page
    assert "pytorch: asked for in 1 of 4 jobs" in page
