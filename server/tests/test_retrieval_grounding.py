import pytest

from agent_service import grounding


@pytest.mark.parametrize("q,lang,article", [
    ("How long does shipping take?", "en", "shipping"),
    ("Do gift cards expire?", "en", "gift-cards"),
    ("Can I pay in instalments?", "en", "payment"),
    ("واپسی کی پالیسی کیا ہے؟", "ur", "returns"),
    ("اسٹور کب کھلتا ہے؟", "ur", "store"),
])
def test_retrieval_finds_the_article_in_every_store(agent, q, lang, article):
    hits = agent.retriever.search(q, lang, k=3)
    assert hits[0].article == article
    assert all(h.lang == lang for h in hits)


def test_answers_cite_their_source(agent):
    r = agent.chat("s1", "Can I return socks?")
    assert "Final-sale items, such as socks, cannot be returned" in r["reply"]
    assert r["sources"] == [{"n": 1, "article": "returns", "title": "Returns and refunds"}] and r["grounded"]


@pytest.mark.parametrize("q", ["What is the capital of France?", "Do you sell bikes?", "پاکستان کا دارالحکومت کیا ہے؟"])
def test_says_it_does_not_know_instead_of_guessing(agent, q):
    r = agent.chat("s2", q)
    assert r["route"] == "knowledge" and not r["sources"]
    assert "don't have that information" in r["reply"] or "معلومات ہمارے ہیلپ آرٹیکلز میں نہیں" in r["reply"]


SRC = ["Standard shipping is free on orders over $75 and takes 3 to 5 business days.", "Express shipping costs $15 and arrives in 2 business days."]


def test_grounding_keeps_supported_and_drops_made_up_sentences():
    res = grounding.check("Express shipping costs $15 and arrives in 2 business days. Express shipping costs $10. Shipping is free on all orders worldwide.", SRC)
    assert res["answer"] == "Express shipping costs $15 and arrives in 2 business days."
    assert len(res["removed"]) == 2 and res["grounded"] is False


def test_grounding_ignores_citation_marks():
    assert grounding.check("Express shipping costs $15 and arrives in 2 business days. [1]", SRC)["grounded"]


def test_llamaindex_store_embeds_text_itself():
    """The LlamaIndex index can also embed a plain-text query with the wrapped embedder."""
    from agent_service.retrieval import Retriever
    r = Retriever(store="llamaindex")
    model = r.store._embed_model()
    assert len(model.get_text_embedding("express shipping")) == r.vecs.shape[1]
    hits = r.store.index.as_retriever(similarity_top_k=3).retrieve("How much does express shipping cost?")
    assert hits[0].node.metadata["article"] == "shipping"
