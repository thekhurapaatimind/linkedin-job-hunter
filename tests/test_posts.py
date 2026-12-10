import post_search_web as web
from post_evaluator import looks_like_hiring_post, evaluate_manager_post
from post_extractor import extract_post_id


def test_post_ids_are_distinct_and_stable():
    a = extract_post_id("https://www.linkedin.com/posts/jane-doe_hiring-java-activity-7141234567890123456-AbCd")
    b = extract_post_id("https://www.linkedin.com/posts/john-roe_hiring-java-activity-7149999999999999999-AbCd")
    assert a == "7141234567890123456" and b != a
    assert extract_post_id("https://x.com/p/1") == extract_post_id("https://x.com/p/1?utm=1")


def test_hiring_intent():
    assert looks_like_hiring_post("We're hiring SDE 2 Java engineers in Bangalore")
    assert not looks_like_hiring_post("Excited to share I completed my AWS certification")


def test_non_hiring_post_costs_no_llm_call(monkeypatch):
    import post_evaluator
    monkeypatch.setattr(post_evaluator, "chat_json", lambda *a, **k: (_ for _ in ()).throw(AssertionError("LLM")))
    assert evaluate_manager_post("p", "Jane", "Proud of my team shipping a release")["score"] == 0


def test_parse_public_post_html():
    html = ('<meta property="og:title" content="Jane Doe on LinkedIn: We are hiring">'
            '<meta property="og:description" content="We are hiring SDE 2 Java engineers. Mail jane@corp.com with your CV today.">')
    p = web.parse_post_html("https://www.linkedin.com/posts/jane_x-activity-7141234567890123456-Ab", html)
    assert p["author"] == "Jane Doe" and p["extracted_contact"] == "jane@corp.com"
    assert web.parse_post_html("u", '<meta property="og:title" content="Sign in"><meta property="og:description" content="short">') is None


def test_search_filters_non_post_urls(monkeypatch):
    monkeypatch.setattr(web, "BRAVE_API_KEY", "k")

    class R:
        def raise_for_status(self): pass
        def json(self):
            return {"web": {"results": [{"url": "https://www.linkedin.com/posts/a_b-activity-7141234567890123456-X?utm=1"},
                                        {"url": "https://www.linkedin.com/in/someone"},
                                        {"url": "https://example.com"}]}}
    monkeypatch.setattr(web.requests, "get", lambda *a, **k: R())
    assert web.search_post_urls("q") == ["https://www.linkedin.com/posts/a_b-activity-7141234567890123456-X"]


def test_web_search_counts_failures(monkeypatch):
    import post_search_web as web

    monkeypatch.setattr(web, "BRAVE_API_KEY", "")
    monkeypatch.setattr(web, "SERPER_API_KEY", "k")

    def boom(*a, **k):
        raise RuntimeError("quota")

    monkeypatch.setattr(web.requests, "post", boom)
    web.STATS.update(queries=0, errors=0)
    assert web.search_post_urls("hiring java") == []
    assert web.STATS == {"queries": 1, "errors": 1}
