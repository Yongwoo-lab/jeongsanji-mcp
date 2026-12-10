"""근무 기록 문장 → 근무 목록. 같은 글이면 언제나 같은 결과(정규식만 사용)."""
import re
from datetime import date, timedelta

WD = {"월": 0, "화": 1, "수": 2, "목": 3, "금": 4, "토": 5, "일": 6}

_DATE = [
    re.compile(r"(?P<y>20\d{2})\s*[-./년]\s*(?P<m>\d{1,2})\s*[-./월]\s*(?P<d>\d{1,2})\s*일?"),
    re.compile(r"(?<!\d)(?P<m>\d{1,2})\s*월\s*(?P<d>\d{1,2})\s*일"),
    re.compile(r"(?<![\d:])(?P<m>\d{1,2})\s*[/.]\s*(?P<d>\d{1,2})(?![\d:])"),
]
# 시각: 18:00 / 18시 / 18시30분 / 18시 반 / 오후 6시 / 6시반
_T = r"(?:(?P<ap{n}>오전|오후|밤|새벽|저녁|아침)\s*)?(?P<h{n}>\d{{1,2}})\s*(?:[:시]\s*(?P<mi{n}>\d{{1,2}}|반)?\s*분?)?"
_RANGE = re.compile(_T.format(n=1) + r"\s*(?:~|-|–|〜|부터|에서)\s*(?:(?:익일|다음\s*날|다음날|담날)\s*)?" + _T.format(n=2) + r"\s*(?:까지)?")
_BREAK = re.compile(r"(?:휴게|쉬는\s*시간|브레이크|휴식)\s*(?:시간)?\s*(?:(?P<h>\d+(?:\.\d+)?)\s*시간)?\s*(?:(?P<m>\d+)\s*분?)?")
_NOBREAK = re.compile(r"(?:휴게|쉬는\s*시간|휴식|브레이크)\s*(?:시간)?\s*(?:없|x|X|0\s*분|못)")
_SKIPREQ = re.compile(r"(?:휴게\s*생략\s*요청|휴게\s*안\s*쓰기로|휴게\s*미사용\s*요청|휴게시간\s*생략)")


def _to_min(ap, h, mi, ref_start=None):
    h = int(h)
    m = 30 if mi == "반" else int(mi or 0)
    if ap in ("오후", "저녁", "밤") and h < 12:
        h += 12
    if ap in ("새벽",) and h == 12:
        h = 0
    if ap in ("오전", "아침") and h == 12:
        h = 0
    return h * 60 + m


def parse_range(text):
    m = _RANGE.search(text)
    if not m:
        return None
    g = m.groupdict()
    s = _to_min(g["ap1"], g["h1"], g["mi1"])
    e = _to_min(g["ap2"] or (g["ap1"] if g["ap1"] in ("오후", "저녁", "밤") and int(g["h2"]) < 12 else None), g["h2"], g["mi2"])
    if e <= s:
        e += 24 * 60  # 자정을 넘김(예: 22시~6시)
    if e - s > 20 * 60 or e - s <= 0:
        return None
    # 오전·오후 말이 없고 '6시~11시'처럼 두 시각이 모두 12 이하이며 ':' 표기도 아니면 오전·오후가 애매하다
    ambiguous = not (g["ap1"] or g["ap2"]) and ":" not in m.group(0) and int(g["h1"]) <= 12 and int(g["h2"]) <= 12
    return s, e, ambiguous


def parse_break(text):
    if _NOBREAK.search(text):
        return 0, "없음"
    m = _BREAK.search(text)
    if m and (m.group("h") or m.group("m")):
        mins = int(round(float(m.group("h") or 0) * 60)) + int(m.group("m") or 0)
        return mins, "기록"
    return None, None


def parse_work_log(text: str, year: int = 2026):
    """한 줄에 하루씩 적힌 근무 기록을 읽는다."""
    shifts, skipped = [], []
    for raw in re.split(r"[\n;]+|,(?=\s*\d{1,2}\s*[/.월])", text or ""):
        line = raw.strip()
        if not line:
            continue
        dt = None
        for rx in _DATE:
            m = rx.search(line)
            if m:
                y = int(m.groupdict().get("y") or year)
                try:
                    dt = date(y, int(m.group("m")), int(m.group("d")))
                except ValueError:
                    dt = None
                rest = line[: m.start()] + " " + line[m.end():]
                break
        if not dt:
            skipped.append(line)
            continue
        r = parse_range(rest)
        if not r:
            skipped.append(line)
            continue
        s, e, amb = r
        brk, src = parse_break(rest)
        shifts.append({"date": dt.isoformat(), "start_min": s, "end_min": e,
                       "break_min": brk, "break_source": src, "skip_break_requested": bool(_SKIPREQ.search(rest)),
                       "time_assumed": amb})
    shifts.sort(key=lambda x: (x["date"], x["start_min"]))
    return shifts, skipped


def expand_pattern(days: str, start: str, end: str, date_from: str, date_to: str, break_minutes=None, skip_dates=None):
    """매주 반복 근무 → 날짜별 근무. days 예: '월수금', '월~금', '토,일'"""
    days = days.replace(" ", "").replace(",", "")
    sel = set()
    m = re.fullmatch(r"([월화수목금토일])[~\-]([월화수목금토일])", days)
    if m:
        a, b = WD[m.group(1)], WD[m.group(2)]
        sel = set(range(a, b + 1)) if a <= b else set(range(a, 7)) | set(range(0, b + 1))
    else:
        sel = {WD[c] for c in days if c in WD}
    r = parse_range(f"{start}~{end}")
    if not r or not sel:
        return []
    s, e, amb = r
    d0, d1 = date.fromisoformat(date_from), date.fromisoformat(date_to)
    skip = set(skip_dates or [])
    out, d = [], d0
    while d <= d1:
        if d.weekday() in sel and d.isoformat() not in skip:
            out.append({"date": d.isoformat(), "start_min": s, "end_min": e,
                        "break_min": break_minutes, "break_source": "기록" if break_minutes is not None else None,
                        "skip_break_requested": False, "time_assumed": amb})
        d += timedelta(days=1)
    return out


def fmt_hm(mins):
    mins = int(mins)
    h, m = divmod(mins, 60)
    if h >= 24:
        return f"{h:02d}:{m:02d}"
    return f"{h:02d}:{m:02d}"
