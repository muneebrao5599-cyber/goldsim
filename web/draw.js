// GoldSim drawing tools, TradingView / Exness web-terminal style.
// Left toolbar with grouped tools, click-click or click-drag drawing, select / move / edit handles, floating style bar,
// magnet, stay-in-drawing-mode, lock, hide, delete, undo/redo (Ctrl+Z / Ctrl+Y). Drawings are stored as real time + price.
const PER = { M1: 60, M5: 300, M15: 900, M30: 1800, H1: 3600, H4: 14400, D1: 86400 }, per = () => PER[tf] || 60;
const ICO = {
  cursor: '<path d="M9 2v5M9 11v5M2 9h5M11 9h5"/>', trend: '<path d="M3 15L15 3"/><circle cx="3" cy="15" r="1.7"/><circle cx="15" cy="3" r="1.7"/>',
  ray: '<path d="M3 14L16 4"/><circle cx="3" cy="14" r="1.7"/>', ext: '<path d="M1 16L17 2"/><circle cx="6" cy="12" r="1.6"/><circle cx="12" cy="7" r="1.6"/>',
  hline: '<path d="M1 9h16"/><circle cx="9" cy="9" r="1.7"/>', hray: '<path d="M4 9h13"/><circle cx="4" cy="9" r="1.7"/>', vline: '<path d="M9 1v16"/><circle cx="9" cy="9" r="1.7"/>',
  channel: '<path d="M2 11L12 3M6 16L16 8"/>', fib: '<path d="M2 3h14M2 7h14M2 11h14M2 15h14"/><path d="M3 14L15 4" opacity=".5"/>',
  rect: '<rect x="3" y="4" width="12" height="10"/>', ellipse: '<ellipse cx="9" cy="9" rx="7" ry="5"/>', arrow: '<path d="M3 15L15 3M15 3h-5M15 3v5"/>',
  brush: '<path d="M3 15c3-1 3-4 5-6l6-6 2 2-6 6c-2 2-5 2-7 4z"/>', text: '<path d="M4 4h10M9 4v11M7 15h4"/>',
  measure: '<g transform="rotate(-35 9 9)"><rect x="1" y="6" width="16" height="6"/><path d="M4 6v3M7 6v2M10 6v3M13 6v2"/></g>',
  long: '<rect x="3" y="2" width="12" height="7" fill="currentColor" fill-opacity=".35"/><rect x="3" y="9" width="12" height="6"/>',
  short: '<rect x="3" y="3" width="12" height="6"/><rect x="3" y="9" width="12" height="7" fill="currentColor" fill-opacity=".35"/>',
  magnet: '<path d="M4 3v6a5 5 0 0010 0V3M4 6h3M11 6h3"/>', keep: '<path d="M3 15l1-4 8-8 3 3-8 8z"/><path d="M12 13h4M14 11v4"/>',
  lock: '<rect x="4" y="8" width="10" height="7" rx="1.5"/><path d="M6 8V6a3 3 0 016 0v2"/>', eye: '<path d="M1 9s3-5 8-5 8 5 8 5-3 5-8 5-8-5-8-5z"/><circle cx="9" cy="9" r="2"/>',
  trash: '<path d="M4 5h10M7 5V3h4v2M5 5l1 10h6l1-10"/>', undo: '<path d="M6 5L3 8l3 3M3 8h8a4 4 0 010 8H8"/>', redo: '<path d="M12 5l3 3-3 3M15 8H7a4 4 0 000 8h3"/>',
  clone: '<rect x="3" y="5" width="9" height="10"/><path d="M6 5V3h9v10h-3"/>',
};
const svg = (n, s = 18) => `<svg width="${s}" height="${s}" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round">${ICO[n]}</svg>`;
const NEED = { trend: 2, ray: 2, ext: 2, hline: 1, hray: 1, vline: 1, channel: 3, fib: 2, rect: 2, ellipse: 2, arrow: 2, brush: 0, text: 1, measure: 2, long: 2, short: 2 };
const NAMES = { cursor: "Cross cursor", trend: "Trend line", ray: "Ray", ext: "Extended line", hline: "Horizontal line", hray: "Horizontal ray", vline: "Vertical line", channel: "Parallel channel",
  fib: "Fib retracement", rect: "Rectangle", ellipse: "Ellipse", arrow: "Arrow", brush: "Brush", text: "Text", measure: "Measure", long: "Long position", short: "Short position" };
let GROUPS = [["cursor"], ["trend", "ray", "ext", "hline", "hray", "vline"], ["channel", "fib"], ["rect", "ellipse", "arrow", "brush"], ["text"], ["long", "short"], ["measure"]];
let SECT = {}, GSEP = [0, 3, 4];      // SECT[g] = [[title,[tools]]...] for sectioned flyouts; draw2.js fills these
const EXTRA = {}, HITX = {};         // extra tool renderers / hit testers (draw2.js)
const DEFC = { fib: "#f0b90b", long: "#2ebd85", short: "#f6465d", measure: "#2962ff" }, SWATCH = ["#2962ff", "#f6465d", "#2ebd85", "#f0b90b", "#e040fb", "#26c6da", "#ffffff", "#9aa0ad"];
const FIBL = [[0, "#9aa0ad"], [.236, "#f6465d"], [.382, "#f0b90b"], [.5, "#2ebd85"], [.618, "#26c6da"], [.786, "#4c8dff"], [1, "#9aa0ad"]];

// ---- time <-> x conversion that also works to the right of the last candle (uses chart logical index)
function tToL(t) {
  const n = data.length; if (!n) return 0; if (t >= data[n - 1].time) return n - 1 + (t - data[n - 1].time) / per(); if (t <= data[0].time) return (t - data[0].time) / per();
  let lo = 0, hi = n - 1; while (hi - lo > 1) { const m = (lo + hi) >> 1; if (data[m].time <= t) lo = m; else hi = m }
  return lo + (t - data[lo].time) / (data[hi].time - data[lo].time);
}
function lToT(l) {
  const n = data.length; if (!n) return 0; if (l >= n - 1) return data[n - 1].time + (l - (n - 1)) * per(); if (l <= 0) return data[0].time + l * per();
  const i = Math.floor(l); return data[i].time + (l - i) * (data[i + 1].time - data[i].time);
}
const tToX = t => { const x = chart.timeScale().logicalToCoordinate(tToL(t)); return x === null ? -1e4 : x };
const xToT = x => { const l = chart.timeScale().coordinateToLogical(x); return l === null ? (data.length ? data[data.length - 1].time : 0) : Math.round(lToT(l)) };

// ---- state
let act = null, dcur = null, sel = null, mv = null, mag = false, keep = false, hideAll = false, lockAll = false, dmouse = null;
let hist = [JSON.stringify(drawings)], hi = 0;
const commit = () => { hist.length = hi + 1; hist.push(JSON.stringify(drawings)); hi++; if (hist.length > 120) { hist.shift(); hi-- } save() };
function restoreHist() { drawings = JSON.parse(hist[hi]); sel = null; dcur = null; save(); showStyle() }
const undo = () => { if (hi > 0) { hi--; restoreHist() } }, redo = () => { if (hi < hist.length - 1) { hi++; restoreHist() } };
const al = (c, a) => { const n = parseInt(c.slice(1), 16); return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})` };

// ---- toolbar
const groupTool = GROUPS.map(g => g[0]); let curEmoji = "😀"; const KEYS = {}, EMOJI = [];
function buildBar() {
  const bar = $("drawBar"); bar.innerHTML = "";
  GROUPS.forEach((g, gi) => {
    const b = document.createElement("button"); b.dataset.g = gi; b.title = NAMES[groupTool[gi]]; b.innerHTML = svg(groupTool[gi]) + (g.length > 1 ? '<i class="ar"></i>' : "");
    b.onclick = e => { if (g[0] === "emoji") { openFly(gi, b); return } if (g.length > 1 && e.target.closest(".ar")) { const open = $("flyout").style.display === "block" && $("flyout").dataset.g == gi; if (open) { $("flyout").style.display = "none"; return } openFly(gi, b); $("flyout").dataset.g = gi; return } setTool(groupTool[gi]) }; bar.append(b);
    if (GSEP.includes(gi)) bar.append(document.createElement("hr"));
  });
  bar.append(document.createElement("hr"));
  const util = [["magnet", "Magnet (snap to candle highs/lows/open/close)", () => { mag = !mag; syncBar() }], ["keep", "Stay in drawing mode", () => { keep = !keep; syncBar() }],
    ["lock", "Lock all drawings", () => { lockAll = !lockAll; sel = null; showStyle(); syncBar() }], ["eye", "Hide all drawings", () => { hideAll = !hideAll; sel = null; showStyle(); syncBar() }],
    ["trash", "Remove all drawings", () => { if (drawings.length && confirm("Remove all drawings?")) { drawings = []; sel = null; commit(); showStyle() } }]];
  for (const [n, t, f] of util) { const b = document.createElement("button"); b.dataset.u = n; b.title = t; b.innerHTML = svg(n); b.onclick = f; bar.append(b) }
  syncBar();
}
function syncBar() {
  document.querySelectorAll("#drawBar [data-g]").forEach(b => { const g = GROUPS[+b.dataset.g]; b.classList.toggle("on", g.includes(act || "cursor") && (act || "cursor") !== "cursor" || (!act && +b.dataset.g === 0)); });
  const set = (n, v) => { const b = document.querySelector(`#drawBar [data-u="${n}"]`); if (b) b.classList.toggle("on", v) };
  set("magnet", mag); set("keep", keep); set("lock", lockAll); set("eye", hideAll);
}
function openFly(gi, btn) {
  const f = $("flyout"), item = t => `<div data-t="${t}">${svg(t)}<span>${NAMES[t]}</span>${KEYS[t] ? `<kbd>${KEYS[t]}</kbd>` : ""}</div>`;
  f.innerHTML = SECT[gi] ? SECT[gi].map(([h, ts]) => `<h6>${h}</h6>` + ts.map(item).join("")).join("") : GROUPS[gi].map(item).join("");
  if (GROUPS[gi][0] === "emoji") f.innerHTML = '<div class="emo">' + EMOJI.map(m => `<span data-e="${m}">${m}</span>`).join("") + "</div>";
  f.style.display = "block"; f.style.top = Math.min(btn.offsetTop, 0) + "px"; f.scrollTop = 0;
  f.onclick = e => { const em = e.target.closest("[data-e]"); if (em) { curEmoji = em.dataset.e; f.style.display = "none"; return setTool("emoji") } const t = e.target.closest("[data-t]"); if (!t) return; groupTool[gi] = t.dataset.t; btn.innerHTML = svg(t.dataset.t) + '<i class="ar"></i>'; btn.title = NAMES[t.dataset.t]; f.style.display = "none"; setTool(t.dataset.t) };
}
document.addEventListener("click", e => { if (!e.target.closest("#flyout") && !e.target.closest("#drawBar")) $("flyout").style.display = "none" });
function setTool(t) {
  act = t === "cursor" ? null : t; tool = act; dcur = null; $("flyout").style.display = "none";
  $("overlay").style.pointerEvents = act ? "auto" : "none"; $("overlay").style.cursor = act ? "crosshair" : ""; if (act) { sel = null; showStyle() } syncBar();
}

// ---- helpers
function evPt(e) { const r = $("overlay").getBoundingClientRect(); return ptXY(e.clientX - r.left, e.clientY - r.top) }
function ptXY(x, y) {
  let t = xToT(x), p = series.coordinateToPrice(y);
  if (mag && data.length) { const l = chart.timeScale().coordinateToLogical(x); const i = Math.max(0, Math.min(data.length - 1, Math.round(l))), b = data[i];
    let best = null, bd = 22; for (const v of [b.open, b.high, b.low, b.close]) { const yy = Y(v); if (yy !== null && Math.abs(yy - y) < bd) { bd = Math.abs(yy - y); best = v } }
    if (best !== null) { p = best; t = b.time } }
  return { t, p };
}
const segD = (x, y, a, b, clamp = true) => { const dx = b.x - a.x, dy = b.y - a.y, l2 = dx * dx + dy * dy; if (!l2) return Math.hypot(x - a.x, y - a.y);
  let k = ((x - a.x) * dx + (y - a.y) * dy) / l2; if (clamp) k = Math.max(0, Math.min(1, k)); return Math.hypot(x - (a.x + k * dx), y - (a.y + k * dy)) };
const pxPts = d => d.pts.map(q => ({ x: tToX(q.t), y: Y(q.p), p: q.p, t: q.t }));
const chanOff = P => { const a = P[0], b = P[1], c = P[2], ly = b.x === a.x ? a.y : a.y + (b.y - a.y) * (c.x - a.x) / (b.x - a.x); return c.y - ly };
function newDrawing(type) { return { id: Date.now() + Math.random(), type, pts: [], style: { color: DEFC[type] || "#2962ff", width: 2, dash: 0 } } }

// ---- rendering
function drawAll() {
  if (hideAll) return;
  const c = octx, H = $("overlay").clientHeight, W = plotW(); c.save(); c.beginPath(); c.rect(0, 0, W, H - 28); c.clip();
  for (const d of drawings) drawOne(d); if (dcur) drawOne(dcur, true); c.restore();
}
function tag(c, txt, x, y, bg = "#2962ff", fg = "#fff") { c.font = "11px Segoe UI"; const w = c.measureText(txt).width + 10; c.fillStyle = bg; c.beginPath(); c.roundRect(x, y - 9, w, 18, 4); c.fill(); c.fillStyle = fg; c.fillText(txt, x + 5, y + 4); return w }
function drawOne(d, preview) {
  const c = octx, st = Object.assign({ color: DEFC[d.type] || "#2962ff", width: 2, dash: 0 }, d.style || {}), P = pxPts(d), W = $("overlay").clientWidth, H = $("overlay").clientHeight;
  if (!P.length || P.some(q => q.y === null)) return; const a = P[0], b = P[1], col = st.color, T = d.type;
  c.save(); c.strokeStyle = col; c.fillStyle = col; c.lineWidth = st.width; c.lineJoin = c.lineCap = "round"; c.setLineDash(st.dash === 1 ? [7, 5] : st.dash === 2 ? [2, 4] : []); c.font = "11px Segoe UI";
  const line = (p, q) => { c.beginPath(); c.moveTo(p.x, p.y); c.lineTo(q.x, q.y); c.stroke() };
  const far = (p, q, both) => { const dx = q.x - p.x, dy = q.y - p.y, l = Math.hypot(dx, dy) || 1, k = (W + H) * 3 / l; return [both ? { x: p.x - dx * k, y: p.y - dy * k } : p, { x: p.x + dx * k, y: p.y + dy * k }] };
  if (EXTRA[T]) EXTRA[T](c, d, P, st, { line, far, W, H, col, tag, al });
  else if (T === "hline") { line({ x: 0, y: a.y }, { x: W, y: a.y }); tag(c, f2(a.p), 4, a.y - 11, al(col, .9)) }
  else if (T === "hray") { line(a, { x: W, y: a.y }); tag(c, f2(a.p), Math.max(4, a.x + 4), a.y - 11, al(col, .9)) }
  else if (T === "vline") line({ x: a.x, y: 0 }, { x: a.x, y: H });
  else if (b) {
    if (T === "trend") line(a, b);
    else if (T === "ray") line(...far(a, b, false));
    else if (T === "ext") line(...far(a, b, true));
    else if (T === "arrow") { line(a, b); const an = Math.atan2(b.y - a.y, b.x - a.x), s = 8 + st.width * 2; c.setLineDash([]); c.beginPath(); c.moveTo(b.x, b.y); c.lineTo(b.x - s * Math.cos(an - .45), b.y - s * Math.sin(an - .45)); c.lineTo(b.x - s * Math.cos(an + .45), b.y - s * Math.sin(an + .45)); c.closePath(); c.fill() }
    else if (T === "rect") { c.fillStyle = al(col, .15); c.fillRect(a.x, a.y, b.x - a.x, b.y - a.y); c.strokeRect(a.x, a.y, b.x - a.x, b.y - a.y) }
    else if (T === "ellipse") { c.fillStyle = al(col, .12); c.beginPath(); c.ellipse((a.x + b.x) / 2, (a.y + b.y) / 2, Math.abs(b.x - a.x) / 2 || 1, Math.abs(b.y - a.y) / 2 || 1, 0, 0, 7); c.fill(); c.stroke() }
    else if (T === "channel") {
      line(a, b);
      if (P[2]) { const o = chanOff(P); const a2 = { x: a.x, y: a.y + o }, b2 = { x: b.x, y: b.y + o }; line(a2, b2); c.fillStyle = al(col, .1); c.beginPath(); c.moveTo(a.x, a.y); c.lineTo(b.x, b.y); c.lineTo(b2.x, b2.y); c.lineTo(a2.x, a2.y); c.fill();
        c.setLineDash([4, 4]); line({ x: a.x, y: a.y + o / 2 }, { x: b.x, y: b.y + o / 2 }) } }
    else if (T === "fib") {
      const x0 = Math.min(a.x, b.x), x1 = Math.max(a.x, b.x) + 1; c.setLineDash([4, 3]); c.globalAlpha = .6; line(a, b); c.globalAlpha = 1; c.setLineDash(st.dash === 1 ? [7, 5] : []);
      let prev = null; for (const [l, lc] of FIBL) { const p = a.p + (b.p - a.p) * l, y = Y(p); if (y === null) continue;
        if (prev !== null) { c.fillStyle = al(lc, .07); c.fillRect(x0, Math.min(prev, y), x1 - x0, Math.abs(y - prev)) } prev = y;
        c.strokeStyle = lc; c.lineWidth = Math.max(1, st.width - 1); c.beginPath(); c.moveTo(x0, y); c.lineTo(x1, y); c.stroke(); c.fillStyle = lc; c.fillText(`${l} (${f2(p)})`, x0 + 4, y - 3) } }
    else if (T === "measure") {
      const dp = b.p - a.p, up = dp >= 0, mc = up ? "#2962ff" : "#f6465d"; c.setLineDash([]); c.fillStyle = al(mc, .15); c.strokeStyle = mc; c.fillRect(a.x, a.y, b.x - a.x, b.y - a.y); c.strokeRect(a.x, a.y, b.x - a.x, b.y - a.y);
      const bars = Math.round(tToL(b.t) - tToL(a.t)), secs = Math.abs(b.t - a.t), dur = secs >= 86400 ? (secs / 86400).toFixed(1) + "d" : `${Math.floor(secs / 3600)}h ${Math.round(secs % 3600 / 60)}m`;
      c.font = "11px Segoe UI"; const lines = [`${dp >= 0 ? "+" : ""}${f2(dp)} (${(dp / a.p * 100).toFixed(2)}%)  ${Math.round(dp / POINT)} pts`, `${bars} bars, ${dur}`], w = Math.max(...lines.map(s => c.measureText(s).width)) + 12, cx = (a.x + b.x) / 2 - w / 2, cy = up ? Math.min(a.y, b.y) - 44 : Math.max(a.y, b.y) + 8;
      c.fillStyle = mc; c.beginPath(); c.roundRect(cx, cy, w, 36, 4); c.fill(); c.fillStyle = "#fff"; lines.forEach((s, i) => c.fillText(s, cx + 6, cy + 14 + i * 14)) }
    else if (T === "long" || T === "short") {
      const s = P[2] || { x: b.x, y: a.y - (b.y - a.y) * .5, p: a.p - (b.p - a.p) * .5 }, xl = Math.min(a.x, b.x), w = Math.max(40, Math.abs(b.x - a.x)), tp = b.p - a.p, sp = s.p - a.p, rr = sp ? Math.abs(tp / sp) : 0;
      c.setLineDash([]); c.fillStyle = al("#2ebd85", .2); c.fillRect(xl, Math.min(a.y, b.y), w, Math.abs(b.y - a.y)); c.fillStyle = al("#f6465d", .2); c.fillRect(xl, Math.min(a.y, s.y), w, Math.abs(s.y - a.y));
      c.strokeStyle = "#9aa0ad"; line({ x: xl, y: a.y }, { x: xl + w, y: a.y }); c.font = "11px Segoe UI";
      tag(c, `Target: ${tp >= 0 ? "+" : ""}${f2(tp)} (${(tp / a.p * 100).toFixed(2)}%)  ${Math.round(tp / POINT)} pts`, xl + w / 2 - 70, b.y + (b.y < a.y ? -12 : 12), "#2ebd85");
      tag(c, `Stop: ${sp >= 0 ? "+" : ""}${f2(sp)} (${(sp / a.p * 100).toFixed(2)}%)`, xl + w / 2 - 55, s.y + (s.y < a.y ? -12 : 12), "#f6465d"); tag(c, `Risk/Reward ${rr.toFixed(2)}`, xl + w / 2 - 38, a.y + (b.y < a.y ? 14 : -14), "#2a2e39") }
    else if (T === "brush") { c.beginPath(); P.forEach((q, i) => i ? c.lineTo(q.x, q.y) : c.moveTo(q.x, q.y)); c.stroke() }
  }
  if (T === "text") { c.font = `${[12, 14, 18, 24][Math.min(3, st.width - 1)] || 14}px Segoe UI`; c.fillText(d.text || "Text", a.x, a.y) }
  c.restore();
  if (d === sel && !preview) { c.save(); for (const q of handlePts(d, P)) { c.fillStyle = "#131722"; c.strokeStyle = "#2962ff"; c.lineWidth = 2; c.beginPath(); c.arc(q.x, q.y, 5, 0, 7); c.fill(); c.stroke() } c.restore() }
}
function handlePts(d, P) { if (d.type === "brush" || d.type === "highlighter") return []; if (d.type === "long" || d.type === "short") { const a = P[0], b = P[1], s = P[2]; return [a, b, s].filter(Boolean) } return P }

// ---- hit testing
function hitDist(d, P, x, y) {
  const T = d.type, a = P[0], b = P[1];
  if (P.some(q => q.y === null)) return 1e9;
  if (HITX[T]) return HITX[T](d, P, x, y);
  if (T === "hline") return Math.abs(y - a.y); if (T === "hray") return x >= a.x - 6 ? Math.abs(y - a.y) : 1e9; if (T === "vline") return Math.abs(x - a.x);
  if (T === "text") { octx.font = "14px Segoe UI"; const w = octx.measureText(d.text || "Text").width; return x >= a.x - 4 && x <= a.x + w + 4 && y >= a.y - 16 && y <= a.y + 4 ? 0 : 1e9 }
  if (!b && !EXTRA[T]) return 1e9;
  if (T === "trend" || T === "arrow") return segD(x, y, a, b); if (T === "ext") return segD(x, y, a, b, false);
  if (T === "ray") { const k = ((x - a.x) * (b.x - a.x) + (y - a.y) * (b.y - a.y)); return k < 0 ? Math.hypot(x - a.x, y - a.y) : segD(x, y, a, b, false) }
  if (T === "channel") { let m = segD(x, y, a, b); if (P[2]) { const o = chanOff(P); m = Math.min(m, segD(x, y, { x: a.x, y: a.y + o }, { x: b.x, y: b.y + o })) } return m }
  if (T === "fib") { const x0 = Math.min(a.x, b.x) - 6, x1 = Math.max(a.x, b.x) + 6; if (x < x0 || x > x1) return 1e9; let m = 1e9; for (const [l] of FIBL) { const yy = Y(a.p + (b.p - a.p) * l); if (yy !== null) m = Math.min(m, Math.abs(y - yy)) } return m }
  if (T === "rect" || T === "measure") return x >= Math.min(a.x, b.x) && x <= Math.max(a.x, b.x) && y >= Math.min(a.y, b.y) && y <= Math.max(a.y, b.y) ? 0 : 1e9;
  if (T === "ellipse") { const cx = (a.x + b.x) / 2, cy = (a.y + b.y) / 2, rx = Math.abs(b.x - a.x) / 2 + 3, ry = Math.abs(b.y - a.y) / 2 + 3; return ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1 ? 0 : 1e9 }
  if (T === "long" || T === "short") { const s = P[2] || b, xl = Math.min(a.x, b.x), w = Math.max(40, Math.abs(b.x - a.x)), ys = [a.y, b.y, s.y]; return x >= xl && x <= xl + w && y >= Math.min(...ys) && y <= Math.max(...ys) ? 0 : 1e9 }
  if (T === "brush") { let m = 1e9; for (let i = 1; i < P.length; i++) m = Math.min(m, segD(x, y, P[i - 1], P[i])); return m }
  if (HITX[T]) return HITX[T](d, P, x, y);
  if (EXTRA[T]) { let m = 1e9; for (let i = 1; i < P.length; i++) m = Math.min(m, segD(x, y, P[i - 1], P[i])); return m }
  return 1e9;
}
function hitTest(x, y) {
  if (sel) { const P = pxPts(sel), hp = handlePts(sel, P); for (let i = 0; i < hp.length; i++) if (Math.hypot(hp[i].x - x, hp[i].y - y) <= 9) return { d: sel, idx: i } }
  for (let i = drawings.length - 1; i >= 0; i--) if (hitDist(drawings[i], pxPts(drawings[i]), x, y) <= 6) return { d: drawings[i], idx: -1 };
  return null;
}

// ---- creating drawings (overlay is active while a tool is selected)
const ov = $("overlay"); let txtBox = null;
function finish() {
  const d = dcur; dcur = null; if (!d) return; if (d.type === "emoji") d.text = curEmoji;
  if (d.type === "zoom") { const l0 = tToL(Math.min(d.pts[0].t, d.pts[1].t)), l1 = tToL(Math.max(d.pts[0].t, d.pts[1].t)); if (l1 - l0 > 2) chart.timeScale().setVisibleLogicalRange({ from: l0, to: l1 }); return setTool("cursor") } if ((d.type === "brush" || d.type === "highlighter") && d.pts.length < 2) return;
  if ((d.type === "long" || d.type === "short") && d.pts.length === 2) d.pts.push({ t: d.pts[1].t, p: d.pts[0].p - (d.pts[1].p - d.pts[0].p) * .5 });
  delete d.down; delete d.painting; drawings.push(d); sel = d; commit(); if (!keep) setTool("cursor"); showStyle();
}
function askText(pt, x, y, d) {
  if (txtBox) txtBox.remove(); const i = txtBox = document.createElement("input"); i.id = "txtIn"; i.value = d ? d.text : ""; i.placeholder = "Type text, Enter to confirm"; i.style.left = x + "px"; i.style.top = y + "px"; wrap.append(i); i.focus();
  const done = ok => { if (!txtBox) return; const v = i.value.trim(); txtBox.remove(); txtBox = null;
    if (ok && v) { if (d) { d.text = v; commit() } else { const n = newDrawing("text"); n.pts = [pt]; n.text = v; n.style.width = 2; dcur = n; finish() } } else if (!d && !keep) setTool("cursor") };
  i.onkeydown = e => { e.stopPropagation(); if (e.key === "Enter") done(true); if (e.key === "Escape") done(false) }; i.onblur = () => done(true);
}
ov.addEventListener("mousedown", e => {
  if (!act || e.button !== 0) return; const pt = evPt(e), r = ov.getBoundingClientRect(); if (e.clientX - r.left > plotW()) return; e.preventDefault();
  if (act === "text") return askText(pt, e.clientX - r.left, e.clientY - r.top);
  if (!dcur) { dcur = newDrawing(act); dcur.down = { x: e.clientX, y: e.clientY }; dcur.pts = [pt];
    if (act === "brush" || act === "highlighter") { dcur.painting = true; return } if (NEED[act] === 1) return finish(); dcur.pts.push({ ...pt }); return }
  dcur.pts[dcur.pts.length - 1] = pt; if (dcur.pts.length >= NEED[act]) finish(); else dcur.pts.push({ ...pt });
});
ov.addEventListener("mousemove", e => { if (!dcur) return; const pt = evPt(e); if (dcur.painting) { const l = dcur.pts[dcur.pts.length - 1]; if (Math.abs(tToX(l.t) - tToX(pt.t)) + Math.abs(Y(l.p) - Y(pt.p)) > 3) dcur.pts.push(pt) } else dcur.pts[dcur.pts.length - 1] = pt });
ov.addEventListener("mouseup", e => {
  if (!dcur) return; if (dcur.painting) return finish();
  if (dcur.down && dcur.pts.length === 2 && Math.hypot(e.clientX - dcur.down.x, e.clientY - dcur.down.y) > 6) {      // click-and-drag creation
    dcur.pts[1] = evPt(e); dcur.down = null; if (NEED[act] === 2) finish(); else dcur.pts.push({ ...dcur.pts[1] }) } else dcur.down = null;      // click-click creation
});

ov.addEventListener("dblclick", () => { if (dcur && NEED[act] >= 50) { dcur.pts.pop(); if (dcur.pts.length >= 2) finish(); else dcur = null } });
// ---- selecting, moving and editing (cursor mode)
wrap.addEventListener("mousedown", e => {
  if (act || e.button !== 0 || (typeof drag !== "undefined" && drag) || e.target.closest("#drawStyle") || e.target.id === "txtIn") return;
  const r = wrap.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top; if (x > plotW() || hideAll) return;
  const h = lockAll ? null : hitTest(x, y); if (!h) { if (sel) { sel = null; showStyle() } return }
  sel = h.d; showStyle(); e.stopPropagation(); e.preventDefault(); if (h.d.locked) return;
  mv = { d: h.d, idx: h.idx, x0: x, y0: y, orig: JSON.parse(JSON.stringify(h.d.pts)), changed: false }; chart.applyOptions({ handleScroll: false, handleScale: false });
}, true);
window.addEventListener("mousemove", e => {
  const r = wrap.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
  if (mv) { const d = mv.d; mv.changed = true;
    if (mv.idx >= 0) { const q = ptXY(x, y); d.pts[mv.idx] = d.type === "hline" || d.type === "hray" || d.type === "vline" ? q : q;
      if ((d.type === "long" || d.type === "short") && mv.idx === 2) d.pts[2] = { t: d.pts[1].t, p: q.p } }
    else d.pts = mv.orig.map(q => ({ t: xToT(tToX(q.t) + x - mv.x0), p: series.coordinateToPrice(Y(q.p) + y - mv.y0) })); return }
  if (!act && !(typeof drag !== "undefined" && drag) && x >= 0 && x <= plotW() && y >= 0 && !lockAll && !hideAll && e.target.closest && e.target.closest("#chartwrap")) { const h = hitTest(x, y); if (h) wrap.style.cursor = h.idx >= 0 ? "pointer" : "move" }
});
window.addEventListener("mouseup", () => { if (!mv) return; const m = mv; mv = null; chart.applyOptions({ handleScroll: true, handleScale: true }); if (m.changed) commit() });
wrap.addEventListener("dblclick", e => { if (sel && sel.type === "text") { const r = wrap.getBoundingClientRect(); askText(null, e.clientX - r.left, e.clientY - r.top, sel) } });

// ---- floating style bar
function showStyle() {
  const box = $("drawStyle"); if (!sel) { box.style.display = "none"; return }
  const s = Object.assign({ color: DEFC[sel.type] || "#2962ff", width: 2, dash: 0 }, sel.style || {});
  box.innerHTML = `<b class="small">${NAMES[sel.type]}</b>` + SWATCH.map(c => `<button class="sw ${c === s.color ? "on" : ""}" data-c="${c}" style="background:${c}"></button>`).join("") +
    `<select id="dsW">${[1, 2, 3, 4].map(w => `<option value="${w}" ${w === s.width ? "selected" : ""}>${w}px</option>`).join("")}</select><select id="dsD"><option value="0" ${s.dash === 0 ? "selected" : ""}>Solid</option><option value="1" ${s.dash === 1 ? "selected" : ""}>Dashed</option><option value="2" ${s.dash === 2 ? "selected" : ""}>Dotted</option></select>` +
    `<button data-a="lock" title="Lock / unlock this drawing" class="${sel.locked ? "on" : ""}">${svg("lock", 15)}</button><button data-a="clone" title="Clone">${svg("clone", 15)}</button><button data-a="del" title="Delete (Del)">${svg("trash", 15)}</button>`;
  box.style.display = "flex";
}
$("drawStyle").addEventListener("mousedown", e => e.stopPropagation());
$("drawStyle").addEventListener("click", e => {
  if (!sel) return; sel.style = Object.assign({ color: DEFC[sel.type] || "#2962ff", width: 2, dash: 0 }, sel.style || {}); const b = e.target.closest("button"); if (!b) return;
  if (b.dataset.c) { sel.style.color = b.dataset.c; commit(); showStyle() }
  else if (b.dataset.a === "del") { drawings = drawings.filter(d => d !== sel); sel = null; commit(); showStyle() }
  else if (b.dataset.a === "lock") { sel.locked = !sel.locked; commit(); showStyle() }
  else if (b.dataset.a === "clone") { const n = JSON.parse(JSON.stringify(sel)); n.id = Date.now() + Math.random(); n.pts = n.pts.map(q => ({ t: q.t + per() * 3, p: q.p })); drawings.push(n); sel = n; commit(); showStyle() }
});
$("drawStyle").addEventListener("change", e => { if (!sel) return; sel.style = Object.assign({ color: DEFC[sel.type] || "#2962ff", width: 2, dash: 0 }, sel.style || {}); if (e.target.id === "dsW") sel.style.width = +e.target.value; if (e.target.id === "dsD") sel.style.dash = +e.target.value; commit() });

// ---- keyboard
document.addEventListener("keydown", e => {
  const el = document.activeElement; if (el && /^(INPUT|SELECT|TEXTAREA)$/.test(el.tagName)) return;
  if (e.key === "Enter" && dcur && NEED[act] >= 50) { dcur.pts.pop(); if (dcur.pts.length >= 2) finish(); else dcur = null }
  if (e.key === "Escape") { if (dcur) dcur = null; else if (sel) { sel = null; showStyle() } setTool("cursor") }
  else if ((e.key === "Delete" || e.key === "Backspace") && sel) { drawings = drawings.filter(d => d !== sel); sel = null; commit(); showStyle() }
  else if (e.ctrlKey && e.key.toLowerCase() === "z") { e.preventDefault(); undo() } else if (e.ctrlKey && e.key.toLowerCase() === "y") { e.preventDefault(); redo() }
});
// toolbar buttons that live in the chart header (undo / redo)
const ub = document.getElementById("hUndo"), rb = document.getElementById("hRedo"); if (ub) { ub.innerHTML = svg("undo"); ub.onclick = undo } if (rb) { rb.innerHTML = svg("redo"); rb.onclick = redo }
buildBar();
