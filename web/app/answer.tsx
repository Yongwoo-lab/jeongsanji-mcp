"use client";
import { Children, isValidElement, useEffect, useRef, useState, type ReactNode } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

function textOf(node: ReactNode): string {
  if (node == null || typeof node === "boolean") return "";
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(textOf).join("");
  if (isValidElement(node)) return textOf((node.props as { children?: ReactNode }).children);
  return "";
}

/** 결론 문장: 금액만 굵게, 덜 받은 금액은 빨강 */
function Conclusion({ text }: { text: string }) {
  const short = /덜\s*받|차이가/.test(text);
  const parts = text.split(/([\d,]+원)/g);
  return (
    <p className="text-[18px] font-bold leading-[1.55] tracking-[-0.5px] lg:text-[19px]">
      {parts.map((p, i) =>
        /^[\d,]+원$/.test(p) ? <span key={i} className={`num ${short ? "text-short" : "text-primary-dark"}`}>{p}</span> : <span key={i}>{p}</span>,
      )}
    </p>
  );
}

const TAGS: Record<string, string> = {
  "위반": "bg-short-bg text-short",
  "미지급 의심": "bg-chk-bg text-chk",
  "5인 이상이면 청구": "bg-sp-bg text-sp",
  "확인 필요": "bg-chk-bg text-chk",
  "참고": "bg-line2 text-t2",
};

function Issue({ tag, body }: { tag: string; body: string }) {
  const m = body.match(/^(.*?)\s*(\((?:근로기준법|최저임금법|근로자퇴직급여|시행령)(?:[^()]|\([^()]*\))*\))\s*$/);
  const main = m ? m[1] : body;
  const law = m ? m[2].slice(1, -1) : "";
  const [title, ...rest] = main.split(/\s+—\s+/);
  return (
    <li className="!pl-0 !my-0 border-b border-line2 py-3 last:border-0 before:!hidden">
      <span className={`mr-2 inline-block rounded-[4px] px-1.5 py-[1px] align-[1px] text-[12px] font-bold ${TAGS[tag] || TAGS["참고"]}`}>{tag}</span>
      <b className="font-semibold">{title}</b>
      {rest.length > 0 && <span className="mt-1 block text-[14.5px] leading-[1.65] text-t2">{rest.join(" — ")}</span>}
      {law && <span className="mt-1 block text-[12.5px] text-t3">{law}</span>}
    </li>
  );
}

async function writeClip(text: string) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    // 카카오톡 등 앱 안 브라우저처럼 clipboard API가 막힌 경우
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.cssText = "position:fixed;top:0;left:0;opacity:0;";
    document.body.appendChild(ta);
    ta.select();
    ta.setSelectionRange(0, text.length);
    let ok = false;
    try { ok = document.execCommand("copy"); } catch { ok = false; }
    ta.remove();
    return ok;
  }
}

function CopyCard({ children }: { children: ReactNode }) {
  const [state, setState] = useState<"" | "done" | "fail">("");
  const body = useRef<HTMLDivElement>(null);
  const copy = async () => {
    const raw = (body.current?.innerText || "").replace(/\n{3,}/g, "\n\n").trim();
    setState((await writeClip(raw)) ? "done" : "fail");
    setTimeout(() => setState(""), 2400);
  };
  return (
    <div className="my-2.5 overflow-hidden rounded-xl border border-line bg-[#fafbfc]">
      <div className="flex items-center justify-between gap-2 border-b border-line2 bg-white px-3.5 py-2">
        <span className="text-[13px] font-semibold text-t2">{state === "fail" ? "글을 길게 눌러 복사해 주세요" : "메시지 문안"}</span>
        <button type="button" onClick={copy} className={`h-8 flex-none rounded-lg px-3 text-[13px] font-bold ${state === "done" ? "bg-ok-bg text-ok" : "border border-primary-20 bg-white text-primary-dark"}`} aria-live="polite">
          {state === "done" ? "복사했어요" : "복사"}
        </button>
      </div>
      <div ref={body} className="select-text px-3.5 py-3 text-[15px] leading-[1.75] [&_p]:my-1.5">{children}</div>
    </div>
  );
}

/** 표가 화면보다 넓으면 아래에 안내를 붙인다 */
function Table({ wide, children }: { wide: boolean; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  const [over, setOver] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const check = () => setOver(el.scrollWidth > el.clientWidth + 1);
    check();
    const ro = new ResizeObserver(check);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return (
    <>
      <div ref={ref} className={`tablewrap${wide ? " wide" : ""}`}><table>{children}</table></div>
      {over && <p className="!-mt-2 !mb-3 text-right text-[12.5px] text-t3">표를 옆으로 밀면 나머지 칸이 보여요</p>}
    </>
  );
}

const components: Components = {
  p({ children }) {
    const kids = Children.toArray(children);
    const only = kids.length === 1 && isValidElement(kids[0]) && kids[0].type === "strong";
    const t = textOf(children);
    if (only || /^\*\*/.test(t)) return <h3 className="!mt-6 !mb-1.5 text-[15.5px] font-bold">{children}</h3>;
    if (/^정확한 판단은/.test(t)) return <p className="!mt-5 border-t border-line pt-3 text-[13.5px] text-t3">{children}</p>;
    return <p>{children}</p>;
  },
  h2({ children }) {
    return <h2 className="!mt-6 border-t border-line pt-5">{children}</h2>;
  },
  table({ node, children }) {
    // 열이 6개 이상인 표(주별 계산)는 칸 안에서 줄을 바꾸지 않고 옆으로 밀어 보게 한다
    const cols = (() => {
      const head = node?.children.find((c) => c.type === "element" && c.tagName === "thead");
      const tr = head && head.type === "element" ? head.children.find((c) => c.type === "element" && c.tagName === "tr") : undefined;
      return tr && tr.type === "element" ? tr.children.filter((c) => c.type === "element").length : 0;
    })();
    return <Table wide={cols >= 6}>{children}</Table>;
  },
  td({ children, style }) {
    const t = textOf(children);
    const cls = /덜\s*받음/.test(t) ? "font-bold text-short" : /^정상$|제대로/.test(t) ? "font-bold text-ok" : "";
    return <td style={style} className={cls}>{children}</td>;
  },
  ul({ children }) {
    const kids = Children.toArray(children).filter(isValidElement);
    const tagged = kids.length > 0 && kids.every((k) => /^\[[^\]]+\]/.test(textOf(k).trim()));
    if (tagged) {
      return (
        <ul className="issues !my-1 rounded-xl border border-line bg-white">
          {kids.map((k, i) => {
            const s = textOf(k).trim();
            const m = s.match(/^\[([^\]]+)\]\s*(.*)$/s);
            return <Issue key={i} tag={m ? m[1] : "참고"} body={m ? m[2] : s} />;
          })}
        </ul>
      );
    }
    return <ul>{children}</ul>;
  },
  blockquote({ children }) {
    return <CopyCard>{children}</CopyCard>;
  },
  a({ href, children }) {
    const tel = href?.startsWith("tel:");
    return <a href={href} {...(tel ? {} : { target: "_blank", rel: "noreferrer" })} className="font-semibold text-primary-dark underline underline-offset-2">{children}</a>;
  },
};

export default function Answer({ text }: { text: string }) {
  const trimmed = text.trim();
  const nl = trimmed.indexOf("\n");
  const first = (nl < 0 ? trimmed : trimmed.slice(0, nl)).trim();
  const isConclusion = first.length > 0 && first.length < 140 && !/^[#|>*-]/.test(first);
  const rest = isConclusion ? trimmed.slice(first.length).trim() : trimmed;
  const withTel = rest
    .replace(/고객상담센터 1350/g, "고객상담센터 [1350](tel:1350)")
    .replace(/^(>[ \t]*\S[^\n]*?)[ \t]*$/gm, "$1  ");
  return (
    <div className="answer num">
      {isConclusion && (
        <div className="rounded-2xl border border-line bg-white px-4 py-4 lg:px-5">
          <p className="mb-1.5 text-[13px] font-semibold text-t3">점검 결과</p>
          <Conclusion text={first} />
        </div>
      )}
      {rest && (
        <div className="mt-2 px-0.5">
          <ReactMarkdown remarkPlugins={[[remarkGfm, { singleTilde: false }]]} components={components}>{withTel}</ReactMarkdown>
        </div>
      )}
    </div>
  );
}
