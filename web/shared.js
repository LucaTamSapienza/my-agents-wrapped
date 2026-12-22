const L = D.lang, nf = new Intl.NumberFormat(L === "it" ? "it-IT" : "en-US", {useGrouping: "always"});
const n = x => nf.format(Math.round(x)), dec = x => new Intl.NumberFormat(L === "it" ? "it-IT" : "en-US", {maximumFractionDigits: 1}).format(x);
const t = (en, it) => L === "it" ? it : en;
const T = D.total, P = T.phrases;
const LABEL = {ok: "ok", why: t("why", "perché"), like: t("I like", "mi piace"), dislike: t("I don't like", "non mi piace"), no: "no",
  hmm: t("hmm", "mh"), thanks: t("thanks", "grazie"), please: t("please", "per favore"), sorry: t("sorry", "scusa")};
const day = (iso, o = {day: "numeric", month: "long"}) => new Date(iso + "T12:00").toLocaleDateString(L === "it" ? "it-IT" : "en-US", o);
const U = D.usage;
/* 28500000000 -> ["28.5", "billion"] */
const big = x => { const [v, u] = x >= 1e9 ? [x / 1e9, t("billion", "miliardi")] : x >= 1e6 ? [x / 1e6, t("million", "milioni")] : x >= 1e4 ? [x / 1e3, t("thousand", "mila")] : [x, ""]; return [v >= 100 || !u ? n(v) : dec(v), u]; };
const bigs = x => big(x).join(" ").trim();
// The poster number: tokens, or messages when an agent keeps no token log. Each dot is a round amount.
const PARTS = Object.entries(U ? U.agents : D.agents).map(([k, a]) => [k, U ? a.total : a.messages]);
const HERO = PARTS.reduce((a, p) => a + p[1], 0), POSTER = ["#fff", "#FF7A4D", "#8FF0D6"];
const DOT = (() => { for (let e = 0; e < 13; e++) for (const m of [1, 2, 5]) if (HERO / (m * 10 ** e) <= 4200) return m * 10 ** e; })();
const DOTS = PARTS.map(p => Math.max(1, Math.round(p[1] / DOT)));
const UNIT = [big(HERO)[1], U ? t("tokens", "token") : t("messages", "messaggi")].filter(Boolean).join(L === "it" && U && HERO >= 1e6 ? " di " : " ");
const hour = h => L === "it" ? `${h}:00` : `${h % 12 || 12} ${h < 12 ? "am" : "pm"}`;
const rand = s => () => (s = Math.imul(s ^ s >>> 15, s | 1), s ^= s + Math.imul(s ^ s >>> 7, s | 61), ((s ^ s >>> 14) >>> 0) / 4294967296);

/* Write a word with exactly sum(counts) dots. Colours fill it from left to right, in proportion. */
function dotWord(canvas, word, counts, colors) {
  const box = canvas.getBoundingClientRect(), W = box.width, H = box.height, k = Math.max(2, devicePixelRatio || 1);
  canvas.width = W * k; canvas.height = H * k;
  const total = counts.reduce((a, b) => a + b, 0), m = document.createElement("canvas"); m.width = W; m.height = H;
  const g = m.getContext("2d", {willReadFrequently: true});
  g.font = `800 100px Bricolage`; let b = g.measureText(word);
  const w0 = b.actualBoundingBoxLeft + b.actualBoundingBoxRight, h0 = b.actualBoundingBoxAscent + b.actualBoundingBoxDescent;
  const size = 100 * Math.min(W * .985 / w0, H * .985 / h0);
  g.font = `800 ${size}px Bricolage`; b = g.measureText(word);
  g.fillText(word, (W - b.actualBoundingBoxRight + b.actualBoundingBoxLeft) / 2, (H + b.actualBoundingBoxAscent - b.actualBoundingBoxDescent) / 2);
  const px = g.getImageData(0, 0, m.width, m.height).data, mw = m.width;
  const ink = (x, y) => x >= 0 && y >= 0 && x < W && y < H && px[((y | 0) * mw + (x | 0)) * 4 + 3] > 127;
  const grid = (s, ox = 0, oy = 0) => { const out = [], rh = s * .866; for (let r = 0, y = s * oy; y < H; r++, y += rh) for (let x = s * (ox + (r % 2) / 2); x < W; x += s) if (ink(x, y)) out.push([x, y]); return out; };
  let lo = 1.5, hi = Math.max(W, H) / 3; for (let i = 0; i < 26; i++) { const mid = (lo + hi) / 2; grid(mid).length >= total ? lo = mid : hi = mid; }
  // Nudge spacing and phase until the grid holds the exact count, or as few extra points as possible.
  const R = rand(D.year * 7 + total); let s = lo, pts = grid(lo);
  for (let i = 0; i < 160 && pts.length !== total; i++) { const q = lo * (1 + (R() - .5) * .02), g2 = grid(q, R(), R()); if (g2.length >= total && g2.length < pts.length || pts.length < total) { pts = g2; s = q; } }
  // Any extra comes off the outline, never from inside the letters.
  const edge = ([x, y]) => { let c = 0; for (let a = 0; a < 12; a++) c += ink(x + Math.cos(a * .5236) * s, y + Math.sin(a * .5236) * s); return c; };
  if (pts.length > total) pts = pts.map(p => [p, edge(p) + R()]).sort((a, b) => b[1] - a[1]).slice(0, total).map(p => p[0]);
  pts.sort((a, b) => a[0] - b[0]); // then loosen the border between colours so it reads as dots, not as a cut
  const key = pts.map((p, i) => [p, p[0] + (R() + R() - 1) * W * .045]).sort((a, b) => a[1] - b[1]).map(p => p[0]), tone = []; counts.forEach((q, i) => { for (let j = 0; j < q; j++) tone.push(colors[i]); });
  const c = canvas.getContext("2d");
  return p => {
    c.setTransform(k, 0, 0, k, 0, 0); c.clearRect(0, 0, W, H);
    const dot = (x, y, r, f) => { c.fillStyle = f; c.beginPath(); c.arc(x, y, r, 0, 7); c.fill(); };
    key.forEach(([x, y], i) => { const q = Math.min(1, Math.max(0, p * 1.7 - .7 * x / W)), e = 1 - (1 - q) ** 3; dot(x, y, s * .41 * e, tone[i]); });
  };
}
