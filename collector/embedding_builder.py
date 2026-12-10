"""Embedding Builder: turns text into vectors (numbers that stand for meaning).

MiniLMEmbedder  - the REAL model (all-MiniLM-L6-v2). It is loaded lazily, the first time
                  it is needed, and sentence_transformers is only imported then.
SectionSplitter - cuts a long text into sections that fit the model's input limit.
                  It only needs a TokenCounter, not the whole model (Interface Segregation).
"""
from core.interfaces import Embedder, TokenCounter

MODEL_NAME = "all-MiniLM-L6-v2"
MAX_TOKENS = 250   # the model's limit is 256 word pieces, including 2 special tokens


class MiniLMEmbedder(Embedder, TokenCounter):
    def __init__(self, model_name=MODEL_NAME):
        self._model_name = model_name
        self._model = None

    @property
    def model_name(self):
        return self._model_name

    def warm_up(self):
        """Load the model now (so the first search is not slow)."""
        self._load()

    def _load(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer   # imported only when needed
            self._model = SentenceTransformer(self._model_name)
        return self._model

    def count_tokens(self, text):
        return len(self._load().tokenizer.tokenize(text))

    def embed(self, sections):
        """One 384-number vector per section; normalized so cosine similarity = dot product."""
        return self._load().encode(sections, convert_to_numpy=True, normalize_embeddings=True)


class SectionSplitter:
    def __init__(self, token_counter, max_tokens=MAX_TOKENS):
        self._counter = token_counter
        self._max_tokens = max_tokens

    def split(self, text):
        """Cut the text into consecutive sections that fit the model's input limit."""
        pieces = []
        for line in text.split("\n"):
            if not line.strip():
                continue
            if self._counter.count_tokens(line) > self._max_tokens:
                pieces.extend(self._split_long_line(line))
            else:
                pieces.append(line)

        sections, current, current_tokens = [], [], 0
        for piece in pieces:
            n = self._counter.count_tokens(piece)
            if current and current_tokens + n > self._max_tokens:
                sections.append("\n".join(current))
                current, current_tokens = [], 0
            current.append(piece)
            current_tokens += n
        if current:
            sections.append("\n".join(current))
        return sections

    def _split_long_line(self, line):
        """A single line longer than the limit is cut into groups of words."""
        pieces, current = [], []
        for word in line.split():
            candidate = " ".join(current + [word])
            if current and self._counter.count_tokens(candidate) > self._max_tokens:
                pieces.append(" ".join(current))
                current = [word]
            else:
                current.append(word)
        if current:
            pieces.append(" ".join(current))
        return pieces


def job_text(record):
    """The text we embed and search for skills: title first, then the description."""
    return record["title"] + "\n" + record["description"]
