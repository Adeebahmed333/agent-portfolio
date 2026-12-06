"""The knowledge base is built only from public documentation: every article must cite a public URL."""
from collections import Counter

from triage.data import generate
from triage.llm import Router
from triage.tools import KNOWLEDGE, TicketStore

CATEGORIES = {"application", "job_failure", "auth", "network", "disk", "database", "other"}


def test_every_article_cites_a_public_source_and_has_steps():
    assert len(KNOWLEDGE) >= 10
    ids = Counter(a["id"] for a in KNOWLEDGE)
    assert all(n == 1 for n in ids.values()), ids
    for a in KNOWLEDGE:
        assert a["source"].startswith("https://"), a["id"]
        assert all(u.startswith("https://") for u in a["also"]), a["id"]
        assert a["category"] in CATEGORIES, a["id"]
        assert a["steps"] and a["summary"] and a["keywords"], a["id"]


def test_every_category_has_an_article():
    assert {a["category"] for a in KNOWLEDGE} == CATEGORIES


def test_enrich_returns_articles_of_the_predicted_category_first():
    store, router = TicketStore(), Router()
    for t in generate(60, seed=9):
        store.load(t)
        c = router.classify(t.agent_view())
        hits = store.search_knowledge(t.id, f"{t.title} {t.description}", category=c["category"])
        assert hits and hits[0]["category"] == c["category"], (t.id, c, [h["id"] for h in hits])


def test_engine_specific_articles_match_the_right_engine():
    store = TicketStore()
    t = generate(1)[0]
    store.load(t)
    my = store.search_knowledge(t.id, "mysql-crm: one session holding locks, others waiting", category="database")
    pg = store.search_knowledge(t.id, "pg-orders: one session holding locks, others waiting", category="database")
    assert my[0]["id"] == "KB-DB-03" and all(h["id"] != "KB-DB-01" for h in my)
    assert pg[0]["id"] == "KB-DB-01" and all(h["id"] != "KB-DB-03" for h in pg)
