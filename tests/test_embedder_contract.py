"""Contract tests for anything that claims to be an Embedder.

The MockEmbedder runs everywhere. The real MiniLM model runs too when it is installed
(your laptop). It is skipped automatically in CI, where PyTorch is not installed."""
import numpy as np
import pytest

from collector.embedding_builder import MAX_TOKENS, SectionSplitter
from tests.fakes import MockEmbedder


@pytest.fixture(params=["mock", pytest.param("minilm", marks=pytest.mark.integration)])
def embedder(request):
    if request.param == "mock":
        return MockEmbedder()
    pytest.importorskip("sentence_transformers")
    from collector.embedding_builder import MiniLMEmbedder
    real = MiniLMEmbedder()
    try:
        real.embed(["warm up"])
    except OSError:
        pytest.skip("the model is not downloaded and there is no internet")
    return real


def cosine(a, b):
    return float(np.dot(a, b))      # vectors are normalized, so the dot product is the cosine


def test_one_vector_of_384_numbers_per_section(embedder):
    vectors = embedder.embed(["python developer", "cooking pasta", "another section"])
    assert vectors.shape == (3, 384)


def test_vectors_have_length_one_so_dot_product_is_cosine(embedder):
    vectors = embedder.embed(["python developer", "cooking pasta"])
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1.0, atol=1e-3)


def test_the_same_text_always_gives_the_same_vector(embedder):
    vectors = embedder.embed(["python developer", "python developer"])
    assert np.allclose(vectors[0], vectors[1], atol=1e-5)


def test_the_model_has_a_name_to_store_with_each_job(embedder):
    assert isinstance(embedder.model_name, str) and embedder.model_name


def test_the_token_counter_counts_something_for_real_text(embedder):
    assert embedder.count_tokens("software engineering intern") >= 3


def test_similar_texts_are_closer_than_unrelated_texts(embedder):
    close_a, close_b, far = embedder.embed([
        "python developer who builds data tools",
        "software engineer writing python data pipelines",
        "baking sourdough bread with flour and water",
    ])
    assert cosine(close_a, close_b) > cosine(close_a, far)


def test_sections_made_by_the_splitter_fit_the_limit(embedder):
    text = "\n".join(f"line {i} about python and sql and data" for i in range(300))
    sections = SectionSplitter(embedder).split(text)
    assert len(sections) > 1
    assert all(embedder.count_tokens(s) <= MAX_TOKENS for s in sections)
