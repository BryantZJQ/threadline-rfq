from threadline import answers
from threadline.answers import Plan, Synthesis, answer, consistent, gather
from threadline.schema import Ask


def test_previous_hallucination(results):
    r = results[0]
    facts = gather(r, Plan(tool="compare", focus="all"), 0)
    bad = Synthesis(sentence="缺少公称直径信息。", evidence=[1, 2, 3])
    good = Synthesis(sentence="询价未注明材质等级，目录有 A2-70 和 A4-70。", evidence=[1, 2, 3])
    assert not consistent(bad, r, facts, 0)
    assert consistent(good, r, facts, 0)
    assert not consistent(good.model_copy(update={"evidence": [999]}), r, facts, 0)
    assert not consistent(
        good.model_copy(update={"sentence": good.sentence + "价格为 220。"}), r, facts, 0
    )


def test_why_prompt_keeps_vital_fields(results, monkeypatch):
    monkeypatch.setenv("THREADLINE_LLM_URL", "http://127.0.0.1:8766/v1")

    def output(*args):
        if args[2] is Plan:
            return Plan(tool="compare", focus="diameter")
        return Synthesis(sentence="公称直径未注明。", evidence=[1, 2, 3])

    monkeypatch.setattr(answers, "complete", output)
    result = answer(results[0], Ask(line="01", question="这行为什么不能直接匹配？"))
    assert result["trace"][1]["focus"] == "all"
    assert not result["summary"]
    assert result["mode"] == "fallback"
    assert "材质" in result["facts"][0]["text"]


def test_no_hosted_model(monkeypatch, results):
    for url in (
        "https://example.org/v1",
        "http://localhost.example.com/v1",
        "http://example.com@localhost/v1",
    ):
        monkeypatch.setenv("THREADLINE_LLM_URL", url)
        assert answers.endpoint() is None
        assert answer(results[0], Ask(line="01", question="不同点？"))["mode"] == "rules"


def test_local_model_unavailable_falls_back(monkeypatch, results):
    monkeypatch.setenv("THREADLINE_LLM_URL", "http://127.0.0.1:8766/v1")

    def down(*args):
        raise ValueError("malformed output")

    monkeypatch.setattr(answers, "complete", down)
    result = answer(results[2], Ask(line="03", question="length?", locale="en"))
    assert result["mode"] == "fallback"
    assert "35 mm" in result["facts"][0]["text"]


def test_commercial_questions_do_not_go_to_llm(monkeypatch, results):
    monkeypatch.setenv("THREADLINE_LLM_URL", "http://127.0.0.1:8766/v1")
    monkeypatch.setattr(answers, "complete", lambda *_: (_ for _ in ()).throw(AssertionError()))
    for question in ("推荐一个替代品", "多少钱", "Can I get a price?", "库存和交期呢？"):
        result = answer(results[2], Ask(line="03", question=question))
        assert "供应商" in result["facts"][0]["text"]
        assert result["trace"][1]["tool"] == "limits"


def test_synthesis_with_valid_evidence(monkeypatch, results):
    monkeypatch.setenv("THREADLINE_LLM_URL", "http://127.0.0.1:8766/v1")

    def output(*args):
        if args[2] is Plan:
            return Plan(tool="compare", focus="length")
        return Synthesis(
            sentence="The requested length is 35 mm but the candidate lists 30 mm.", evidence=[1, 2]
        )

    monkeypatch.setattr(answers, "complete", output)
    response = answer(results[2], Ask(line="03", question="What length?", locale="en"))
    assert response["mode"] == "generated"
    assert response["citations"] == [1, 2]
