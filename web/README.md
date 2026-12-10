# 정산지기 웹 화면

정산지기 에이전트(Be My Agent 운영 엔드포인트)를 브라우저에서 바로 써 볼 수 있는 화면입니다.
근무 기록 글이나 근무표 사진을 보내면 받아야 할 돈, 덜 받은 돈, 근거 조문, 사장님께 보낼 메시지를 보여 줍니다.

- Next.js 15 · TypeScript · Tailwind CSS 4
- 디자인 기준: KRDS(디지털정부서비스 UI/UX 가이드라인) 토큰, Pretendard GOV
- `app/api/run/route.ts`가 서버에서 엔드포인트를 대신 부릅니다. API 키는 서버 환경변수에만 둡니다.
- 사진은 브라우저에서 1600px·JPEG로 줄인 뒤 보냅니다(4MB 이하). 전화번호·주민등록번호는 보내기 전에 가립니다.
- 같은 IP에서 1분에 6회까지 받습니다. 대화는 session_id로 이어집니다. 서버에 아무것도 저장하지 않습니다.

## 실행

```
cp .env.example .env.local   # AGENT_API_KEY 입력
npm install
npm run dev
```

`AGENT_MOCK=1`이면 실제 호출 없이 저장된 예시 응답으로 화면을 확인할 수 있습니다.

## Vercel 배포

새 프로젝트 → 저장소 연결 → Root Directory `web` → 환경변수 `AGENT_API_KEY`, `AGENT_ENDPOINT` → Deploy.
