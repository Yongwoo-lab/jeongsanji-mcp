"""심사용 테스트 시나리오 T1~T7 — 기획서에 같은 입력을 그대로 싣는다."""
SCENARIOS = {
    "T1": dict(title="편의점 야간 알바, 주휴수당 빠짐", fn="analyze", args=dict(
        hourly_wage=10320, paid_amount=433440,
        work_log="11/2 22:00~06:00\n11/4 22:00~06:00\n11/6 22:00~06:00\n11/9 22:00~06:00\n11/11 22:00~06:00\n11/13 22:00~06:00")),
    "T2": dict(title="카페(5인 이상), 시급이 최저임금 미만·성탄절 근무", fn="analyze", args=dict(
        hourly_wage=10000, workplace_5plus=True, paid_amount=500000, contract_written=False,
        work_log="12/21 10:00~19:00 휴게 1시간\n12/22 10:00~19:00 휴게 1시간\n12/23 10:00~21:00 휴게 1시간\n12/24 10:00~19:00 휴게 1시간\n12/25 10:00~19:00 휴게 1시간\n12/26 10:00~16:30 휴게 30분")),
    "T3": dict(title="주말 12시간 알바, 정상 지급", fn="analyze", args=dict(
        hourly_wage=10500, workplace_5plus=False, paid_amount=567000,
        weekly_pattern={"days": "토일", "start": "10:00", "end": "16:30", "from": "2026-11-01", "to": "2026-11-29", "break_minutes": 30})),
    "T4": dict(title="6개월 계약인데 수습이라며 90% 지급", fn="analyze", args=dict(
        hourly_wage=9288, probation=True, contract_months=6, simple_labor=False, workplace_5plus=False, paid_amount=743040,
        weekly_pattern={"days": "월~금", "start": "09:00", "end": "13:30", "from": "2026-11-02", "to": "2026-11-27", "break_minutes": 30})),
    "T5": dict(title="4시간 근무 휴게 생략(2026.12.10. 시행)", fn="analyze", args=dict(
        hourly_wage=10320, workplace_5plus=False,
        work_log="12/8 14:00~18:00 휴게 없음\n12/10 14:00~18:00 휴게 생략 요청\n12/11 14:00~18:00 휴게 생략 요청")),
    "T6": dict(title="사장님 모드: 이번 달 급여 미리 점검", fn="analyze", args=dict(
        hourly_wage=10320, workplace_5plus=False, mode="employer", workplace_name="정산분식",
        weekly_pattern={"days": "월~금", "start": "11:00", "end": "15:30", "from": "2026-11-02", "to": "2026-11-27", "break_minutes": 30})),
    "T7": dict(title="퇴직금 대상 여부와 금액", fn="severance", args=dict(
        start_date="2025-10-01", end_date="2026-11-30", weekly_hours=20, hourly_wage=10320)),
}

if __name__ == "__main__":
    import json, sys
    from app import engine
    for k, s in SCENARIOS.items():
        r = engine.analyze(**s["args"]) if s["fn"] == "analyze" else engine.severance(**s["args"])
        if s["fn"] == "analyze":
            print(k, s["title"], [(x["경우"], x["받아야할돈"], x["받은돈"], x["차액"]) for x in r["results"]], [i["title"] for i in r["issues"]])
        else:
            print(k, s["title"], {kk: r[kk] for kk in ("대상", "퇴직금", "계산식") if kk in r})
