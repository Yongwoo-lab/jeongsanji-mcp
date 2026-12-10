"use client";
import { Children, isValidElement, useState, type ReactNode } from "react";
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
  const m = body.match(/^(.*?)\s*(\((?:근로기준법|최저임금법|근로자퇴직급여|시행령)[^)]*\))\s*$/);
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

function CopyCard({ children }: { children: ReactNode }) {
  const [done, setDone] = useState(false);
  const raw = textOf(children).replace(/\n{3,}/g, "\n\n").trim();
  const copy = async () => {
    try { await navigator.clipboard.writeText(raw); setDone(true); setTimeout(() => setDone(false), 1800); } catch { /* 권한 없음 */ }
  };
  return (
    <div className="my-2.5 overflow-hidden rounded-xl border border-line bg-[#fafbfc]">
      <div className="flex items-center justify-between border-b border-line2 bg-white px-3.5 py-2">
        <span className="text-[13px] font-semibold text-t2">메시지 문안</span>
        <button type="button" onClick={copy} className={`h-8 rounded-lg px-3 text-[13px] font-bold ${done ? "bg-ok-bg text-ok" : "border border-primary-20 bg-white text-primary-dark"}`} aria-live="polite">
          {done ? "복사했어요" : "복사"}
        </button>
      </div>
      <div className="px-3.5 py-3 text-[15px] leading-[1.75] [&_p]:my-1.5">{children}</div>
    </div>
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
  table({ children }) {
    return <div className="tablewrap"><table>{children}</table></div>;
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
        <ul className="!my-1 rounded-xl border border-line bg-white px-3.5">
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
          <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>{withTel}</ReactMarkdown>
        </div>
      )}
    </div>
  );
}
