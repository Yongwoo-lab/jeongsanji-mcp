import type { Metadata, Viewport } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "정산지기 — 알바 급여 점검",
  description: "근무 기록이나 근무표 사진으로 받아야 할 돈과 덜 받은 돈을 계산하고, 정산 요청 문안까지 만들어 드려요.",
};

export const viewport: Viewport = { themeColor: "#ffffff", width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ko">
      <head>
        <link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-gov-dynamic-subset.min.css" />
      </head>
      <body>{children}</body>
    </html>
  );
}
