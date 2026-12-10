"""Resume Reader: checks the uploaded PDF, pulls out the text, finds the skills.

Small classes, one job each (Single Responsibility):
  PdfValidator       - is it a PDF, and not too big?
  PypdfTextExtractor - reads the text with pypdf (a ResumeTextExtractor)
  ResumeTextCleaner  - tidies spaces and line breaks
  ResumeReader       - runs them in order and builds the ResumeProfile
The resume only lives in memory. Error messages never contain resume text.
"""
import io
import logging
import re

from pypdf import PdfReader

from core.interfaces import ResumeTextExtractor
from core.models import ResumeProfile

logging.getLogger("pypdf").setLevel(logging.ERROR)  # suppress pypdf warnings about missing fonts

MAX_BYTES = 5 * 1024 * 1024   # 5 MB upload limit
MAX_PAGES = 6
MIN_TEXT_CHARS = 300          # below this we assume a scanned / empty PDF


class ResumeError(Exception):
    """An error the web page can show to the student: a code plus a readable message."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


class PdfValidator:
    def validate(self, pdf_bytes):
        """Input Validator: is it a PDF within the size limit?"""
        if not pdf_bytes:
            raise ResumeError("NO_FILE", "Please choose a PDF resume to upload.")
        if len(pdf_bytes) > MAX_BYTES:
            raise ResumeError("TOO_LARGE", "That file is too big. Please upload a PDF under 5 MB.")
        if not pdf_bytes.startswith(b"%PDF"):
            raise ResumeError("NOT_PDF", "The uploaded file is not a PDF. Please upload another text-based PDF.")


class PypdfTextExtractor(ResumeTextExtractor):
    def extract_text(self, pdf_bytes):
        """pypdf reads the PDF from memory, nothing is saved to disk."""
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


class ResumeTextCleaner:
    def clean(self, text):
        """Tidy spaces and line breaks, keep headings and skill names."""
        text = text.replace("\r", "\n").replace("\u00a0", " ")
        text = re.sub(r"[ \t]+", " ", text)
        lines = [line.strip() for line in text.split("\n")]
        return "\n".join(line for line in lines if line)


class ResumeReader:
    def __init__(self, extractor, skills, validator=None, cleaner=None,
                 min_text_chars=MIN_TEXT_CHARS):
        self._extractor = extractor            # ResumeTextExtractor
        self._skills = skills                  # SkillFinder
        self._validator = validator or PdfValidator()
        self._cleaner = cleaner or ResumeTextCleaner()
        self._min_text_chars = min_text_chars

    def read(self, pdf_bytes):
        """Return a ResumeProfile, or raise ResumeError."""
        self._validator.validate(pdf_bytes)
        text = self._cleaner.clean(self._extractor.extract_text(pdf_bytes))
        if len(text) < self._min_text_chars:
            raise ResumeError(
                "UNREADABLE_PDF",
                "No readable text was found. Scanned PDFs need OCR, which this prototype "
                "does not support. Please upload a text-based PDF.",
            )
        return ResumeProfile(text=text, skills=self._skills.find_skills(text))
