import { NextRequest, NextResponse } from "next/server";
import { MOCK_ANSWER, MOCK_FOLLOWUP } from "@/lib/mock";

export const runtime = "nodejs";
export const maxDuration = 60;

const ENDPOINT = process.env.AGENT_ENDPOINT || "https://jeongsanji-1ea49b.agent.be-myagent.ai/agent/v1/run";
const MAX_TEXT = 2000;
const MAX_IMAGE_BYTES = 4 * 1024 * 1024;
const LIMIT = 6; // 1분에 6회
const hits = new Map<string, number[]>();

type FileIn = { name: string; mime_type: string; data_base64: string };

function limited(ip: string) {
  const now = Date.now();
  const list = (hits.get(ip) || []).filter((t) => now - t < 60_000);
  if (list.length >= LIMIT) { hits.set(ip, list); return true; }
  list.push(now); hits.set(ip, list);
  if (hits.size > 5000) hits.clear();
  return false;
}

const fail = (status: number, error: string) => NextResponse.json({ error }, { status });

export async function POST(req: NextRequest) {
  const ip = (req.headers.get("x-forwarded-for") || "").split(",")[0].trim() || "local";
  if (limited(ip)) return fail(429, "요청이 많아 잠시 쉬고 있어요. 1분 뒤에 다시 보내 주세요.");

  let body: { text?: string; session_id?: string; files?: FileIn[] };
  try { body = await req.json(); } catch { return fail(400, "보낸 내용을 읽지 못했어요. 다시 보내 주세요."); }

  const text = String(body.text || "").trim();
  const files = Array.isArray(body.files) ? body.files.slice(0, 1) : [];
  if (!text && !files.length) return fail(400, "근무 기록을 적거나 사진을 올려 주세요.");
  if (text.length > MAX_TEXT) return fail(400, `글은 ${MAX_TEXT.toLocaleString()}자까지 보낼 수 있어요.`);
  for (const f of files) {
    if (!/^image\/(jpeg|png|webp)$/.test(f.mime_type || "")) return fail(400, "사진은 JPG·PNG 파일만 보낼 수 있어요.");
    if (Math.floor(((f.data_base64 || "").length * 3) / 4) > MAX_IMAGE_BYTES) return fail(400, "사진이 너무 커요. 4MB 이하로 올려 주세요.");
  }

  if (process.env.AGENT_MOCK === "1") {
    await new Promise((r) => setTimeout(r, 1200));
    return NextResponse.json({ text: body.session_id ? MOCK_FOLLOWUP : MOCK_ANSWER, session_id: body.session_id || "mock-session" });
  }

  const key = process.env.AGENT_API_KEY;
  if (!key) return fail(503, "지금은 점검을 할 수 없어요. 잠시 뒤에 다시 시도해 주세요.");

  const payload: Record<string, unknown> = {
    input_value: text || "이 사진의 근무 기록으로 급여를 점검해 주세요.",
    input_type: "chat",
    output_type: "chat",
  };
  if (body.session_id && /^[\w-]{1,128}$/.test(body.session_id)) payload.session_id = body.session_id;
  if (files.length) payload.files = files.map((f) => ({ name: String(f.name || "사진.jpg").slice(0, 80), mime_type: f.mime_type, data_base64: f.data_base64 }));

  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 58_000);
  try {
    const r = await fetch(ENDPOINT, {
      method: "POST",
      headers: { "Content-Type": "application/json", "x-api-key": key },
      body: JSON.stringify(payload),
      signal: ctrl.signal,
      cache: "no-store",
    });
    if (r.status === 429) return fail(429, "요청이 많아 잠시 쉬고 있어요. 1분 뒤에 다시 보내 주세요.");
    if (!r.ok) return fail(502, "점검 서버가 응답하지 않았어요. 잠시 뒤에 다시 보내 주세요.");
    const j = await r.json();
    const out = j?.outputs?.[0]?.outputs?.[0]?.results?.message?.text;
    if (typeof out !== "string" || !out.trim()) return fail(502, "답변을 받지 못했어요. 다시 보내 주세요.");
    return NextResponse.json({ text: out, session_id: typeof j?.session_id === "string" ? j.session_id : undefined });
  } catch (e) {
    const aborted = (e as Error)?.name === "AbortError";
    return fail(504, aborted ? "답변이 늦어지고 있어요. 근무 기록을 조금 줄여 다시 보내 주세요." : "점검 서버에 연결하지 못했어요. 잠시 뒤에 다시 보내 주세요.");
  } finally {
    clearTimeout(timer);
  }
}
