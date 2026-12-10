from ranker.match_explainer import MatchExplainer


def result(**kwargs):
    base = {"matched_skills": [], "missing_skills": [], "semantic_score": 0.5, "flags": []}
    base.update(kwargs)
    return base


def test_matched_and_missing_skills_are_listed():
    text = MatchExplainer().explain(result(matched_skills=["python", "sql"], missing_skills=["docker"]))
    assert "found on your resume: python, sql." in text
    assert "not found on your resume: docker." in text


def test_when_nothing_matched_it_says_so():
    assert "None of the skills" in MatchExplainer().explain(result())


def test_the_meaning_score_is_shown_with_two_decimals():
    assert "Similarity in meaning to your resume: 0.62." in MatchExplainer().explain(result(semantic_score=0.6249))


def test_known_warnings_become_sentences():
    text = MatchExplainer().explain(result(flags=["location_unclear", "no_skills_listed"]))
    assert "The location is unclear" in text and "based on meaning only" in text


def test_unknown_warnings_are_ignored():
    assert "mystery" not in MatchExplainer().explain(result(flags=["mystery"]))


def test_only_the_top_results_get_an_explanation():
    results = [result(), result(), result()]
    top = MatchExplainer().explain_all(results, top_n=2)
    assert len(top) == 2 and all("explanation" in r for r in top)
    assert "explanation" not in results[2]
