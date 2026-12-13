import io

import pytest
from pypdf import PdfWriter

from collector.skill_identifier import SkillIdentifier
from resume.resume_reader import (
    MAX_BYTES, PdfValidator, PypdfTextExtractor, ResumeError, ResumeReader, ResumeTextCleaner,
)
from tests.fakes import MockTextExtractor

RESUME_TEXT = (
    "Alex Student\nB.S. in Computer Science, Sample State University, expected May 2028\n"
    "Skills: Python, SQL, Docker, machine learning\n"
    "Projects: built a study planner web app with Python and SQL that helps students plan their week; "
    "trained a machine learning model on public housing data and measured its accuracy.\n"
    "Experience: student technical assistant who helped students and staff fix software problems, "
    "wrote scripts to clean data, and built weekly reports for the department.\n"
)
assert len(RESUME_TEXT) > 300
SKILLS = {"python": ["python"], "sql": ["sql"], "docker": ["docker"],
          "machine learning": ["machine learning", "ml"], "java": ["java"]}


def make_reader(text=RESUME_TEXT):
    return ResumeReader(MockTextExtractor(text), SkillIdentifier(SKILLS))


def make_text_pdf(text):
    """Builds a tiny but valid one-page PDF by hand, so we can test pypdf for real."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += str(number).encode() + b" 0 obj\n" + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 " + str(len(objects) + 1).encode() + b"\n0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (b"trailer\n<< /Size " + str(len(objects) + 1).encode() + b" /Root 1 0 R >>\n"
            b"startxref\n" + str(xref).encode() + b"\n%%EOF")
    return out


def blank_pdf(pages):
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=200)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


# ---------- ResumeReader (with a fake text extractor) ----------
def test_reader_returns_text_and_skills():
    profile = make_reader().read(b"%PDF-1.4 fake")
    assert "Alex Student" in profile.text
    assert profile.skills == ["docker", "machine learning", "python", "sql"]


def test_reader_does_not_invent_skills_that_are_not_written():
    assert "java" not in make_reader().read(b"%PDF-1.4 fake").skills


def test_reader_rejects_empty_upload():
    with pytest.raises(ResumeError) as error:
        make_reader().read(b"")
    assert error.value.code == "NO_FILE"


def test_reader_rejects_a_file_that_is_not_a_pdf():
    with pytest.raises(ResumeError) as error:
        make_reader().read(b"just some text")
    assert error.value.code == "NOT_PDF"


def test_reader_rejects_a_file_that_is_too_big():
    with pytest.raises(ResumeError) as error:
        make_reader().read(b"%PDF" + b"0" * MAX_BYTES)
    assert error.value.code == "TOO_LARGE"


def test_reader_rejects_a_scan_with_almost_no_text():
    with pytest.raises(ResumeError) as error:
        make_reader("Page 1").read(b"%PDF-1.4 fake")
    assert error.value.code == "UNREADABLE_PDF"
    assert "OCR" in error.value.message


def test_error_has_a_code_and_a_readable_message():
    error = ResumeError("X", "Something readable")
    assert error.code == "X" and error.message == "Something readable" and str(error) == "Something readable"


# ---------- small helpers ----------
def test_cleaner_tidies_spaces_and_blank_lines():
    assert ResumeTextCleaner().clean("a   b\r\n\n  c\u00a0d \n") == "a b\nc d"


def test_validator_accepts_a_pdf_header():
    assert PdfValidator().validate(b"%PDF-1.7 ...") is None     # no error is raised


# ---------- the real pypdf extractor ----------
def test_pypdf_reads_the_text_of_a_real_pdf():
    text = PypdfTextExtractor().extract_text(make_text_pdf("Hello Python and SQL"))
    assert "Hello Python and SQL" in text


def test_pypdf_garbage_after_the_header_is_unreadable():
    with pytest.raises(ResumeError) as error:
        PypdfTextExtractor().extract_text(b"%PDF-1.4 this is not really a pdf")
    assert error.value.code == "UNREADABLE_PDF"


def test_pypdf_rejects_pdfs_with_too_many_pages():
    with pytest.raises(ResumeError) as error:
        PypdfTextExtractor().extract_text(blank_pdf(7))
    assert error.value.code == "TOO_MANY_PAGES"


def test_pypdf_accepts_six_pages():
    assert PypdfTextExtractor().extract_text(blank_pdf(6)).strip() == ""


def test_a_blank_pdf_is_reported_as_unreadable_by_the_full_reader():
    reader = ResumeReader(PypdfTextExtractor(), SkillIdentifier(SKILLS))
    with pytest.raises(ResumeError) as error:
        reader.read(blank_pdf(1))
    assert error.value.code == "UNREADABLE_PDF"
