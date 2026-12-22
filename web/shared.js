const L = D.lang, nf = new Intl.NumberFormat(L === "it" ? "it-IT" : "en-US", {useGrouping: "always"});
const n = x => nf.format(Math.round(x)), dec = x => new Intl.NumberFormat(L === "it" ? "it-IT" : "en-US", {maximumFractionDigits: 1}).format(x);
const t = (en, it) => L === "it" ? it : en;
const T = D.total, P = T.phrases;
const LABEL = {ok: "ok", why: t("why", "perché"), like: t("I like", "mi piace"), dislike: t("I don't like", "non mi piace"), no: "no",
  hmm: t("hmm", "mh"), thanks: t("thanks", "grazie"), please: t("please", "per favore"), sorry: t("sorry", "scusa")};
const day = (iso, o = {day: "numeric", month: "long"}) => new Date(iso + "T12:00").toLocaleDateString(L === "it" ? "it-IT" : "en-US", o);
const one = (x, a, b) => `${n(x)} ${Math.round(x) === 1 ? a : b}`;
/* Italian articles: il 25 novembre, l’8 dicembre; dal 25, dall’8. */
const elide = iso => [1, 8, 11].includes(+iso.slice(8)), il = iso => (elide(iso) ? "l’" : "il ") + day(iso), dal = iso => (elide(iso) ? "dall’" : "dal ") + day(iso);
const U = D.usage;
const WHO = D.name ? t(`${D.name} and the agents, ${D.year}`, `${D.name} e gli agenti, ${D.year}`) : t(`Me and my agents, ${D.year}`, `Io e i miei agenti, ${D.year}`);
/* 28500000000 -> ["28.5", "billion"] */
const big = x => {
  const [v, u, u1] = x >= 9.995e8 ? [x / 1e9, t("billion", "miliardi"), t("billion", "miliardo")] : x >= 999500 ? [x / 1e6, t("million", "milioni"), t("million", "milione")] : x >= 1e4 ? [x / 1e3, t("thousand", "mila"), ""] : [x, "", ""];
  const f = v >= 100 || !u ? n(v) : dec(v); return [f, f === "1" ? u1 : u];
};
const bigs = x => big(x).join(" ").trim();
/* "9,7 miliardi di token", but "500 token" and "31,3 mila token" */
const unit = x => [big(x)[1], L === "it" && x >= 999500 ? "di" : "", t(x === 1 ? "token" : "tokens", "token")].filter(Boolean).join(" "), tok = x => `${big(x)[0]} ${unit(x)}`;
const usd = x => L === "it" ? `${x < 10 ? x.toLocaleString("it-IT", {minimumFractionDigits: 2, maximumFractionDigits: 2}) : n(x)} $` : `$${x < 10 ? x.toFixed(2) : n(x)}`;
const work = m => m < 60 ? [n(m), t("minutes", "minuti")] : [n(m / 60), Math.round(m / 60) === 1 ? t("hour", "ora") : t("hours", "ore")];
// The poster number: tokens, or messages when an agent keeps no token log. Each dot is a round amount.
const PARTS = Object.entries(U ? U.agents : D.agents).map(([k, a]) => [k, U ? a.total : a.messages]);
const HERO = PARTS.reduce((a, p) => a + p[1], 0), POSTER = ["#fff", "#FF7A4D", "#8FF0D6"];
// Under 300 of something, each one takes several dots: otherwise the digits would be a few blobs.
const DOT = HERO < 300 ? 1 / Math.ceil(600 / Math.max(1, HERO)) : (() => { for (let e = 0; e < 13; e++) for (const m of [1, 2, 5]) if (HERO / (m * 10 ** e) <= 4200) return m * 10 ** e; })();
const DOTS = PARTS.map(p => Math.max(1, Math.round(p[1] / DOT)));
const UNIT = U ? unit(HERO) : [big(HERO)[1], HERO === 1 ? t("message", "messaggio") : t("messages", "messaggi")].filter(Boolean).join(" ");
/* Ten steps over the tokens of the year. The steps and names are ours; the average is from TokenMaxxer, "The State of AI Coding
   in 2026": 1.31 trillion tokens by 40 developers, 1 January to 13 December 2026, so about 33 billion each. */
const AVERAGE = 1313604995996 / 40;
const SOURCE = "https://tokenmaxxer.xyz/blog/state-of-ai-coding-2026";
const FROM = [0, 1e8, 5e8, 1e9, 5e9, 1e10, 2.5e10, 5e10, 1e11, 2.5e11];
/* An estimate says "about". Missing months say "at least", also when the estimate is too small to matter. */
const GAPS = U?.gaps || [], LOW = GAPS.length > 0 && (U.estimated || 0) < HERO * .01, EST = !!U?.estimated && !LOW;
const NOTE = U ? [LOW ? t("At least: some months are incomplete.", "Almeno: alcuni mesi sono incompleti.") : "", EST ? t(`${bigs(U.estimated)} of these are an estimate.`, `Di questi, ${bigs(U.estimated)} sono una stima.`) : "",
  EST && GAPS.length ? t("Some months are missing.", "Mancano i dati di alcuni mesi.") : ""].filter(Boolean).join(" ") : "";
const FROM_LOGS = EST || LOW ? t(", from the logs", ", dai log") : "";
const LEVELS = ["Solo", "Duo", "Trio", "Quartet", "Quintet", "Sextet", "Band", "Big band", "Orchestra", "Philharmonic"];
const longM = i => new Date(2024, i, 15).toLocaleDateString(L === "it" ? "it-IT" : "en-US", {month: "long"});
const levelOf = x => FROM.filter(y => x >= y).length, LV = levelOf(HERO); // 1 to 10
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
