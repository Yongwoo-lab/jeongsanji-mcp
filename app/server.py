"""정산지기 MCP 서버 (Streamable HTTP, 포트 8000, 경로 /mcp)"""
import os
from typing import Optional
from pydantic import BaseModel, Field
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from app import engine

mcp = FastMCP(
    "jeongsanji",
    instructions="알바·단시간 근로자의 급여를 근로기준법·최저임금법 기준으로 점검하는 도구 모음입니다. 금액 판정은 반드시 analyze_pay 결과만 사용하세요.",
    host="0.0.0.0", port=int(os.environ.get("PORT_MCP", "8000")),
    stateless_http=True, json_response=True,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)


class WeeklyPattern(BaseModel):
    days: str = Field(description="근무 요일. 예: '월수금', '월~금', '토일'")
    start: str = Field(description="시작 시각. 예: '18:00', '오후 6시'")
    end: str = Field(description="끝 시각. 예: '23:00'. 자정을 넘기면 '02:00'처럼 적음")
    date_from: str = Field(alias="from", description="기간 시작일 YYYY-MM-DD")
    date_to: str = Field(alias="to", description="기간 마지막 날 YYYY-MM-DD")
    break_minutes: Optional[int] = Field(default=None, description="하루 휴게시간(분). 모르면 비움, 못 쉬었으면 0")
    skip_dates: Optional[list[str]] = Field(default=None, description="이 기간 중 쉰 날짜 목록 YYYY-MM-DD")

    model_config = {"populate_by_name": True}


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
    """알바·단시간 근로 급여 점검(핵심 도구). 근무 기록과 시급으로 '받아야 할 돈'을 원 단위로 계산하고, 받은 돈과 비교해 차액·위반 사항·근거 조문·사장님께 보낼 메시지·진정서 요지·증거 목록까지 만든다.
    급여·주휴수당·야간/연장/공휴일 수당·최저임금·수습·휴게시간·체불 질문에는 항상 이 도구를 먼저 부른다.

    - hourly_wage: 약속한 시급(원)
    - work_log: 사용자가 적은 근무 기록 원문을 그대로 넣는다(가공 금지). 예: "12/1 18:00~23:00\\n12/3 18시~24시 휴게 30분"
    - weekly_pattern: "매주 월수금 18~23시, 11월 한 달"처럼 반복 근무만 말했을 때 사용
    - workplace_5plus: 상시 근로자 5명 이상이면 true, 4명 이하면 false, 모르면 비움(두 경우 모두 계산)
    - paid_amount: 실제로 받은 돈(원, 세전 지급 총액). 3.3% 떼고 입금된 금액이면 그 금액을 넣고 paid_after_3_3_tax=true. 4대보험을 뗀 실수령액만 알면 세전 지급 총액을 물어본다
    - probation/contract_months/simple_labor/employment_start: 수습 감액 판정용
    - employment_ended_on: 퇴사일(마지막 주 주휴 판정)
    - no_break_actually: 휴게시간 없이 일했다고 말했으면 true
    - mode: 근로자면 'worker', 사장님이 급여를 미리 점검하면 'employer'
    결과의 report_markdown을 그대로 보여 주고, 숫자는 결과에 있는 값만 쓴다."""
    wp = weekly_pattern.model_dump(by_alias=True) if weekly_pattern else None
    return engine.analyze(hourly_wage=hourly_wage, work_log=work_log, weekly_pattern=wp, workplace_5plus=workplace_5plus,
                          paid_amount=paid_amount, paid_after_3_3_tax=paid_after_3_3_tax, year=year, probation=probation,
                          contract_months=contract_months, employment_start=employment_start, simple_labor=simple_labor,
                          employment_ended_on=employment_ended_on, no_break_actually=no_break_actually,
                          payslip_given=payslip_given, contract_written=contract_written, mode=mode, workplace_name=workplace_name)


@mcp.tool()
def check_severance(start_date: str, end_date: str, weekly_hours: float, hourly_wage: Optional[int] = None,
                    last_3m_wages: Optional[int] = None) -> dict:
    """퇴직금 대상 여부와 금액 계산. 근무 시작일·마지막 근무일(YYYY-MM-DD), 주 평균 근로시간을 넣는다.
    퇴직 전 3개월 임금총액(last_3m_wages)을 알면 넣고, 모르면 시급(hourly_wage)으로 추정한다. 퇴직금 질문에만 쓴다."""
    return engine.severance(start_date, end_date, weekly_hours, hourly_wage, last_3m_wages)


@mcp.tool()
def labor_law_guide(topic: str = "") -> dict:
    """근거 조문 요지와 연도별 최저임금을 돌려준다. topic 예: '주휴', '휴게', '수습', '5인미만', '퇴직금', '체불처벌'.
    계산이 필요 없는 제도 설명 질문에 쓴다."""
    return engine.law_guide(topic)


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
