// Indicator maths. Every function takes the candles we already received (past + forming candle only),
// so indicators can never contain future data. Each returns an array aligned with `c`, null during warm-up.
const IND = {
  sma(v, p) { const o = Array(v.length).fill(null); let s = 0;
    for (let i = 0; i < v.length; i++) { s += v[i]; if (i >= p) s -= v[i - p]; if (i >= p - 1) o[i] = s / p } return o },
  ema(v, p) { const o = Array(v.length).fill(null), k = 2 / (p + 1); let e = null;
    for (let i = 0; i < v.length; i++) { if (i === p - 1) { e = v.slice(0, p).reduce((a, b) => a + b, 0) / p; o[i] = e }
      else if (i >= p) { e = v[i] * k + e * (1 - k); o[i] = e } } return o },
  bb(v, p, mult) { const m = IND.sma(v, p); const up = [], lo = [];
    for (let i = 0; i < v.length; i++) { if (m[i] === null) { up.push(null); lo.push(null); continue }
      let s = 0; for (let j = i - p + 1; j <= i; j++) s += (v[j] - m[i]) ** 2; const sd = Math.sqrt(s / p);
      up.push(m[i] + mult * sd); lo.push(m[i] - mult * sd) } return { mid: m, up, lo } },
  rsi(v, p) { const o = Array(v.length).fill(null); let g = 0, l = 0;       // Wilder smoothing
    for (let i = 1; i < v.length; i++) { const d = v[i] - v[i - 1], up = Math.max(d, 0), dn = Math.max(-d, 0);
      if (i <= p) { g += up; l += dn; if (i === p) { g /= p; l /= p; o[i] = l === 0 ? 100 : 100 - 100 / (1 + g / l) } }
      else { g = (g * (p - 1) + up) / p; l = (l * (p - 1) + dn) / p; o[i] = l === 0 ? 100 : 100 - 100 / (1 + g / l) } } return o },
  macd(v, f, s, sg) { const ef = IND.ema(v, f), es = IND.ema(v, s), m = v.map((_, i) => ef[i] !== null && es[i] !== null ? ef[i] - es[i] : null);
    const first = m.findIndex(x => x !== null), sig = Array(v.length).fill(null);
    if (first >= 0) { const e = IND.ema(m.slice(first), sg); e.forEach((x, i) => sig[first + i] = x) }
    return { macd: m, signal: sig, hist: m.map((x, i) => x !== null && sig[i] !== null ? x - sig[i] : null) } },
  atr(c, p) { const o = Array(c.length).fill(null); let a = 0;
    for (let i = 1; i < c.length; i++) { const tr = Math.max(c[i].high - c[i].low, Math.abs(c[i].high - c[i - 1].close), Math.abs(c[i].low - c[i - 1].close));
      if (i <= p) { a += tr; if (i === p) { a /= p; o[i] = a } } else { a = (a * (p - 1) + tr) / p; o[i] = a } } return o },
};
