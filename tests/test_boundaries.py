"""Boundary tests: the exact edge of every limit (one below, exactly on it, one above).
Bugs love edges, and a limit that is off by one is still a bug."""
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from collector.collection_coordinator import CollectionCoordinator
from collector.embedding_builder import MAX_TOKENS, SectionSplitter
from collector.posting_cleaner import BoilerplateRemover, LocationClassifier, NON_US, US
from collector.skill_identifier import SkillIdentifier
from core.models import Preferences, ResumeProfile
from resume.resume_reader import MAX_BYTES, MIN_TEXT_CHARS, PdfValidator, ResumeError, ResumeReader
from services.matching_service import MatchingService
from tests.fakes import InMemoryJobRepository, MockEmbedder, MockTextExtractor

NOW = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)


# ---------- repeated company text ----------
def test_text_in_a_small_board_is_never_called_boilerplate():
    line = "A long sentence that appears in all five postings of a very small company board."
    assert BoilerplateRemover().find_repeated_lines([line] * 5) == set()


def test_only_lines_of_60_characters_or_more_can_be_boilerplate():
    exactly_60, only_59 = "x" * 60, "y" * 59
    texts = [exactly_60 + "\n" + only_59] * 10
    assert BoilerplateRemover().find_repeated_lines(texts) == {exactly_60}


def test_a_line_seen_in_exactly_30_percent_of_the_board_counts():
    line = "z" * 70
    texts = [line] * 9 + ["other %d" % i for i in range(21)]       # 9 of 30 = 30%
    assert BoilerplateRemover().find_repeated_lines(texts) == {line}


def test_text_that_would_become_very_short_is_kept_whole():
    text = "About the role\nShort real line.\nBenefits\nFree lunch."
    assert BoilerplateRemover().strip_sections(text) == text


# ---------- locations ----------
@pytest.mark.parametrize("location", ["Toronto, ON", "Paris, FR", "Vancouver, BC", "Sydney, NS"])
def test_a_two_letter_code_that_is_not_a_us_state_is_not_us(location):
    assert LocationClassifier().classify(location) == NON_US


@pytest.mark.xfail(strict=True, reason="KNOWN LIMITATION: DE is Delaware and also Germany")
def test_known_limitation_germany_code_looks_like_delaware():
    assert LocationClassifier().classify("Berlin, DE") == NON_US


def test_delaware_is_still_us():
    assert LocationClassifier().classify("Wilmington, DE") == US


# ---------- sections for the AI model ----------
def test_a_section_that_fits_exactly_is_not_split():
    splitter = SectionSplitter(MockEmbedder(), max_tokens=10)
    assert splitter.split("a b c d e\nf g h i j") == ["a b c d e\nf g h i j"]


def test_one_extra_word_starts_a_new_section():
    splitter = SectionSplitter(MockEmbedder(), max_tokens=10)
    assert splitter.split("a b c d e\nf g h i j\nk") == ["a b c d e\nf g h i j", "k"]


def test_default_section_size_leaves_room_for_the_two_special_tokens():
    assert MAX_TOKENS <= 256 - 2        # the model reads at most 256 word pieces


# ---------- refresh age ----------
def make_age_checker(age):
    repo = InMemoryJobRepository()
    repo.log["acme"] = (NOW - age).isoformat()
    return CollectionCoordinator(None, None, None, None, None, repo, clock=lambda: NOW)


def test_data_that_is_exactly_six_hours_old_is_still_fresh():
    assert make_age_checker(timedelta(hours=6)).needs_refresh(["acme"]) is False


def test_data_one_second_older_than_six_hours_is_stale():
    assert make_age_checker(timedelta(hours=6, seconds=1)).needs_refresh(["acme"]) is True


# ---------- resume limits ----------
def test_a_file_of_exactly_5_mb_is_accepted_by_the_validator():
    assert PdfValidator().validate(b"%PDF" + b"0" * (MAX_BYTES - 4)) is None


def test_one_byte_over_5_mb_is_refused():
    with pytest.raises(ResumeError) as error:
        PdfValidator().validate(b"%PDF" + b"0" * (MAX_BYTES - 3))
    assert error.value.code == "TOO_LARGE"


def reader_for(text):
    return ResumeReader(MockTextExtractor(text), SkillIdentifier({}))


def test_a_resume_with_exactly_the_minimum_text_is_accepted():
    assert len(reader_for("a" * MIN_TEXT_CHARS).read(b"%PDF-x").text) == MIN_TEXT_CHARS


def test_a_resume_one_character_short_looks_like_a_scan():
    with pytest.raises(ResumeError) as error:
        reader_for("a" * (MIN_TEXT_CHARS - 1)).read(b"%PDF-x")
    assert error.value.code == "UNREADABLE_PDF"


# ---------- skill gaps ----------
def test_the_skill_gap_box_lists_the_five_most_common_missing_skills():
    results = [{"missing_skills": [f"skill{i}" for i in range(7 - j)]} for j in range(7)]
    mocks = Mock()
    mocks.resume_reader.read.return_value = ResumeProfile("text", [])
    mocks.job_reader.load_available_jobs.return_value = ["job"]
    mocks.eligibility_filter.filter.return_value = ["job"]
    mocks.ranker.rank.return_value = results
    mocks.explainer.explain_all.side_effect = lambda r, top_n: r
    service = MatchingService(mocks.job_reader, mocks.resume_reader, mocks.eligibility_filter,
                              mocks.ranker, mocks.explainer)
    outcome = service.search(b"pdf", Preferences())
    assert outcome.skill_gaps == [("skill0", 7), ("skill1", 6), ("skill2", 5), ("skill3", 4), ("skill4", 3)]
