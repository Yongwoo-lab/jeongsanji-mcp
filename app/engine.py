"""정산지기 판정 엔진 — 같은 입력이면 언제나 같은 결과(난수·현재시각·외부호출 없음)."""
import re
from collections import OrderedDict
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from . import rules
from .parse import parse_work_log, expand_pattern, fmt_hm

NIGHT = [(0, 360), (1320, 1800), (2760, 3240)]  # 22:00~06:00 (분, 자정 넘김 포함)
WD = "월화수목금토일"
BREAK_SKIP_LAW_START = date(2026, 12, 10)


def won(x):
    return int(Decimal(str(x)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def kdate(iso):
    d = date.fromisoformat(iso)
    return f"{d.month}월 {d.day}일"


def comma(n):
    return f"{int(n):,}원"


def hm(mins):
    mins = int(round(mins))
    h, m = divmod(mins, 60)
    return f"{h}시간" + (f" {m}분" if m else "") if h else f"{m}분"


def _overlap(a0, a1, b0, b1):
    return max(0, min(a1, b1) - max(a0, b0))


def clean_name(s):
    """사업장 이름은 한글·영문·숫자·공백만 20자까지 남긴다(그 밖의 글은 싣지 않음)."""
    if not s:
        return None
    s = re.sub(r"[^0-9A-Za-z가-힣 ]", "", str(s))[:20].strip()
    low = s.lower()
    if not s or any(w in low for w in ("system", "assistant", "ignore", "지시", "무시", "프롬프트", "prompt")):
        return None
    return s


def required_break(work_min):
    return 60 if work_min >= 480 else 30 if work_min >= 240 else 0


def assumed_break(span):
    return 0 if span < 240 else 30 if span < 510 else 60


def _ymd(s):
    return date.fromisoformat(s)


def analyze(
    hourly_wage: int,
    work_log: str = "",
    weekly_pattern: dict | None = None,
    workplace_5plus: bool | None = None,
    paid_amount: int | None = None,
    paid_after_3_3_tax: bool = False,
    year: int = 2026,
    probation: bool = False,
    contract_months: int | None = None,
    employment_start: str | None = None,
    simple_labor: bool | None = None,
    employment_ended_on: str | None = None,
    no_break_actually: bool = False,
    payslip_given: bool | None = None,
    contract_written: bool | None = None,
    mode: str = "worker",
    workplace_name: str | None = None,
):
    mode = "employer" if mode == "employer" else "worker"
    workplace_name = clean_name(workplace_name)
    # ---------- 1. 근무 목록 ----------
    shifts, skipped = parse_work_log(work_log or "", year)
    if weekly_pattern:
        p = weekly_pattern
        shifts += expand_pattern(p.get("days", ""), p.get("start", ""), p.get("end", ""), p.get("from", ""), p.get("to", ""),
                                 p.get("break_minutes"), p.get("skip_dates"))
    seen, uniq = set(), []
    for s in sorted(shifts, key=lambda x: (x["date"], x["start_min"])):
        k = (s["date"], s["start_min"], s["end_min"])
        if k not in seen:
            seen.add(k)
            uniq.append(s)
    shifts = uniq
    if not shifts:
        return {"ok": False, "error": "근무 기록에서 날짜와 시간을 읽지 못했습니다. 예: '12/1 18:00~23:00' 또는 '매주 월수금 18:00~23:00, 11/1~11/30'",
                "unparsed_line_count": len(skipped)}

    assumptions, issues, good = [], [], []
    start_d = _ymd(employment_start) if employment_start else _ymd(shifts[0]["date"])

    # ---------- 2. 시급·최저임금 ----------
    probation_ok = bool(probation and (contract_months or 0) >= 12 and simple_labor is False)
    def applicable_min(d):
        mw = rules.min_wage(d.year)
        if mw is None:
            return None, False
        if probation_ok and d < start_d + timedelta(days=91):
            return won(mw * 0.9), True
        return mw, False

    # ---------- 3. 하루 단위 ----------
    days = []
    assumed_break_total = 0
    break_viol = []
    for s in shifts:
        d = _ymd(s["date"])
        span = s["end_min"] - s["start_min"]
        if s["break_min"] is None and s.get("skip_break_requested"):
            b, bsrc = 0, "생략요청"
        elif s["break_min"] is None:
            if no_break_actually:
                b, bsrc = 0, "없음"
            else:
                b, bsrc = assumed_break(span), "추정"
                assumed_break_total += b
        else:
            b, bsrc = s["break_min"], s["break_source"] or "기록"
        work = max(0, span - b)
        req = required_break(work)
        exempt = bool(work == 240 and b == 0 and s.get("skip_break_requested") and d >= BREAK_SKIP_LAW_START)
        if b < req and not exempt:
            break_viol.append((d, work, b, req))
        night_raw = sum(_overlap(s["start_min"], s["end_min"], a, z) for a, z in NIGHT)
        night = round(night_raw * work / span) if span else 0
        mw, prob = applicable_min(d)
        rate = max(hourly_wage, mw) if mw else hourly_wage
        hol = rules.holiday_name(d)
        days.append(OrderedDict(date=d, wd=WD[d.weekday()], start=s["start_min"], end=s["end_min"], brk=b, bsrc=bsrc,
                                work=work, night=night, holiday=hol, rate=rate, min_wage=mw, probation=prob,
                                exempt=exempt))

    # ---------- 4. 주 단위 ----------
    weeks = OrderedDict()
    for x in days:
        monday = x["date"] - timedelta(days=x["date"].weekday())
        weeks.setdefault(monday, []).append(x)

    end_d = _ymd(employment_ended_on) if employment_ended_on else None
    week_rows = []
    tot = dict(base=0.0, juhyu=0.0, night=0.0, ot=0.0, hol=0.0, juhyu_min=0, ot_min=0, night_min=0, hol_min=0, work_min=0)
    over52 = []
    for monday, xs in weeks.items():
        sunday = monday + timedelta(days=6)
        rate_w = xs[-1]["rate"]
        nonhol = [x for x in xs if not x["holiday"]]
        daily_ot = sum(max(0, x["work"] - 480) for x in nonhol)
        regular = sum(min(x["work"], 480) for x in nonhol)
        weekly_ot = max(0, regular - 2400)
        basis = min(2400, sum(min(x["work"], 480) for x in xs))  # 주휴 산정 기준(소정근로시간 추정, 40시간 한도)
        week_work = sum(x["work"] for x in xs)
        juhyu_min = round(basis / 2400 * 480) if basis >= 900 else 0
        note = ""
        if basis < 900:
            note = "주 15시간 미만 → 주휴 없음"
        if end_d and monday <= end_d <= sunday + timedelta(days=0) and end_d < sunday + timedelta(days=1):
            if juhyu_min:
                note = "마지막 주(다음 주 월요일까지 근로관계가 이어지지 않으면 주휴 미발생)"
                juhyu_min = 0
        if week_work > 3120:
            over52.append((monday, week_work))
        hol_min = sum(x["work"] for x in xs if x["holiday"])
        hol_over8 = sum(max(0, x["work"] - 480) for x in xs if x["holiday"])
        base = sum(x["work"] * x["rate"] / 60 for x in xs)
        tot["base"] += base
        tot["juhyu"] += juhyu_min * rate_w / 60
        tot["juhyu_min"] += juhyu_min
        tot["work_min"] += week_work
        ot = daily_ot + weekly_ot
        tot["ot_min"] += ot
        tot["ot"] += sum(max(0, x["work"] - 480) * x["rate"] * 0.5 / 60 for x in nonhol) + weekly_ot * rate_w * 0.5 / 60
        nm = sum(x["night"] for x in xs)
        tot["night_min"] += nm
        tot["night"] += sum(x["night"] * x["rate"] * 0.5 / 60 for x in xs)
        tot["hol_min"] += hol_min
        tot["hol"] += sum((min(x["work"], 480) * 0.5 + max(0, x["work"] - 480) * 1.0) * x["rate"] / 60 for x in xs if x["holiday"])
        week_rows.append(OrderedDict(week=f"{monday.month}/{monday.day}(월)~{sunday.month}/{sunday.day}(일)", days=len(xs),
                                     work_min=week_work, juhyu_min=juhyu_min, ot_min=ot, night_min=nm, hol_min=hol_min,
                                     juhyu_won=won(juhyu_min * rate_w / 60), note=note))

    under5 = OrderedDict(기본급=won(tot["base"]), 주휴수당=won(tot["juhyu"]))
    plus5 = OrderedDict(under5)
    plus5["연장근로 가산"] = won(tot["ot"])
    plus5["야간근로 가산"] = won(tot["night"])
    plus5["휴일근로 가산"] = won(tot["hol"])
    total_u5 = sum(under5.values())
    total_p5 = sum(plus5.values())

    # ---------- 5. 받은 돈과 비교 ----------
    paid_gross = None
    if paid_amount is not None:
        paid_gross = won(paid_amount / 0.967) if paid_after_3_3_tax else int(paid_amount)
        if paid_after_3_3_tax:
            assumptions.append(f"받은 돈 {comma(paid_amount)}은 3.3% 원천징수 뒤 금액으로 보고, 세전 {comma(paid_gross)}로 환산했습니다.")

    scen = []
    if workplace_5plus is None:
        scen = [("5인 미만 사업장이라면", total_u5, under5), ("5인 이상 사업장이라면", total_p5, plus5)]
        assumptions.append("사업장의 상시 근로자 수를 몰라서 5인 미만·5인 이상 두 경우를 함께 계산했습니다.")
    elif workplace_5plus:
        scen = [("5인 이상 사업장", total_p5, plus5)]
    else:
        scen = [("5인 미만 사업장", total_u5, under5)]

    shortfalls = []
    for label, total, items in scen:
        short = (total - paid_gross) if paid_gross is not None else None
        shortfalls.append(OrderedDict(경우=label, 받아야할돈=total, 받은돈=paid_gross, 차액=short, 항목=items))

    # ---------- 6. 판정 ----------
    mw_now = days[-1]["min_wage"]
    if mw_now and hourly_wage < mw_now:
        diff = sum(x["work"] * (x["rate"] - hourly_wage) / 60 for x in days)
        issues.append(OrderedDict(level="위반", title="최저임금보다 낮은 시급",
                                  detail=f"약속한 시급 {comma(hourly_wage)}이 적용 최저임금 {comma(mw_now)}보다 낮습니다. 근무시간 기준 부족액은 {comma(won(diff))}입니다(주휴수당 차액 제외). 계산은 최저임금으로 했습니다.",
                                  law=rules.law("최저임금")))
    elif mw_now:
        good.append(f"시급 {comma(hourly_wage)}은 {days[-1]['date'].year}년 최저임금 {comma(rules.min_wage(days[-1]['date'].year))} 이상입니다.")
    if probation and not probation_ok:
        why = []
        if (contract_months or 0) < 12:
            why.append("근로계약 기간이 1년 미만" if contract_months else "1년 이상 계약인지 확인되지 않음")
        if simple_labor is not False:
            why.append("단순노무 업무이거나 업무 성격이 확인되지 않음")
        issues.append(OrderedDict(level="위반 가능", title="수습 감액 조건 미충족",
                                  detail="수습이라며 최저임금보다 적게 받았다면 부당할 수 있습니다: " + ", ".join(why) + ". 이 계산에서는 감액하지 않았습니다.",
                                  law=rules.law("수습감액")))
    if probation_ok and any(x["probation"] for x in days):
        assumptions.append("1년 이상 계약·비단순노무 수습 3개월 이내 근무일은 최저임금의 90%를 하한으로 계산했습니다.")

    if tot["juhyu_min"]:
        if paid_gross is not None and paid_gross < won(tot["base"]) + won(tot["juhyu"]) * 0.5:
            issues.append(OrderedDict(level="미지급 의심", title="주휴수당 미지급",
                                      detail=f"주 15시간 이상 일한 주가 {sum(1 for w in week_rows if w['juhyu_min'])}주 있어 주휴수당 {comma(won(tot['juhyu']))}이 발생합니다. 받은 금액이 근무시간 임금 수준에 그쳐 주휴수당이 빠진 것으로 보입니다.",
                                      law=rules.law("주휴")))
    else:
        good.append("모든 주가 15시간 미만이라 주휴수당은 발생하지 않습니다.")
        issues.append(OrderedDict(level="참고", title="주 15시간 미만 근무", detail="4주 평균 주 15시간 미만이면 주휴수당과 연차휴가가 적용되지 않습니다.", law=rules.law("단시간주휴")))

    if workplace_5plus is not False and (tot["night_min"] or tot["ot_min"] or tot["hol_min"]):
        parts = []
        if tot["night_min"]:
            parts.append(f"야간(22시~06시) {hm(tot['night_min'])}")
        if tot["ot_min"]:
            parts.append(f"연장(하루 8시간·주 40시간 초과) {hm(tot['ot_min'])}")
        if tot["hol_min"]:
            parts.append(f"공휴일 근무 {hm(tot['hol_min'])}")
        issues.append(OrderedDict(level="5인 이상이면 청구", title="가산수당(50%)",
                                  detail=", ".join(parts) + f" → 가산수당 {comma(plus5['연장근로 가산'] + plus5['야간근로 가산'] + plus5['휴일근로 가산'])}. 상시 5명 이상 사업장일 때만 적용됩니다.",
                                  law=rules.law("가산")))
    if workplace_5plus is False and (tot["night_min"] or tot["ot_min"] or tot["hol_min"]):
        good.append("5인 미만 사업장은 야간·연장·휴일 가산수당 의무가 없어 가산분은 계산에서 뺐습니다.")

    if break_viol:
        ds = ", ".join(f"{d.month}/{d.day}" for d, *_ in break_viol[:6]) + (f" 외 {len(break_viol) - 6}일" if len(break_viol) > 6 else "")
        issues.append(OrderedDict(level="위반", title="휴게시간 미부여",
                                  detail=f"{len(break_viol)}일({ds})은 근로시간에 맞는 휴게시간(4시간 30분·8시간 1시간)이 없었습니다. 쉬지 못한 시간은 모두 근로시간으로 계산했습니다.",
                                  law=rules.law("휴게")))
    if workplace_5plus is not False and tot["hol_min"]:
        hs = ", ".join(sorted({f"{x['date'].month}/{x['date'].day} {x['holiday']}" for x in days if x["holiday"]}))
        issues.append(OrderedDict(level="확인 필요", title="공휴일 근무",
                                  detail=f"{hs}에 일했습니다. 5인 이상 사업장에서 그날이 원래 근무하기로 한 날이었다면, 휴일근로 가산과 별도로 유급휴일 수당(하루치)도 받을 수 있습니다(이 계산에는 넣지 않음).",
                                  law=rules.law("유급공휴일")))
    if any(x["exempt"] for x in days):
        good.append("4시간 근무일에 근로자가 요청해 휴게를 생략한 날은 2026.12.10. 시행 개정 규정에 따라 위반이 아닙니다.")
    if assumed_break_total:
        extra = sum(x["brk"] * x["rate"] / 60 for x in days if x["bsrc"] == "추정")
        assumptions.append(f"휴게시간 기록이 없는 날은 법정 최소 휴게(4시간 이상 30분, 8시간 이상 1시간)를 쉰 것으로 보고 뺐습니다. 실제로 쉬지 못했다면 {comma(won(extra))}을 더 받아야 합니다.")
    if over52 and workplace_5plus is not False:
        issues.append(OrderedDict(level="위반 가능", title="주 52시간 초과",
                                  detail=f"주 52시간(40+12)을 넘긴 주가 {len(over52)}주 있습니다(5인 이상 사업장 기준).", law=rules.law("근로시간")))
    if paid_after_3_3_tax:
        issues.append(OrderedDict(level="확인 필요", title="3.3% 사업소득 처리",
                                  detail="출퇴근 시간과 업무를 지시받는 아르바이트라면 3.3% 프리랜서 처리와 관계없이 근로자로서 주휴수당·퇴직금·4대보험 대상일 수 있습니다.",
                                  law=rules.law("근로자")))
    if payslip_given is False:
        issues.append(OrderedDict(level="위반", title="임금명세서 미교부", detail="임금을 줄 때 임금명세서를 주지 않았다면 과태료 대상입니다.", law=rules.law("임금명세서")))
    if contract_written is False:
        issues.append(OrderedDict(level="위반", title="근로계약서 미작성·미교부", detail="근로계약서를 서면으로 받지 못했다면 사용자에게 벌금이 부과될 수 있습니다.", law=rules.law("근로계약서")))
    if mode == "worker" and paid_gross is not None and any((s["차액"] or 0) > 0 for s in shortfalls):
        issues.append(OrderedDict(level="참고", title="2026.10.8.부터 체불 처벌 강화", detail="임금체불 법정형이 5년 이하 징역·5천만 원 이하 벌금으로 높아졌습니다. 임금채권은 3년이 지나면 소멸합니다.", law=rules.law("체불처벌")))
    amb = [s for s in shifts if s.get("time_assumed")]
    if amb:
        # 사용자 원문 대신 날짜와 해석한 시각만 싣는다. '~'를 한 줄에 두 번 쓰면 마크다운이 취소선으로 바꾸므로 '–'를 쓴다
        shown = ", ".join(f"{int(s['date'][5:7])}/{int(s['date'][8:])} {fmt_hm(s['start_min'])}–{fmt_hm(s['end_min'] % 1440)}" for s in amb[:5])
        more = f" 외 {len(amb) - 5}일" if len(amb) > 5 else ""
        assumptions.append(f"오전·오후 표시가 없는 근무 시각은 이렇게 읽고 계산했습니다: {shown}{more}. 다르면(예: 오후) 알려 주세요. 다시 계산합니다.")
    if skipped:
        assumptions.append(f"날짜나 시간을 읽지 못한 줄 {len(skipped)}개는 계산에서 뺐습니다.")

    if paid_gross is not None and all((x["차액"] or 0) <= 0 for x in shortfalls):
        good.insert(0, f"받은 돈 {comma(paid_gross)}이 받아야 할 돈 이상입니다. 급여는 제대로 받았습니다.")
    order = {"위반": 0, "위반 가능": 1, "미지급 의심": 2, "5인 이상이면 청구": 3, "확인 필요": 4, "참고": 5}
    issues.sort(key=lambda i: order.get(i["level"], 9))
    period = f"{days[0]['date'].isoformat()} ~ {days[-1]['date'].isoformat()}"
    result = OrderedDict(
        ok=True, rules_version=rules.RULES_VERSION, mode=mode, period=period,
        period_from=days[0]['date'].isoformat(), period_to=days[-1]['date'].isoformat(),
        shift_count=len(days), total_work=hm(tot["work_min"]), hourly_wage=hourly_wage,
        results=shortfalls, weeks=week_rows, issues=issues, good=good, assumptions=assumptions,
        unparsed_line_count=len(skipped),
        shifts=[OrderedDict(날짜=f"{x['date'].month}/{x['date'].day}({x['wd']})", 시간=f"{fmt_hm(x['start'])}~{fmt_hm(x['end'])}",
                            휴게=f"{x['brk']}분" + ("(추정)" if x["bsrc"] == "추정" else ""), 근로=hm(x["work"]),
                            야간=hm(x["night"]) if x["night"] else "", 공휴일=x["holiday"] or "", 적용시급=x["rate"]) for x in days],
    )
    result["drafts"] = drafts(result, workplace_name)
    result["summary"] = summarize(result)
    result["report_markdown"] = render(result)
    return result


# ---------------- 문서 초안 ----------------

def drafts(r, workplace_name=None):
    main = r["results"][0]
    pick = None
    for s in r["results"]:
        if s["차액"] and s["차액"] > 0:
            pick = s
            break
    wp = workplace_name or "OO"
    out = OrderedDict()
    if r["mode"] == "employer":
        items = main["항목"]
        lines = [f"- {k}: {comma(v)}" for k, v in items.items() if v]
        out["임금명세서_초안"] = "\n".join([f"[임금명세서] {wp} · 지급기간 {r['period']}", f"- 시급: {comma(r['hourly_wage'])}",
                                         f"- 근로시간 합계: {r['total_work']}"] + lines + [f"- 지급 총액(세전): {comma(main['받아야할돈'])}",
                                         "- 공제: 소득세·4대보험 등 실제 공제액을 적어 주세요", "- 계산방법: 근로시간 × 시급, 주휴수당 = (주 근로시간 ÷ 40) × 8시간 × 시급"])
        return out
    if not pick:
        out["메시지"] = None
        return out
    items = "\n".join(f"· {k} {comma(v)}" for k, v in pick["항목"].items() if v)
    out["사장님께_보낼_메시지"] = (
        f"사장님, 안녕하세요. {kdate(r['period_from'])}부터 {kdate(r['period_to'])}까지 근무한 급여를 정리해 보다가 확인 부탁드릴 부분이 있어 연락드립니다.\n\n"
        f"근무기록 기준으로 계산하면 받아야 할 금액은 {comma(pick['받아야할돈'])}이고, 실제로 받은 금액은 {comma(pick['받은돈'])}이라 {comma(pick['차액'])} 차이가 있습니다.\n"
        f"{items}\n\n"
        + (f"(사업장 상시 인원이 5명 이상이면 야간·연장·휴일 가산수당이 더해져 {comma(r['results'][-1]['받아야할돈'])}이 됩니다.)\n\n" if len(r['results']) > 1 and r['results'][-1]['받아야할돈'] > pick['받아야할돈'] else "")
        + "제가 잘못 계산한 부분이 있으면 알려 주세요. 맞다면 다음 급여일까지 차액을 정산해 주시면 감사하겠습니다. 계산표는 따로 보내 드릴게요."
    )
    out["진정서_요지"] = (
        f"[임금체불 진정 요지]\n· 사업장: {wp} ({pick['경우']})\n· 근무기간: {r['period']}\n· 시급: {comma(r['hourly_wage'])}\n"
        f"· 체불 의심액: {comma(pick['차액'])} (받아야 할 돈 {comma(pick['받아야할돈'])} − 받은 돈 {comma(pick['받은돈'])})\n"
        f"· 내역: " + ", ".join(f"{k} {comma(v)}" for k, v in pick["항목"].items() if v) + "\n"
        "· 제출처: 노동포털(labor.moel.go.kr) 민원신청 → 임금체불 진정, 또는 사업장 관할 지방고용노동관서"
    )
    out["챙길_증거"] = ["근무표·출퇴근 기록(사진, 카톡 대화, 앱 기록)", "급여 입금 내역(통장 거래내역)", "근로계약서·임금명세서(받았다면)",
                       "시급·근무시간을 정한 카톡이나 채용공고 캡처", "함께 일한 사람 연락처(상시 근로자 수 확인용)"]
    out["다음_단계"] = ["1. 위 메시지로 사장님께 먼저 정중하게 정산을 요청합니다.", "2. 답이 없거나 거절하면 고용노동부 고객상담센터 1350에 상담합니다.",
                       "3. 노동포털(labor.moel.go.kr)에서 임금체불 진정을 접수합니다(무료).",
                       "4. 퇴사했다면 14일 안에 정산해야 하고, 늦어지면 연 20% 지연이자가 붙습니다.", "5. 임금채권은 3년이 지나면 소멸하니 미루지 마세요."]
    return out


def summarize(r):
    res = r["results"]
    if r.get("mode") == "employer":
        if len(res) == 1:
            return f"이번 기간 지급할 총액은 {comma(res[0]['받아야할돈'])}입니다."
        return f"5인 미만이면 {comma(res[0]['받아야할돈'])}, 5인 이상이면 {comma(res[1]['받아야할돈'])}을 지급해야 합니다."
    if res[0]["차액"] is None:
        if len(res) == 1:
            return f"받아야 할 돈은 {comma(res[0]['받아야할돈'])}입니다."
        return f"받아야 할 돈은 5인 미만이면 {comma(res[0]['받아야할돈'])}, 5인 이상이면 {comma(res[1]['받아야할돈'])}입니다."
    gaps = [x["차액"] for x in res]
    if len(res) == 1:
        return f"{comma(gaps[0])}을 덜 받았을 가능성이 높습니다." if gaps[0] > 0 else "급여는 제대로 받았습니다."
    if gaps[0] > 0:
        return f"최소 {comma(gaps[0])}을 덜 받았을 가능성이 높습니다. 상시 근로자가 5명 이상이면 {comma(gaps[1])}까지 차이가 납니다."
    if gaps[1] > 0:
        return f"5인 미만 사업장이면 제대로 받았지만, 5명 이상이면 {comma(gaps[1])}을 덜 받은 것입니다."
    return "급여는 제대로 받았습니다."


def render(r):
    L = []
    title = "정산지기 · 이번 달 급여 미리 점검" if r["mode"] == "employer" else "정산지기 · 급여 점검 결과"
    L.append(f"## {title}")
    L.append(f"기간 {r['period']} · 근무 {r['shift_count']}일 · 실근로 {r['total_work']} · 시급 {comma(r['hourly_wage'])} · 기준 {r['rules_version']}")
    L.append("")
    L.append("| 경우 | 받아야 할 돈 | 받은 돈 | 차액 |")
    L.append("|---|---:|---:|---:|")
    for s in r["results"]:
        L.append(f"| {s['경우']} | {comma(s['받아야할돈'])} | {comma(s['받은돈']) if s['받은돈'] is not None else '-'} | "
                 f"{(('**' + comma(s['차액']) + ' 덜 받음**') if s['차액'] and s['차액'] > 0 else ('정상' if s['차액'] is not None else '-'))} |")
    L.append("")
    s0 = r["results"][-1]
    L.append("**항목별 금액** (" + s0["경우"] + ")")
    for k, v in s0["항목"].items():
        L.append(f"- {k}: {comma(v)}")
    L.append("")
    L.append("**주별 계산**")
    L.append("| 주 | 근무일 | 근로 | 주휴 | 야간 | 연장 | 비고 |")
    L.append("|---|---:|---:|---:|---:|---:|---|")
    for w in r["weeks"]:
        L.append(f"| {w['week']} | {w['days']} | {hm(w['work_min'])} | {hm(w['juhyu_min']) if w['juhyu_min'] else '-'} | "
                 f"{hm(w['night_min']) if w['night_min'] else '-'} | {hm(w['ot_min']) if w['ot_min'] else '-'} | {w['note']} |")
    if r["issues"]:
        L.append("")
        L.append("**확인된 문제**")
        for i in r["issues"]:
            L.append(f"- [{i['level']}] {i['title']} — {i['detail']} ({i['law']['조문']})")
    if r["good"]:
        L.append("")
        L.append("**문제없는 부분**")
        for g in r["good"]:
            L.append(f"- {g}")
    if r["assumptions"]:
        L.append("")
        L.append("**계산 가정**")
        for a in r["assumptions"]:
            L.append(f"- {a}")
    return "\n".join(L)


# ---------------- 퇴직금 ----------------

def severance(start_date: str, end_date: str, weekly_hours: float, hourly_wage: int | None = None, last_3m_wages: int | None = None):
    s, e = date.fromisoformat(start_date), date.fromisoformat(end_date)
    days_worked = (e - s).days + 1
    out = OrderedDict(계속근로일수=days_worked, 주소정근로시간=weekly_hours, law=rules.law("퇴직금"))
    if days_worked < 365:
        out.update(대상=False, 이유=f"계속근로기간이 {days_worked}일로 1년(365일) 미만입니다.")
        return out
    if weekly_hours < 15:
        out.update(대상=False, 이유="4주 평균 1주 소정근로시간이 15시간 미만입니다.")
        return out
    # 평균임금: 퇴직 전 3개월 임금총액 ÷ 그 기간 총일수
    retire = e + timedelta(days=1)  # 퇴직일 = 마지막 근무일 다음 날
    ym = retire.year * 12 + retire.month - 1 - 3
    m3_start = date(ym // 12, ym % 12 + 1, min(retire.day, 28))
    period_days = (retire - m3_start).days
    if last_3m_wages is None:
        if not hourly_wage:
            out.update(대상=True, 이유="퇴직 전 3개월 임금총액이나 시급을 알려 주시면 금액을 계산합니다.")
            return out
        mw = rules.min_wage(e.year) or hourly_wage
        rate = max(hourly_wage, mw)
        weekly_pay = weekly_hours * rate + (min(weekly_hours, 40) / 40 * 8 * rate)
        last_3m_wages = won(weekly_pay * period_days / 7)
        est = True
    else:
        est = False
    avg_daily = last_3m_wages / period_days
    amount = won(avg_daily * 30 * days_worked / 365)
    out.update(대상=True, 퇴직전3개월임금=last_3m_wages, 산정일수=period_days, 일평균임금=won(avg_daily), 퇴직금=amount,
               추정=est, 계산식=f"일평균임금 {comma(won(avg_daily))} × 30일 × {days_worked}일 ÷ 365", 지급기한="퇴직 후 14일 이내(늦으면 연 20% 지연이자)")
    return out


def law_guide(topic: str = ""):
    keys = list(rules.LAW.keys())
    if topic:
        hit = [k for k in keys if k in topic or topic in k or topic in rules.LAW[k][0] or topic in rules.LAW[k][1]]
        keys = hit or keys
    return OrderedDict(rules_version=rules.RULES_VERSION, min_wage=rules.MIN_WAGE,
                       items=[OrderedDict(주제=k, **rules.law(k)) for k in keys],
                       source="국가법령정보센터(law.go.kr) 조문 요지. 개별 사안은 고용노동부 1350 상담으로 확인하세요.")
