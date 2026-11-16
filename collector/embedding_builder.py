from sentence_transformers import SentenceTransformer

MODEL_NAME = "all-MiniLM-L6-v2"
MAX_TOKENS = 250   # the model's limit is 256 word pieces, including 2 special tokens

_model = None


def get_model():
    # Load the model once, the first time it is needed.
    global _model
    if _model is None:
        _model = SentenceTransformer(MODEL_NAME)
    return _model


def count_tokens(text):
    return len(get_model().tokenizer.tokenize(text))


def job_text(record):
    return record["title"] + "\n" + record["description"]


def split_long_line(line, max_tokens):
    # A single line longer than the limit is cut into groups of words.
    pieces, current = [], []
    for word in line.split():
        candidate = " ".join(current + [word])
        if current and count_tokens(candidate) > max_tokens:
            pieces.append(" ".join(current))
            current = [word]
        else:
            current.append(word)
    if current:
        pieces.append(" ".join(current))
    return pieces


def split_into_sections(text, max_tokens=MAX_TOKENS):
    # Cut the text into consecutive sections that fit the model's input limit.
    pieces = []
    for line in text.split("\n"):
        if not line.strip():
            continue
        if count_tokens(line) > max_tokens:
            pieces.extend(split_long_line(line, max_tokens))
        else:
            pieces.append(line)

    sections, current, current_tokens = [], [], 0
    for piece in pieces:
        n = count_tokens(piece)
        if current and current_tokens + n > max_tokens:
            sections.append("\n".join(current))
            current, current_tokens = [], 0
        current.append(piece)
        current_tokens += n
    if current:
        sections.append("\n".join(current))
    return sections


def embed_sections(sections):
    # One 384-number vector per section; normalized so cosine similarity = dot product.
    return get_model().encode(sections, convert_to_numpy=True, normalize_embeddings=True)


if __name__ == "__main__":
    from collector.api_fetcher import fetch_board
    from collector.posting_cleaner import clean_job, find_repeated_lines

    raw_jobs = fetch_board("databricks")
    repeated = find_repeated_lines(raw_jobs)
    for raw in raw_jobs:
        record, reason = clean_job("databricks", raw, repeated)
        if record and record["title"].startswith("Software Engineering Intern"):
            sections = split_into_sections(job_text(record))
            vectors = embed_sections(sections)
            print(record["title"])
            print("sections:", len(sections))
            print("tokens per section:", [count_tokens(s) for s in sections])
            print("vector shape:", vectors.shape)
            break