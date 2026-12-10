// 브라우저 쪽 도우미: 개인정보 가리기, 사진 줄이기

export function mask(text: string): { text: string; masked: boolean } {
  let masked = false;
  const out = text
    .replace(/\b\d{6}[-\s]?[1-8]\d{6}\b/g, () => { masked = true; return "******-*******"; })
    .replace(/\b01[016789][-.\s]?\d{3,4}[-.\s]?\d{4}\b/g, () => { masked = true; return "010-****-****"; })
    .replace(/\b0\d{1,2}[-.\s]\d{3,4}[-.\s]\d{4}\b/g, () => { masked = true; return "0**-****-****"; });
  return { text: out, masked };
}

export type Photo = { name: string; mime_type: string; data_base64: string; preview: string };

const MAX_SIDE = 1600;
const MAX_BYTES = 4 * 1024 * 1024;

export async function shrink(file: Blob, name: string): Promise<Photo> {
  if (!/^image\//.test(file.type)) throw new Error("사진 파일만 올릴 수 있어요.");
  const bmp = await createImageBitmap(file);
  const scale = Math.min(1, MAX_SIDE / Math.max(bmp.width, bmp.height));
  const w = Math.round(bmp.width * scale);
  const h = Math.round(bmp.height * scale);
  const c = document.createElement("canvas");
  c.width = w; c.height = h;
  const g = c.getContext("2d");
  if (!g) throw new Error("사진을 읽지 못했어요.");
  g.fillStyle = "#fff"; g.fillRect(0, 0, w, h);
  g.drawImage(bmp, 0, 0, w, h);
  let q = 0.85;
  let url = c.toDataURL("image/jpeg", q);
  while (url.length * 0.75 > MAX_BYTES && q > 0.5) { q -= 0.1; url = c.toDataURL("image/jpeg", q); }
  if (url.length * 0.75 > MAX_BYTES) throw new Error("사진이 너무 커요. 4MB 이하로 올려 주세요.");
  return { name: name.replace(/\.[^.]+$/, "") + ".jpg", mime_type: "image/jpeg", data_base64: url.split(",")[1], preview: url };
}
