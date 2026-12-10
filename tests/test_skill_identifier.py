import json

import pytest

from collector.skill_identifier import SkillIdentifier, load_skills

SKILLS = {
    "python": ["python"],
    "java": ["java"],
    "javascript": ["javascript", "js"],
    "machine learning": ["machine learning", "ml"],
    "c++": ["c++"],
    "c#": ["c#"],
    "excel": ["Excel", "microsoft excel"],
    "sql": ["sql"],
}


@pytest.fixture
def finder():
    return SkillIdentifier(SKILLS)


def test_other_spellings_become_the_skill_name(finder):
    assert finder.find_skills("I know ML and JS") == ["javascript", "machine learning"]


def test_matching_ignores_upper_and_lower_case(finder):
    assert finder.find_skills("PYTHON and Sql") == ["python", "sql"]


def test_java_is_not_found_inside_javascript(finder):
    assert finder.find_skills("We use JavaScript every day") == ["javascript"]


def test_c_plus_plus_and_c_sharp_are_found(finder):
    assert finder.find_skills("Experience with C++ and C#.") == ["c#", "c++"]


def test_a_capitalized_synonym_must_match_exactly(finder):
    assert finder.find_skills("Proficiency in Excel") == ["excel"]
    assert finder.find_skills("a culture where everyone can excel") == []


def test_no_skills_gives_an_empty_list(finder):
    assert finder.find_skills("We like teamwork and coffee") == []


def test_result_is_sorted_and_has_no_duplicates(finder):
    assert finder.find_skills("sql python sql python") == ["python", "sql"]


def test_load_skills_reads_a_json_file(tmp_path):
    path = tmp_path / "skills.json"
    path.write_text(json.dumps({"python": ["python"]}), encoding="utf-8")
    assert load_skills(str(path)) == {"python": ["python"]}


def test_load_skills_missing_file_gives_a_clear_error(tmp_path):
    with pytest.raises(RuntimeError, match="Could not read"):
        load_skills(str(tmp_path / "nope.json"))


def test_load_skills_rejects_a_list(tmp_path):
    path = tmp_path / "skills.json"
    path.write_text("[1, 2]", encoding="utf-8")
    with pytest.raises(RuntimeError, match="must be a JSON object"):
        load_skills(str(path))
