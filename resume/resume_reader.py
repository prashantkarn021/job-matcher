import io
import re
import logging
logging.getLogger("pypdf").setLevel(logging.ERROR)  # suppress pypdf warnings about missing fonts

from pypdf import PdfReader

MAX_BYTES = 5 * 1024 * 1024   # 5 MB upload limit
MAX_PAGES = 6
MIN_TEXT_CHARS = 300          # below this we assume a scanned / empty PDF


class ResumeError(Exception):
    # An error the web page can show to the student: a code plus a readable message.
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def validate_upload(pdf_bytes):
    # Input Validator: is it a PDF, and within the size limit?
    if not pdf_bytes:
        raise ResumeError("NO_FILE", "Please choose a PDF resume to upload.")
    if len(pdf_bytes) > MAX_BYTES:
        raise ResumeError("TOO_LARGE", "That file is too big. Please upload a PDF under 5 MB.")
    if not pdf_bytes.startswith(b"%PDF"):
        raise ResumeError("NOT_PDF", "The uploaded file is not a PDF. Please upload another text-based PDF.")


def extract_text(pdf_bytes):
    # PDF Text Extractor: pypdf reads the PDF from memory, nothing is saved to disk.
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        if reader.is_encrypted:
            raise ResumeError("UNREADABLE_PDF",
                              "This PDF is password-protected. Please upload an unlocked, text-based PDF.")
        if len(reader.pages) > MAX_PAGES:
            raise ResumeError("TOO_MANY_PAGES", f"That PDF has more than {MAX_PAGES} pages.")
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    except ResumeError:
        raise
    except Exception:
        # never put the resume content in the error message
        raise ResumeError("UNREADABLE_PDF", "This PDF could not be read. Please upload a text-based PDF.")


def clean_text(text):
    # Text Cleaner: tidy spaces and line breaks, keep headings and skill names.
    text = text.replace("\r", "\n").replace("\u00a0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    lines = [line.strip() for line in text.split("\n")]
    return "\n".join(line for line in lines if line)


def read_resume(pdf_bytes, patterns):
    # Output Builder: returns the resume profile, or raises ResumeError.
    from collector.skill_identifier import find_skills

    validate_upload(pdf_bytes)
    text = clean_text(extract_text(pdf_bytes))
    if len(text) < MIN_TEXT_CHARS:
        raise ResumeError(
            "UNREADABLE_PDF",
            "No readable text was found. Scanned PDFs need OCR, which this prototype "
            "does not support. Please upload a text-based PDF.",
        )
    return {"text": text, "skills": find_skills(text, patterns)}


if __name__ == "__main__":
    import sys

    from collector.skill_identifier import build_patterns, load_skills

    with open(sys.argv[1], "rb") as f:
        data = f.read()
    try:
        profile = read_resume(data, build_patterns(load_skills()))
    except ResumeError as err:
        print(err.code, "-", err.message)
    else:
        print("characters:", len(profile["text"]))
        print("skills:", profile["skills"])