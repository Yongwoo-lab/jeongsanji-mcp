"use client";
import { useEffect, useRef, useState } from "react";
import Answer from "./answer";
import { mask, shrink, type Photo } from "@/lib/client";

type Msg = { role: "me" | "bot"; text: string; photo?: string; error?: boolean };

const EXAMPLES = [
  { label: "야간 알바, 제대로 받았을까", text: "편의점 야간 알바예요. 시급 10,320원이고 11월에 이렇게 일했어요. 11/2 22:00~06:00, 11/4 22:00~06:00, 11/6 22:00~06:00, 11/9 22:00~06:00, 11/11 22:00~06:00, 11/13 22:00~06:00. 받은 돈은 433,440원이에요. 제대로 받은 건가요?" },
  { label: "수습이라며 덜 줬어요", text: "6개월 계약 사무보조 알바인데 수습이라고 시급 9,288원 받았어요. 직원 4명이고, 11/2~11/27 평일 09:00~13:30(휴게 30분) 일하고 743,040원 받았어요." },
  { label: "사장님, 이번 달 얼마 줘야 하나요", text: "분식집 사장이에요(직원 3명). 알바생이 11/2~11/27 평일 11:00~15:30(휴게 30분), 시급 10,320원으로 일했어요. 이번 달 얼마 줘야 하나요?" },
];

const CHECKS: [string, string][] = [
  ["주휴수당", "근로기준법 제55조"],
  ["최저임금·수습 감액", "최저임금법 제5조·제6조"],
  ["야간·연장·휴일 가산", "근로기준법 제56조"],
  ["휴게시간", "근로기준법 제54조"],
  ["퇴직금", "근로자퇴직급여 보장법 제8조"],
];

const BASIS: [string, string, string][] = [
  ["2026년 최저임금", "10,320원", "시간당"],
  ["2027년 최저임금", "10,700원", "2027.1.1.부터"],
  ["임금체불 법정형", "5년 · 5천만 원", "2026.10.8.부터"],
];

function Logo() {
  return (
    <p className="flex flex-col leading-none">
      <span className="mb-[3px] whitespace-nowrap text-[11px] font-bold tracking-[-0.3px] text-t2 lg:text-[12px]">알바·단시간 근로자 급여 점검</span>
      <b className="whitespace-nowrap text-[19px] font-black tracking-[-1px] lg:text-[21px]">정산<span className="text-primary">지기</span></b>
    </p>
  );
}

const Svg = ({ children, w = 20 }: { children: React.ReactNode; w?: number }) => (
  <svg width={w} height={w} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden>{children}</svg>
);
const PhotoIcon = ({ w = 20 }: { w?: number }) => <Svg w={w}><rect x="3" y="5" width="18" height="14" rx="2.5" /><circle cx="9" cy="10.5" r="1.8" /><path d="m21 16-5.2-5.2a1.2 1.2 0 0 0-1.7 0L6 19" /></Svg>;
const SendIcon = () => <Svg><path d="M12 19V5" /><path d="m6 11 6-6 6 6" /></Svg>;
const XIcon = () => <Svg w={14}><path d="M18 6 6 18M6 6l12 12" /></Svg>;
const PlusIcon = () => <Svg w={16}><path d="M12 5v14M5 12h14" /></Svg>;

function Footer({ compact }: { compact?: boolean }) {
  return (
    <p className={`text-[12.5px] leading-[1.7] text-t3 ${compact ? "text-center" : ""}`}>
      기준일 2026.12.10. · 최종 판단은 고용노동부가 합니다 · <a href="tel:1350" className="font-semibold text-t2 underline underline-offset-2">고용노동부 1350</a>
      <br className={compact ? "hidden" : ""} />{compact ? " · " : ""}개인정보를 저장하지 않습니다 · 화면 예시는 시연용입니다
    </p>
  );
}

export default function Home() {
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [photo, setPhoto] = useState<Photo | null>(null);
  const [busy, setBusy] = useState(false);
  const [sec, setSec] = useState(0);
  const [notice, setNotice] = useState("");
  const [session, setSession] = useState<string | undefined>();
  const fileRef = useRef<HTMLInputElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const started = msgs.length > 0;

  useEffect(() => {
    if (!busy) return;
    setSec(0);
    const t = setInterval(() => setSec((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, [busy]);

  useEffect(() => {
    // 새 답변이 오면 답변의 첫머리(점검 결과)로, 그 밖에는 맨 아래로 내린다
    const last = msgs[msgs.length - 1];
    if (!busy && last?.role === "bot" && !last.error) {
      document.getElementById(`msg-${msgs.length - 1}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
      return;
    }
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [msgs, busy]);

  useEffect(() => {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = Math.min(el.scrollHeight, started ? 140 : 220) + "px";
  }, [input, started]);

  async function pick(file: File | Blob, name = "사진.jpg") {
    setNotice("");
    try { setPhoto(await shrink(file, name)); }
    catch (e) { setNotice((e as Error).message); }
  }

  async function loadSample() {
    const r = await fetch("/samples/" + encodeURIComponent("근무표_예시.jpg"));
    await pick(await r.blob(), "근무표_예시.jpg");
    if (!input.trim() || EXAMPLES.some((e) => e.text === input)) setInput("이 근무표대로 일했는데 제대로 받은 건가요?");
    setTimeout(() => inputRef.current?.focus(), 0);
  }

  async function send(raw: string) {
    if (busy) return;
    const { text, masked } = mask(raw.trim());
    if (!text && !photo) return;
    setNotice(masked ? "전화번호·주민등록번호는 가린 뒤 보냈어요." : "");
    const sent = photo;
    setMsgs((m) => [...m, { role: "me", text: text || "사진으로 점검해 주세요.", photo: sent?.preview }]);
    setInput(""); setPhoto(null); setBusy(true);
    try {
      const r = await fetch("/api/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, session_id: session, files: sent ? [{ name: sent.name, mime_type: sent.mime_type, data_base64: sent.data_base64 }] : undefined }),
      }).catch(() => { throw new Error("인터넷 연결을 확인한 뒤 다시 보내 주세요."); });
      const j = await r.json().catch(() => ({}));
      if (!r.ok || !j.text) throw new Error(j.error || "답변을 받지 못했어요. 다시 보내 주세요.");
      if (j.session_id) setSession(j.session_id);
      setMsgs((m) => [...m, { role: "bot", text: j.text }]);
    } catch (e) {
      setMsgs((m) => [...m, { role: "bot", text: (e as Error).message, error: true }]);
      // 다시 보내기 쉽게 보낸 글과 사진을 입력칸에 되돌려 둔다
      setInput((cur) => cur || raw.trim());
      setPhoto((cur) => cur || sent);
    } finally {
      setBusy(false);
    }
  }

  function reset() {
    setMsgs([]); setSession(undefined); setInput(""); setPhoto(null); setNotice("");
  }

  const fileInput = (
    <input ref={fileRef} type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" tabIndex={-1}
      onChange={(e) => { const f = e.target.files?.[0]; if (f) pick(f, f.name); e.target.value = ""; }} />
  );

  const chip = photo && (
    <div className="mb-2 flex items-center gap-2.5 rounded-xl border border-line bg-white p-1.5 pr-2">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={photo.preview} alt="첨부한 사진" className="size-11 flex-none rounded-lg object-cover" />
      <span className="min-w-0 flex-1 truncate text-[14px] font-semibold">{photo.name}</span>
      <button type="button" onClick={() => setPhoto(null)} aria-label="사진 빼기" className="grid size-8 place-items-center rounded-lg text-t3 hover:bg-line2"><XIcon /></button>
    </div>
  );

  const onKey = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(input); }
  };
  const canSend = !busy && (!!input.trim() || !!photo);

  return (
    <div className="flex min-h-dvh flex-col bg-white">
      <header className="sticky top-0 z-30 flex-none border-b border-line bg-white/95 backdrop-blur-[2px]">
        <div className="mx-auto flex h-[60px] max-w-[1200px] items-center justify-between px-4 lg:h-[68px] lg:px-10">
          <button onClick={reset} aria-label="처음 화면" className="text-left"><Logo /></button>
          <div className="flex items-center gap-2">
            <a href="tel:1350" className="hidden h-[40px] items-center whitespace-nowrap rounded-lg border border-[#cdd1d5] bg-white px-3 text-[14px] font-bold text-ink sm:flex">고용노동부 1350</a>
            {started && <button onClick={reset} className="flex h-[40px] items-center gap-1 whitespace-nowrap rounded-lg border border-[#cdd1d5] bg-white px-3 text-[14px] font-bold"><PlusIcon />새 점검</button>}
          </div>
        </div>
      </header>

      {fileInput}

      {!started ? (
        <main className="flex-1">
          <div className="mx-auto max-w-[1200px] px-5 pb-12 lg:grid lg:grid-cols-[minmax(0,1.08fr)_minmax(0,1fr)] lg:gap-16 lg:px-10">
            <div>
              <h1 className="mt-8 text-[28px] font-extrabold leading-[1.36] tracking-[-0.9px] lg:mt-[56px] lg:text-[42px]">
                알바비, 제대로 받았는지<br /><span className="text-primary">지금 확인해 보세요</span>
              </h1>
              <p className="mt-2 text-[16px] text-t2">근무 기록이나 근무표 사진만 있으면 돼요.</p>

              <form onSubmit={(e) => { e.preventDefault(); send(input); }} className="mt-6 rounded-[20px] border-[1.5px] border-primary-20 bg-white px-4 pb-3 pt-4 shadow-[0_4px_18px_rgba(37,110,244,0.10)]">
                {chip}
                <label htmlFor="say" className="sr-only">근무 기록</label>
                <textarea ref={inputRef} id="say" rows={3} value={input} onChange={(e) => setInput(e.target.value)} onKeyDown={onKey} maxLength={2000}
                  placeholder={"시급, 일한 날짜와 시간, 받은 돈을 적어 주세요\n예) 시급 10,320원, 12/1 18:00~23:00, 12/3 18:00~23:00, 받은 돈 10만 원"}
                  className="block min-h-[76px] w-full resize-none bg-transparent text-[16.5px] leading-[1.6] placeholder:text-t3 focus:outline-none" />
                <div className="mt-2 flex items-center justify-between gap-2">
                  <button type="button" onClick={() => fileRef.current?.click()} className="flex h-10 items-center gap-1.5 whitespace-nowrap rounded-xl border border-[#cdd1d5] bg-white px-3 text-[14.5px] font-semibold text-ink hover:border-primary"><PhotoIcon w={18} />사진 올리기</button>
                  <span className="min-w-0 flex-1 truncate text-right text-[13px] text-chk" role="status">{notice}</span>
                  <button disabled={!canSend} className="h-10 whitespace-nowrap rounded-xl bg-primary px-[18px] text-[15px] font-bold text-white disabled:opacity-40">점검하기</button>
                </div>
              </form>

              <div className="mt-4 flex flex-wrap gap-2">
                <button type="button" onClick={loadSample} className="rounded-full border border-primary-10 bg-sp-bg px-3.5 py-2 text-[15px] font-semibold text-primary-dark">예시 근무표 사진으로 해 보기</button>
                {EXAMPLES.map((e) => (
                  <button key={e.label} type="button" onClick={() => { setInput(e.text); setPhoto(null); setTimeout(() => inputRef.current?.focus(), 0); }} className="rounded-full border border-primary-10 bg-white px-3.5 py-2 text-[15px] font-semibold text-primary-dark">{e.label}</button>
                ))}
              </div>

              <div className="mt-10 hidden lg:block"><Footer /></div>
            </div>

            <div className="mt-10 space-y-3 lg:mt-0 lg:pt-[56px]">
              <section className="rounded-2xl border border-line bg-white px-4 pb-2 pt-4" aria-labelledby="chk-h">
                <h2 id="chk-h" className="text-[15px] font-bold text-primary-dark">이런 걸 확인해요</h2>
                <ul className="mt-1.5 divide-y divide-line2">
                  {CHECKS.map(([k, law]) => (
                    <li key={k} className="flex items-center justify-between gap-3 py-3">
                      <span className="text-[15.5px] font-semibold">{k}</span>
                      <span className="whitespace-nowrap text-[13px] text-t3">{law}</span>
                    </li>
                  ))}
                </ul>
              </section>
              <section className="rounded-2xl border border-line bg-white px-4 pb-2 pt-4" aria-labelledby="basis-h">
                <p className="flex items-baseline justify-between"><b id="basis-h" className="text-[15px] font-bold text-primary-dark">적용 기준</b><span className="text-[13px] text-t3">2026.12.10. 기준</span></p>
                <div className="mt-1.5 divide-y divide-line2">
                  {BASIS.map(([k, v, sub]) => (
                    <p key={k} className="flex items-center justify-between gap-3 py-3">
                      <span className="text-[15px] font-semibold">{k}</span>
                      <span className="text-right"><b className="num block text-[17px] font-bold">{v}</b><small className="block text-[12.5px] text-t3">{sub}</small></span>
                    </p>
                  ))}
                </div>
              </section>
              <p className="rounded-2xl border border-line bg-[#f7f8fa] px-4 py-3 text-[14px] text-t2">
                <b className="text-ink">사장님도</b> 주기 전에 미리 점검하고 임금명세서 초안을 받을 수 있어요
              </p>
              <div className="pt-4 lg:hidden"><Footer /></div>
            </div>
          </div>
        </main>
      ) : (
        <main className="flex min-h-0 flex-1 justify-center bg-bg">
          <section className="flex w-full max-w-[760px] flex-col bg-white lg:border-x lg:border-line" aria-label="점검 대화">
            <div className="flex-1 space-y-6 px-4 py-6 lg:px-8" aria-live="polite">
              {msgs.map((m, i) =>
                m.role === "me" ? (
                  <div key={i} className="flex flex-col items-end gap-2">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    {m.photo && <img src={m.photo} alt="보낸 사진" className="max-h-[220px] w-auto max-w-[62%] rounded-[14px] border border-line object-cover" />}
                    <p className="max-w-[84%] whitespace-pre-wrap rounded-[18px_18px_4px_18px] bg-me px-3.5 py-2.5 text-[15.5px] leading-[1.6]">{m.text}</p>
                  </div>
                ) : m.error ? (
                  <div key={i} className="rounded-2xl border border-chk/30 bg-chk-bg px-4 py-3 text-[15px] text-chk" role="alert">{m.text}</div>
                ) : (
                  <div key={i} id={`msg-${i}`} className="scroll-mt-[76px]"><Answer text={m.text} /></div>
                ),
              )}
              {busy && (
                <div className="rounded-2xl border border-line bg-white px-4 py-4" role="status">
                  <p className="flex items-baseline justify-between text-[15px] font-semibold">계산하고 있어요<span className="num text-[13px] font-medium text-t3">{sec}초</span></p>
                  <div className="mt-3 h-[3px] overflow-hidden rounded-full bg-line2"><div className="loadbar h-full w-2/5 rounded-full bg-primary" /></div>
                  <div className="mt-4 space-y-2" aria-hidden>
                    <div className="h-3 w-4/5 rounded bg-line2" /><div className="h-3 w-3/5 rounded bg-line2" /><div className="h-3 w-2/3 rounded bg-line2" />
                  </div>
                </div>
              )}
              {!busy && <div className="border-t border-line2 pt-3"><Footer compact /></div>}
              <div ref={endRef} />
            </div>

            <div className="sticky bottom-0 flex-none border-t border-line bg-white px-3 pb-[max(12px,env(safe-area-inset-bottom))] pt-2.5 lg:px-6">
              {chip}
              <form onSubmit={(e) => { e.preventDefault(); send(input); }} className="flex items-end gap-1.5 rounded-[14px] bg-bg py-1.5 pl-3.5 pr-1.5">
                <label htmlFor="say2" className="sr-only">이어서 묻기</label>
                <textarea ref={inputRef} id="say2" rows={1} value={input} onChange={(e) => setInput(e.target.value)} onKeyDown={onKey} maxLength={2000}
                  placeholder="이어서 물어보세요"
                  className="block max-h-[140px] min-h-[42px] flex-1 resize-none bg-transparent py-2.5 text-[16px] leading-[1.45] placeholder:text-t3 focus:outline-none" />
                <button type="button" onClick={() => fileRef.current?.click()} aria-label="사진 올리기" className="grid size-[42px] flex-none place-items-center rounded-[10px] text-t2 hover:bg-white"><PhotoIcon /></button>
                <button disabled={!canSend} aria-label="보내기" className="grid size-[42px] flex-none place-items-center rounded-[10px] bg-primary text-white disabled:opacity-40"><SendIcon /></button>
              </form>
              {notice && <p className="mt-1.5 px-1 text-[12.5px] text-chk" role="status">{notice}</p>}
            </div>
          </section>
        </main>
      )}
    </div>
  );
}
