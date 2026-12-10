import json, pathlib
from app import engine
from scenarios import SCENARIOS

EXP = {"T1": [557280, 789480], "T2": [629520], "T3": [567000], "T4": [990720], "T5": [123840], "T6": [990720]}


def run(k):
    s = SCENARIOS[k]
    return engine.analyze(**s["args"]) if s["fn"] == "analyze" else engine.severance(**s["args"])


def test_amounts():
    for k, v in EXP.items():
        assert [x["받아야할돈"] for x in run(k)["results"]] == v, k


def test_severance():
    r = run("T7")
    assert r["대상"] and r["퇴직금"] == 1238885 and r["산정일수"] == 91


def test_same_result_every_time():
    for k in SCENARIOS:
        a = json.dumps(run(k), ensure_ascii=False, default=str)
        for _ in range(3):
            assert json.dumps(run(k), ensure_ascii=False, default=str) == a, k


def test_rules():
    r = run("T4")
    assert any(i["title"] == "수습 감액 조건 미충족" for i in r["issues"])
    r5 = run("T5")
    assert sum(1 for i in r5["issues"] if i["title"] == "휴게시간 미부여") == 1
    assert run("T3")["results"][0]["차액"] == 0


def test_parse_variants():
    from app.parse import parse_work_log
    s, sk = parse_work_log("12월 3일 오후 6시~11시\n12.5 (금) 17:30~22:30 휴게30분\n2026-12-07 9시반-13시\n메모: 대타", 2026)
    assert [(x["date"], x["start_min"], x["end_min"]) for x in s] == [("2026-12-03", 1080, 1380), ("2026-12-05", 1050, 1350), ("2026-12-07", 570, 780)]
    assert sk == ["메모: 대타"]


def test_ambiguous_time_is_stated():
    base = dict(hourly_wage=10320, paid_amount=50000)
    r = engine.analyze(work_log="12/2 6시~11시", **base)
    a = [x for x in r["assumptions"] if "오전·오후" in x]
    assert a and "12/2 06:00–11:00" in a[0] and "6시~11시" not in a[0]
    two = [x for x in engine.analyze(work_log="12/2 6시~11시\n12/4 6시~11시", **base)["assumptions"] if "오전·오후" in x][0]
    assert "12/4 06:00–11:00" in two and "~" not in two  # 취소선 방지
    for clear in ("12/2 06:00~11:00", "12/2 오후 6시~11시", "12/2 18시~23시", "12/2 22시~익일 6시"):
        assert not any("오전·오후" in x for x in engine.analyze(work_log=clear, **base)["assumptions"]), clear


def test_3_3_cites_worker_definition():
    r = engine.analyze(work_log="12/1 18:00~22:00", hourly_wage=11000, paid_amount=40000, paid_after_3_3_tax=True)
    i = [x for x in r["issues"] if "3.3%" in x["title"]][0]
    assert i["law"]["조문"].startswith("근로기준법 제2조")
