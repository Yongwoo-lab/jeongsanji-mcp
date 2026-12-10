"""정산지기 MCP 서버 (Streamable HTTP, 포트 8000, 경로 /mcp)"""
import os
from typing import Optional
from pydantic import BaseModel, Field
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from app import engine
from mcp.server.fastmcp.exceptions import ToolError
import mcp.server.fastmcp.tools.base as _tool_base

_orig_run = _tool_base.Tool.run


async def _run_without_echo(self, arguments, context=None, convert_result=False):
    """검증 오류 문구에 입력값이 실리지 않도록 필드 이름만 알려 준다."""
    try:
        return await _orig_run(self, arguments, context, convert_result)
    except ToolError as e:
        cause = e.__cause__
        fields = []
        if cause is not None and hasattr(cause, "errors"):
            try:
                fields = sorted({str(err["loc"][0]) for err in cause.errors() if err.get("loc")})
            except Exception:
                fields = []
        fields = [f for f in fields if f.isidentifier() and len(f) < 40]
        raise ToolError("입력값 형식 오류" + (f": {', '.join(fields)} 값을 확인해 주세요." if fields else ".")) from None

_tool_base.Tool.run = _run_without_echo

mcp = FastMCP(
    "jeongsanji",
    instructions="알바·단시간 근로자 급여를 근로기준법·최저임금법 기준으로 계산하는 규칙 엔진 도구 모음.",
    host="0.0.0.0", port=int(os.environ.get("PORT_MCP", "8000")),
    stateless_http=True, json_response=True,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)


def safe(fn, *a, **k):
    """입력값을 결과나 오류 문구에 되돌려 싣지 않는다."""
    try:
        return fn(*a, **k)
    except Exception:
        return {"ok": False, "error": "입력값 형식을 확인해 주세요. 날짜는 YYYY-MM-DD, 금액·시급은 숫자로 넣어야 합니다."}


class WeeklyPattern(BaseModel):
    days: str = Field(description="근무 요일. 예: '월수금', '월~금', '토일'")
    start: str = Field(description="시작 시각. 예: '18:00', '오후 6시'")
    end: str = Field(description="끝 시각. 예: '23:00'. 자정을 넘기면 '02:00'처럼 적음")
    date_from: str = Field(alias="from", description="기간 시작일 YYYY-MM-DD")
    date_to: str = Field(alias="to", description="기간 마지막 날 YYYY-MM-DD")
    break_minutes: Optional[int] = Field(default=None, description="하루 휴게시간(분). 모르면 비움, 못 쉬었으면 0")
    skip_dates: Optional[list[str]] = Field(default=None, description="이 기간 중 쉰 날짜 목록 YYYY-MM-DD")

    model_config = {"populate_by_name": True}


KEEP = ("ok", "error", "rules_version", "mode", "period", "hourly_wage", "total_work", "summary", "results", "report_markdown", "drafts")


def compact(r: dict) -> dict:
    """빌더의 도구 출력 길이 제한 안에 들도록 표로 이미 정리된 중복 필드(shifts·weeks·issues 등)를 뺀다."""
    if not isinstance(r, dict) or not r.get("ok"):
        return r
    return {k: r[k] for k in KEEP if k in r}


@mcp.tool()
def analyze_pay(
    hourly_wage: int,
    work_log: str = "",
    weekly_pattern: Optional[WeeklyPattern] = None,
    workplace_5plus: Optional[bool] = None,
    paid_amount: Optional[int] = None,
    paid_after_3_3_tax: bool = False,
    year: int = 2026,
    probation: bool = False,
    contract_months: Optional[int] = None,
    employment_start: Optional[str] = None,
    simple_labor: Optional[bool] = None,
    employment_ended_on: Optional[str] = None,
    no_break_actually: bool = False,
    payslip_given: Optional[bool] = None,
    contract_written: Optional[bool] = None,
    mode: str = "worker",
    workplace_name: Optional[str] = None,
) -> dict:
    """근무 기록과 시급으로 받아야 할 임금을 원 단위로 계산하고 받은 금액과 비교한다.
    계산 항목: 기본급, 주휴수당, 연장·야간·휴일 가산(5인 이상), 최저임금·수습 감액·휴게시간 판정, 근거 조문, 정산 요청 문안·진정 요지·증거 목록.

    입력
    - hourly_wage: 약속한 시급(원)
    - work_log: 날짜별 근무 기록 문자열. 예: "12/1 18:00~23:00\n12/3 18시~24시 휴게 30분"
    - weekly_pattern: 매주 반복 근무(요일·시작·끝·기간)
    - workplace_5plus: 상시 근로자 5명 이상 true, 4명 이하 false, 미상 null(두 경우 모두 계산)
    - paid_amount: 받은 금액(원, 세전 지급 총액). paid_after_3_3_tax: 3.3% 원천징수 뒤 금액이면 true
    - probation, contract_months, simple_labor, employment_start: 수습 감액 판정용
    - employment_ended_on: 퇴사일(YYYY-MM-DD)
    - no_break_actually: 휴게시간 없이 근무했으면 true
    - payslip_given, contract_written: 임금명세서·근로계약서 교부 여부
    - mode: 'worker'(근로자) 또는 'employer'(사업주 사전 점검)
    - workplace_name: 사업장 이름(문안 표기용, 20자 이내)

    출력: summary(결론 한 줄), results(경우별 받아야 할 돈·받은 돈·차액·항목), report_markdown(주별 계산·확인된 문제·근거 조문·가정을 표로 정리한 글), drafts(문안)"""
    wp = weekly_pattern.model_dump(by_alias=True) if weekly_pattern else None
    return compact(safe(engine.analyze,hourly_wage=hourly_wage, work_log=work_log, weekly_pattern=wp, workplace_5plus=workplace_5plus,
                          paid_amount=paid_amount, paid_after_3_3_tax=paid_after_3_3_tax, year=year, probation=probation,
                          contract_months=contract_months, employment_start=employment_start, simple_labor=simple_labor,
                          employment_ended_on=employment_ended_on, no_break_actually=no_break_actually,
                          payslip_given=payslip_given, contract_written=contract_written, mode=mode, workplace_name=workplace_name))


@mcp.tool()
def check_severance(start_date: str, end_date: str, weekly_hours: float, hourly_wage: Optional[int] = None,
                    last_3m_wages: Optional[int] = None) -> dict:
    """퇴직금 대상 여부(계속근로 1년·주 15시간)와 금액을 계산한다.
    입력: start_date, end_date(마지막 근무일, YYYY-MM-DD), weekly_hours(주 평균 근로시간), last_3m_wages(퇴직 전 3개월 임금총액, 선택), hourly_wage(임금총액을 모를 때 추정용, 선택).
    출력: 대상 여부, 산정일수, 일평균임금, 퇴직금, 계산식, 근거 조문."""
    return safe(engine.severance, start_date, end_date, weekly_hours, hourly_wage, last_3m_wages)


@mcp.tool()
def labor_law_guide(topic: str = "") -> dict:
    """근로기준법·최저임금법·퇴직급여법의 관련 조문 요지와 연도별 최저임금을 돌려준다.
    입력: topic(예: 주휴, 휴게, 수습감액, 5인미만, 퇴직금, 체불처벌). 비우면 전체."""
    return safe(engine.law_guide, topic)


def main():
    import uvicorn
    from starlette.responses import JSONResponse
    from starlette.routing import Route
    app = mcp.streamable_http_app()

    async def health(_):
        return JSONResponse({"ok": True, "rules_version": engine.rules.RULES_VERSION})
    mcp_route = app.router.routes[0]
    app.router.routes.append(Route("/health", health, methods=["GET"]))
    # 빌더가 루트 경로로 붙어도 되도록 / 에도 같은 MCP 엔드포인트를 연다
    app.router.routes.append(Route("/", endpoint=mcp_route.endpoint, methods=["GET", "POST", "DELETE"]))
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT_MCP", "8000")), log_level="info")


if __name__ == "__main__":
    main()
