from collector.embedding_builder import SectionSplitter, job_text
from tests.fakes import MockEmbedder


def make_splitter(max_tokens):
    return SectionSplitter(MockEmbedder(), max_tokens=max_tokens)


def test_short_text_is_one_section():
    assert make_splitter(50).split("line one\nline two") == ["line one\nline two"]


def test_blank_lines_are_skipped():
    assert make_splitter(50).split("a b\n\n   \nc d") == ["a b\nc d"]


def test_empty_text_gives_no_sections():
    assert make_splitter(50).split("") == []


def test_long_text_is_cut_into_sections_under_the_limit():
    text = "\n".join("word " * 4 for _ in range(10))      # 10 lines of 4 words
    splitter = make_splitter(10)
    sections = splitter.split(text)
    assert len(sections) > 1
    assert all(MockEmbedder().count_tokens(s) <= 10 for s in sections)


def test_one_very_long_line_is_cut_by_words():
    line = " ".join(f"w{i}" for i in range(25))
    sections = make_splitter(10).split(line)
    assert len(sections) == 3
    assert " ".join(sections) == line


def test_no_text_is_lost_when_splitting():
    text = "\n".join(f"alpha{i} beta{i} gamma{i}" for i in range(12))
    sections = make_splitter(7).split(text)
    assert "\n".join(sections) == text


def test_job_text_puts_the_title_first():
    assert job_text({"title": "Data Intern", "description": "Python"}) == "Data Intern\nPython"
