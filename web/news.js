// Economic-calendar markers in the style of the Exness web terminal:
// shaded vertical bands behind each event + small impact "pills" (1/2/3 bars) along the bottom of the chart, a US flag on high-impact USD events,
// and a hover card with Actual / Forecast / Previous. Upcoming events (name, time, impact only, never values) are shown to the right of the last candle.
const NIMP = { high: "#e5484d", medium: "#f0a020", low: "#8a8f9a" }, NBARS = { high: 3, medium: 2, low: 1 };
let newsRects = [], newsHoverX = null;
function flag(c, cx, cy, r) {
  c.save(); c.beginPath(); c.arc(cx, cy, r, 0, 7); c.clip(); c.fillStyle = "#fff"; c.fillRect(cx - r, cy - r, 2 * r, 2 * r); c.fillStyle = "#d33";
  for (let i = 0; i < 4; i++) c.fillRect(cx - r, cy - r + i * (r * 2 / 4) + 0.5, 2 * r, r / 4); c.fillStyle = "#23408f"; c.fillRect(cx - r, cy - r, r * 1.1, r * 1.1); c.restore();
  c.strokeStyle = "#0008"; c.lineWidth = 1; c.beginPath(); c.arc(cx, cy, r, 0, 7); c.stroke();
}
function drawNewsIcons() {
  const c = octx, W = plotW(), H = $("overlay").clientHeight, axisH = 28, y0 = H - axisH - 16; newsRects = [];
  if (!data.length) return; const last = data[data.length - 1].time, bw = Math.max(3, Math.abs(tToX(last) - tToX(last - per())));
  const RANK = { high: 3, medium: 2, low: 1 }, minRank = { M1: 1, M5: 1, M15: 1, M30: 2, H1: 3, H4: 3, D1: 3 }[tf] || 1;      // zoomed-out charts only show the important events
  const ev = [...news.released.map(e => ({ ...e, up: false })), ...news.upcoming.map(e => ({ ...e, up: true }))].filter(e => (RANK[e.impact] || 1) >= minRank && (x => x > -40 && x < W + 40)(tToX(e.t))).sort((a, b) => a.t - b.t);
  c.save(); c.beginPath(); c.rect(0, 0, W, H); c.clip();
  const Z = news.zones || { high: [15, 10], medium: [3, 10], low: [0, 3] };      // shaded zone = the window where Exness cuts leverage / widens spread
  const zc = { high: "rgba(190,50,60,.26)", medium: "rgba(200,130,40,.16)", low: "rgba(138,143,154,.10)" };
  for (const imp of ["low", "medium", "high"]) {      // overlapping zones of the same impact are merged into ONE band, so busy periods do not turn into a solid wall
    const iv = ev.filter(e => e.impact === imp).map(e => [tToX(e.t - Z[imp][0] * 60), tToX(e.t + Z[imp][1] * 60)]).map(([p, q]) => [p, Math.max(q, p + 3)]); let cur = null; const out = [];
    for (const v of iv) { if (cur && v[0] <= cur[1] + 2) cur[1] = Math.max(cur[1], v[1]); else { cur = v.slice(); out.push(cur) } }
    c.fillStyle = zc[imp]; for (const [p, q] of out) c.fillRect(p, 0, q - p, H - axisH) }
  if (newsHoverX !== null) { c.strokeStyle = "#ffffff66"; c.setLineDash([3, 3]); c.beginPath(); c.moveTo(newsHoverX, 0); c.lineTo(newsHoverX, H - axisH); c.stroke(); c.setLineDash([]) }
  // pills: events closer than ~26px are drawn as ONE pill (highest impact; a small number shows how many events it holds)
  const coarse = ['H1', 'H4', 'D1'].includes(tf), KEY = /FOMC|Fed|Non-?Farm|Payroll|CPI|PCE|GDP|Interest|Powell|Unemployment Rate/i;      // zoomed out: pills only for the big market movers, zones still show every high-impact window
  const groups = []; for (const e of ev.filter(e => !coarse || KEY.test(e.event))) { const x = tToX(e.t), g = groups[groups.length - 1]; if (g && x - g.x0 < (coarse ? 44 : 26)) g.es.push(e); else groups.push({ x0: x, es: [e] }) }
  for (const g of groups) {
    const top = g.es.reduce((m, e) => (RANK[e.impact] || 1) > (RANK[m.impact] || 1) ? e : m), e = top, x = g.x0, col = NIMP[e.impact] || NIMP.low, w = 26, px = x - 12, py = y0 - 9, anyUp = g.es.every(q => q.up);
    c.fillStyle = anyUp ? "#1d1f26" : "#2a1215"; c.strokeStyle = col; c.lineWidth = 1.5; c.setLineDash(anyUp ? [3, 2] : []); c.beginPath(); c.roundRect(px, py, w, 19, 9.5); c.fill(); c.stroke(); c.setLineDash([]);
    c.fillStyle = col; const n = NBARS[e.impact] || 1; for (let i = 0; i < n; i++) c.fillRect(px + 13 - n * 2.5 + i * 5 + 0.5, py + 15 - (4 + i * 3.5), 3, 4 + i * 3.5);
    if (g.es.some(q => q.impact === "high" && /USD|FOMC|Payroll|CPI|GDP|Unemployment|PCE|PPI|Retail|Claims/i.test(q.event + (q.currency || "USD")))) flag(c, px + w + 1, py + 9.5, 8);
    if (g.es.length > 1) { c.fillStyle = "#fff"; c.font = "bold 10px Segoe UI"; c.fillText("×" + g.es.length, px + w + 11, py + 5) }
    newsRects.push({ x: px, y: py, w: w + 8, h: 19, cx: x, e, grp: g.es });
  }
  c.restore();
}
wrap.addEventListener("mousemove", ev => {
  const r = wrap.getBoundingClientRect(), x = ev.clientX - r.left, y = ev.clientY - r.top, tip = $("newsTip"); const h = newsRects.find(q => x >= q.x && x <= q.x + q.w && y >= q.y - 2 && y <= q.y + q.h + 2);
  if (!h) { tip.style.display = "none"; newsHoverX = null; return }
  newsHoverX = h.cx; const group = h.grp;
  tip.innerHTML = group.map(e => `<div class="nc"><div class="nh"><span class="nb" style="color:${NIMP[e.impact]}">${"▮".repeat(NBARS[e.impact] || 1)}</span><b>${e.event}</b></div><div class="small">USD · ${fmtT(e.t)} ${zone.split(" ")[0]}${e.up ? " · upcoming" : ""}</div>` +
    `<div class="nv"><span>Actual<b>${e.up ? "—" : e.actual || "—"}</b></span><span>Forecast<b>${e.forecast || "—"}</b></span><span>Previous<b>${e.up ? "—" : e.previous || "—"}</b></span></div></div>`).join("");
  tip.style.display = "block"; const th = tip.offsetHeight; tip.style.left = Math.max(4, Math.min(h.x - 60, r.width - 300)) + "px"; tip.style.top = Math.max(4, h.y - th - 8) + "px";
});
wrap.addEventListener("mouseleave", () => { $("newsTip").style.display = "none"; newsHoverX = null });
