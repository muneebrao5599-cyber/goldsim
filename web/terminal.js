// GoldSim terminal front-end. All prices/candles come from the server, which never sends future data.
const $ = id => document.getElementById(id);
const IANA = { "UTC (Exness server)": "UTC", "Pakistan (UTC+5)": "Asia/Karachi", "London": "Europe/London", "New York": "America/New_York" };
let tf = "M1", zone = "Pakistan (UTC+5)", started = false, data = [], lastT = 0, S = null, busy = false;
let closedCount = -1, openKey = "", pendKey = "", orderMode = "market", lastLog = 0, tool = null, pending = [];
const POINT = 0.001, f2 = x => (+x).toFixed(2), f3 = x => (+x).toFixed(3);

const api = (p, b, method) => fetch("/api/" + p, (b !== undefined || method) ? { method: method || "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b || {}) } : {})
  .then(async r => { const j = await r.json().catch(() => ({})); if (!r.ok) throw new Error(j.detail || r.statusText); return j });

// ---------- time zone display (the chart library shows UTC, so we shift timestamps by the zone offset) ----------
const offCache = {};
function offset(t) {
  const z = IANA[zone], k = z + Math.floor(t / 1800); if (k in offCache) return offCache[k];
  const p = new Intl.DateTimeFormat("en-US", { timeZone: z, hourCycle: "h23", year: "numeric", month: "numeric", day: "numeric", hour: "numeric", minute: "numeric", second: "numeric" })
    .formatToParts(new Date(t * 1000)).reduce((a, x) => (a[x.type] = +x.value, a), {});
  return offCache[k] = Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute, p.second) / 1000 - t;
}
const sh = t => t + offset(t), unsh = t => t - offset(t - offset(t));
const shift = c => ({ time: sh(c.time), open: c.open, high: c.high, low: c.low, close: c.close });
const fmtT = t => new Date(sh(t) * 1000).toISOString().replace("T", " ").slice(0, 19);

// ---------- chart ----------
const chart = LightweightCharts.createChart($("chart"), {
  layout: { background: { color: "#12151b" }, textColor: "#b2b5be", fontSize: 12 }, grid: { vertLines: { color: "#1c2029" }, horzLines: { color: "#1c2029" } },
  timeScale: { timeVisible: true, secondsVisible: false, borderColor: "#2a2e39", rightOffset: 8 },
  rightPriceScale: { borderColor: "#2a2e39", scaleMargins: { top: 0.05, bottom: 0.05 } }, crosshair: { mode: 0, vertLine: { style: 2, color: "#7d828f" }, horzLine: { style: 2, color: "#7d828f" } } });
const series = chart.addCandlestickSeries({ upColor: "#2962ff", downColor: "#e5484d", borderVisible: false, wickUpColor: "#2962ff", wickDownColor: "#e5484d",
  priceFormat: { type: "price", precision: 3, minMove: 0.001 }, lastValueVisible: false, priceLineVisible: false });
const bidLine = series.createPriceLine({ price: 0, color: "#f6465d", lineWidth: 1, lineStyle: 2, title: "Bid", axisLabelVisible: true });
const askLine = series.createPriceLine({ price: 0, color: "#2ebd85", lineWidth: 1, lineStyle: 2, title: "Ask", axisLabelVisible: true });
function fit() { const w = $("chartwrap"); chart.resize(w.clientWidth, w.clientHeight);
  const o = $("overlay"), r = devicePixelRatio || 1; o.width = w.clientWidth * r; o.height = w.clientHeight * r; o.style.width = w.clientWidth + "px"; o.style.height = w.clientHeight + "px"; }
new ResizeObserver(fit).observe($("chartwrap")); fit();

async function reload() {
  const c = await api(`candles?tf=${tf}&count=3000`); data = c; lastT = c.length ? c[c.length - 1].time : 0;
  series.setData(c.map(shift)); updateInds(true);
}

// ---------- order lines on the chart (entry / SL / TP / pending) – SL, TP and pending price can be dragged ----------
const lines = {};   // key -> {line, price, drag, id, field, kind}
const typeName = t => t.replace("_", " ").replace(/\b\w/g, c => c.toUpperCase());
let drag = null;    // {key, start, price, kind, id, field, side, entry, lots, moved}
const COL = { sl: "#f6465d", tp: "#2ebd85" };
function ticketSide() { return typeof sideNow === "function" ? sideNow() : "buy" }
function syncLines() {
  const want = {};
  for (const p of S.positions) {
    const pl = (p.profit >= 0 ? "+" : "") + f2(p.profit);
    want["e" + p.id] = { price: p.open_price, color: "#4c8dff", title: `#${p.id} ${p.side.toUpperCase()} ${p.lots}  ${pl}`, style: 0, id: p.id, kind: "entry", side: p.side, lots: p.lots, entry: p.open_price, sl: p.sl, tp: p.tp, pl: p.profit };
    for (const f of ["sl", "tp"]) if (p[f]) want[f + p.id] = { price: p[f], color: COL[f], title: `${f.toUpperCase()} #${p.id}`, style: 2, drag: true, id: p.id, field: f, kind: "pos", side: p.side, lots: p.lots, entry: p.open_price };
  }
  for (const o of S.pendings) {
    const side = o.type.split("_")[0];
    want["pp" + o.id] = { price: o.price, color: "#f0b90b", title: `#${o.id} ${typeName(o.type)} ${o.lots}`, style: 1, drag: true, id: o.id, field: "price", kind: "pend", side, lots: o.lots, entry: o.price, sl: o.sl, tp: o.tp };
    for (const f of ["sl", "tp"]) if (o[f]) want["p" + f + o.id] = { price: o[f], color: COL[f], title: `${f.toUpperCase()} #${o.id}`, style: 2, drag: true, id: o.id, field: f, kind: "pend", side, lots: o.lots, entry: o.price };
  }
  // the order being prepared in the panel: its SL / TP are drawn too and can be dragged before you confirm
  if (S.ask && pendSide) {      // only while you are preparing an order (Sell / Buy pressed), never just because the boxes hold numbers
    const side = ticketSide(), ref = refFor(side), lots = volVal() || 0.01;
    want.nE = { price: ref, color: "#9aa0ad", title: `New ${side.toUpperCase()} ${lots}`, style: 3, kind: "ticket-entry", side, lots, entry: ref, sl: fv("sl"), tp: fv("tp") };
    for (const f of ["sl", "tp"]) { const lv = level(f, side, ref); if (lv !== null) want["n" + f] = { price: lv, color: COL[f], title: `new ${f.toUpperCase()}`, style: 3, drag: true, field: f, kind: "ticket", side, lots, entry: ref } }
  }
  for (const k in lines) if (!(k in want) && !(drag && drag.key === k)) { series.removePriceLine(lines[k].line); delete lines[k]; }
  for (const k in want) {
    const w = want[k];
    if (!lines[k]) lines[k] = { line: series.createPriceLine({ price: w.price, color: w.color, lineWidth: 1, lineStyle: w.style, title: "", axisLabelVisible: true }) };
    const held = drag && drag.key === k;       // the line you are holding must not jump back when a new tick arrives
    Object.assign(lines[k], w, { drag: w.drag, sl: w.sl, tp: w.tp, price: held ? drag.price : w.price });
    lines[k].line.applyOptions({ price: lines[k].price, color: w.color });
  }
  drawTags();
}
// ---------- tags on the lines: drag "TP" / "SL" off the entry line to create them, drag a tag to move it, × to remove / close ----------
const wrap = $("chartwrap"), tagBox = document.createElement("div"); tagBox.id = "tags"; wrap.appendChild(tagBox);
const tags = {};
const usdOf = (l, price) => (l.side === "buy" ? price - l.entry : l.entry - price) * l.lots * 100;
const signed = v => (v >= 0 ? "+" : "−") + Math.abs(v).toFixed(2);
function drawTags() {
  const want = {};
  for (const k in lines) {
    const l = lines[k];
    if (l.kind === "entry" || l.kind === "ticket-entry") {
      const miss = ["tp", "sl"].filter(f => l[f] === null || l[f] === undefined);
      want[k] = `<b>${l.title.replace("  ", " · ")}</b>` + miss.map(f => `<span class="chip ${f}" data-new="${f}" title="Drag to set ${f.toUpperCase()}">${f.toUpperCase()}</span>`).join("") + (l.kind === "entry" ? `<span class="x" data-close title="Close this trade">✕</span>` : "");
    } else if (l.drag) {
      const price = drag && drag.key === k ? drag.price : l.price;
      want[k] = l.field === "price" ? `<b>${l.title}</b><span class="val">${f2(price)}</span>` + ["tp", "sl"].filter(f => !l[f]).map(f => `<span class="chip ${f}" data-new="${f}">${f.toUpperCase()}</span>`).join("")
        : `<b class="${l.field}">${l.field.toUpperCase()}</b><span class="val">${f2(price)} · ${signed(usdOf(l, price))} USD</span><span class="x" data-del title="Remove">✕</span>`;
    }
  }
  for (const k in tags) if (!(k in want)) { tags[k].remove(); delete tags[k] }
  for (const k in want) {
    if (!tags[k]) { const d = document.createElement("div"); d.className = "tag"; d.dataset.k = k; tagBox.appendChild(d); tags[k] = d }
    const d = tags[k]; if (d._h !== want[k]) { d._h = want[k]; d.innerHTML = want[k] } d.style.borderColor = lines[k].color; d.classList.toggle("drag", !!lines[k].drag);
  }
  placeTags();
}
function placeTags() {
  const h = wrap.clientHeight, used = [];
  for (const k in tags) { const l = lines[k]; if (!l) continue; const y = series.priceToCoordinate(drag && drag.key === k ? drag.price : l.price), d = tags[k];
    if (y === null || y < 0 || y > h) { d.style.display = "none"; continue }
    let x = 0; for (const u of used) if (Math.abs(u.y - y) < 20) x = Math.max(x, u.right);      // lines close together: put the tags side by side
    d.style.display = "flex"; d.style.top = (y - 10) + "px"; const left = 70 + x; d.style.left = left + "px"; used.push({ y, right: left - 70 + d.offsetWidth + 6 });
  }
}
(function follow() { placeTags(); requestAnimationFrame(follow) })();
const plotW = () => wrap.clientWidth - (chart.priceScale("right").width() || 60);
const localY = e => e.clientY - wrap.getBoundingClientRect().top;
function startDrag(key) {
  const l = lines[key]; drag = { key, start: l.price, price: l.price, kind: l.kind, id: l.id, field: l.field, moved: false };
  chart.applyOptions({ handleScroll: false, handleScale: false }); document.body.style.cursor = "ns-resize";
}
function startNew(parentKey, f) {      // pull a new SL / TP out of an entry (or pending price) line
  const p = lines[parentKey], kind = p.kind === "entry" ? "pos" : p.kind === "ticket-entry" ? "ticket" : "pend";
  const key = kind === "ticket" ? "n" + f : (kind === "pos" ? f : "p" + f) + p.id;
  lines[key] = { line: series.createPriceLine({ price: p.price, color: COL[f], lineWidth: 1, lineStyle: 2, title: "", axisLabelVisible: true }), price: p.price, color: COL[f], drag: true, id: p.id, field: f, kind, side: p.side, lots: p.lots, entry: p.entry };
  startDrag(key); drag.isNew = true; drawTags();
}
function hitLine(y) {
  let best = null, bd = 8;
  for (const k in lines) { const l = lines[k]; if (!l.drag) continue; const yy = series.priceToCoordinate(l.price); if (yy === null) continue;
    const d = Math.abs(yy - y); if (d < bd) { bd = d; best = k } }
  return best;
}
tagBox.addEventListener("mousedown", e => {
  const tag = e.target.closest(".tag"); if (!tag || e.button !== 0) return; e.stopPropagation(); e.preventDefault();
  const k = tag.dataset.k;
  if (e.target.dataset.new) return startNew(k, e.target.dataset.new);
  if ("del" in e.target.dataset) return removeLevel(k);
  if ("close" in e.target.dataset) return api(`position/${lines[k].id}/close`, {}).then(() => { openKey = ""; tick() }).catch(er => flash(er.message));
  if (lines[k].drag) startDrag(k);
});
wrap.addEventListener("mousedown", e => {
  if (e.target.closest("#tags") || tool || e.button !== 0) return; if (e.clientX - wrap.getBoundingClientRect().left > plotW()) return;
  const k = hitLine(localY(e)); if (!k) return; e.stopPropagation(); e.preventDefault(); startDrag(k);
}, true);
window.addEventListener("mousemove", e => {
  if (drag) { const p = series.coordinateToPrice(localY(e)); if (p !== null) { drag.price = Math.round(p * 1000) / 1000; drag.moved = true; lines[drag.key].price = drag.price; lines[drag.key].line.applyOptions({ price: drag.price }); if (drag.kind === "ticket") writeTicket(drag.field, drag.price); drawTags() } return; }
  if (!tool) wrap.style.cursor = (e.clientX - wrap.getBoundingClientRect().left <= plotW() && hitLine(localY(e))) ? "ns-resize" : "";
});
function writeTicket(f, price) {      // dragging the line of the order being prepared updates the box in the panel, in that box's unit
  const side = ticketSide(), ref = refFor(side), u = $(f + "Unit").value, lots = volVal() || 0.01, eq = S.account.equity, d = Math.abs(price - ref);
  $(f).value = u === "price" ? price.toFixed(2) : u === "pips" ? (d / PIP).toFixed(1) : u === "money" ? (d * lots * 100).toFixed(2) : (d * lots * 100 / eq * 100).toFixed(2);
  stopInfo(); if (typeof riskCalc === "function") riskCalc();
}
async function modify(l, field, price) {
  if (l.kind === "pos") { const p = S.positions.find(x => x.id === l.id); if (!p) throw new Error("This trade is already closed"); await api(`position/${l.id}/modify`, { sl: field === "sl" ? price : p.sl, tp: field === "tp" ? price : p.tp }) }
  else { const o = S.pendings.find(x => x.id === l.id); if (!o) throw new Error("This order is no longer pending"); await api(`pending/${l.id}/modify`, { price: field === "price" ? price : o.price, sl: field === "sl" ? price : o.sl, tp: field === "tp" ? price : o.tp }) }
}
async function removeLevel(k) {
  const l = lines[k];
  if (l.kind === "ticket") { $(l.field).value = ""; stopInfo(); return syncLines() }
  try { await modify(l, l.field, null); flash(`${l.field.toUpperCase()} removed`, true) } catch (e) { flash(e.message) }
  openKey = pendKey = ""; tick();
}
window.addEventListener("mouseup", async () => {
  if (!drag) return; const d = drag, l = lines[d.key]; drag = null; chart.applyOptions({ handleScroll: true, handleScale: true }); document.body.style.cursor = "";
  const drop = () => { if (d.isNew && lines[d.key]) { series.removePriceLine(lines[d.key].line); delete lines[d.key] } };
  if (!d.moved || (!d.isNew && Math.abs(d.price - d.start) < 1e-9)) { drop(); return syncLines() }
  if (d.kind === "ticket") return syncLines();
  try { await modify(l, d.field, d.price); flash(`${d.field.toUpperCase()} set at ${f2(d.price)}`, true) }
  catch (e) { flash(e.message); drop(); if (lines[d.key]) lines[d.key].price = d.start }
  openKey = pendKey = ""; tick();
});

// ---------- small helpers: messages and modal ----------
function flash(t, ok) { const m = $("orderMsg"); m.textContent = t; m.className = "msg " + (ok ? "ok" : "err"); setTimeout(() => { if (m.textContent === t) m.textContent = "" }, 6000); }
function modalAsk(text, fields = []) {
  return new Promise(res => {
    $("modalText").innerHTML = text; $("modalInputs").innerHTML = fields.map(f => `<div class="row"><label>${f.label}</label><input data-n="${f.name}" type="${f.type || "number"}" step="any" maxlength="30" value="${f.value}"></div>`).join("");
    $("modal").style.display = "flex"; const done = v => { $("modal").style.display = "none"; res(v) };
    $("mOk").onclick = () => done(Object.fromEntries([...$("modalInputs").querySelectorAll("input")].map(i => [i.dataset.n, i.type === "text" ? i.value : +i.value])));
    $("mCancel").onclick = () => done(null);
  });
}

// ---------- order panel ----------
const volStep = 0.01, volVal = () => Math.round(parseFloat($("vol").value) * 100) / 100;
$("volM").onclick = () => $("vol").value = Math.max(0.01, volVal() - volStep).toFixed(2);
$("volP").onclick = () => $("vol").value = (volVal() + volStep).toFixed(2);
$("mMarket").onclick = () => setMode("market"); $("mPending").onclick = () => setMode("pending");
function setMode(m) { orderMode = m; $("mMarket").classList.toggle("on", m === "market"); $("mPending").classList.toggle("on", m === "pending");
  $("pendingBox").style.display = m === "pending" ? "" : "none"; $("mktBtns").style.display = m === "market" ? "" : "none"; $("placePending").style.display = m === "pending" ? "" : "none"; }
$("pFill").onclick = () => { if (S) $("pPrice").value = f2(S.bid) };
// ---------- Exness-style order form ----------
// Stop loss / take profit are typed in one of four units (each box has its own): asset price, pips (1 pip = 0.10 = $10 per lot), money (USD profit / loss for the volume) or % of equity.
const PIP = 0.1, rnd = x => Math.round(x * 1000) / 1000, fv = id => { const v = $(id).value.trim(); return v === "" ? null : parseFloat(v) };
let pendSide = null, formKind = "regular";
const sideNow = () => pendSide || "buy";
const refFor = side => orderMode === "pending" && parseFloat($("pPrice").value) > 0 ? parseFloat($("pPrice").value) : (side === "buy" ? S.ask : S.bid);
function distOf(v, u) {      // price distance from the entry
  const lots = volVal() || 0.01, eq = (S && S.account) ? S.account.equity : 0;
  if (u === "pips") return v * PIP; if (u === "money") return v / (lots * 100); if (u === "pct") return eq * v / 100 / (lots * 100); return null;
}
function level(id, side, ref) {      // the price level of the SL or TP box, whatever unit it is typed in
  const v = fv(id), u = $(id + "Unit").value; if (v === null) return null; if (u === "price") return rnd(v);
  const d = distOf(v, u), up = (id === "tp") === (side === "buy"); return rnd(up ? ref + d : ref - d);
}
const stops = (side, ref) => ({ sl: level("sl", side, ref), tp: level("tp", side, ref) });
function stopInfo() {      // live line under each box: resulting price | profit or loss in USD | % of equity  (like Exness)
  if (!S || !S.ask || !S.account) return; const side = sideNow(), ref = refFor(side), lots = volVal() || 0.01, eq = S.account.equity;
  for (const id of ["tp", "sl"]) { const el = $(id + "Info"), lv = level(id, side, ref); if (lv === null) { el.textContent = ""; continue }
    const raw = (id === "tp") === (side === "buy") ? lv - ref : ref - lv, usd = (id === "tp" ? 1 : -1) * Math.abs(raw) * lots * 100, bad = raw <= 0;      // raw > 0 = the level is on the correct side of the price
    el.innerHTML = `${f2(lv)} &nbsp;|&nbsp; ${usd >= 0 ? "+" : "−"}${Math.abs(usd).toFixed(2)} USD &nbsp;|&nbsp; ${usd >= 0 ? "+" : "−"}${Math.abs(usd / eq * 100).toFixed(2)} %${bad ? ' <span style="color:#f6465d">· wrong side of the price</span>' : ""}` }
  const lv = S.account.leverage_now, lvTxt = lv >= 1e9 ? "Unlimited" : "1:" + lv, px = side === "buy" ? S.ask : S.bid, need = lots * 100 * px / lv, fee = (S.account.commission_round_turn || 0) * lots / 2;
  $("ordDetails").innerHTML = (detOpen ? `<div><span>Fees</span><b>${fee ? "≈ " + fee.toFixed(2) + " USD" : "0.00 USD"}</b></div>` : "") + `<div><span>Leverage</span><b>${lvTxt}${lv < S.account.leverage ? " (reduced: news)" : ""}</b></div><div><span>Margin</span><b>${need < 0.01 ? need.toExponential(1) : need.toFixed(2)} USD</b></div>` +
    (detOpen ? `<div><span>Pip Value</span><b>${(lots * 100 * PIP).toFixed(3)} USD</b></div><div><span>Volume in units</span><b>${(lots * 100).toFixed(2)} oz</b></div><div><span>Volume in USD</span><b>${(lots * 100 * px).toFixed(2)}</b></div><div><span>Free margin</span><b>${f2(S.account.free_margin)} USD</b></div>` : "");
  if ($("confirmBtn")) $("confirmBtn").textContent = pendSide ? `Confirm ${pendSide === "buy" ? "Buy" : "Sell"} ${(volVal() || 0).toFixed(2)} lots` : "";
}
let detOpen = false; $("detMore").onclick = e => { e.preventDefault(); detOpen = !detOpen; $("detMore").textContent = detOpen ? "Less ▴" : "More ▾"; stopInfo() };
["sl", "tp", "vol", "tpUnit", "slUnit", "pPrice"].forEach(id => { $(id).addEventListener("input", stopInfo); $(id).addEventListener("change", stopInfo) }); setInterval(stopInfo, 500);
["sl", "tp", "vol", "tpUnit", "slUnit"].forEach(id => $(id).addEventListener("change", () => S && syncLines()));
document.querySelectorAll("[data-clr]").forEach(b => b.onclick = () => { $(b.dataset.clr).value = ""; stopInfo() });
document.querySelectorAll("[data-st]").forEach(b => b.onclick = () => {      // the - / + buttons next to the SL and TP boxes
  const id = b.dataset.st, u = $(id + "Unit").value, step = { price: 0.1, pips: 1, money: 1, pct: 0.1 }[u], d = +b.dataset.d; let v = fv(id);
  if (v === null) { if (!S) return; v = u === "price" ? rnd(refFor(sideNow()) + ((id === "tp") === (sideNow() === "buy") ? 1 : -1) * 1) : step; if (u === "price") { $(id).value = v; stopInfo(); return } }
  v = Math.max(0, rnd(v + d * step)); $(id).value = u === "price" ? v.toFixed(2) : String(v); stopInfo() });
// form type: Regular (pick Sell/Buy, then Confirm) / One-click (Sell/Buy trade at once) / Risk calculator (lot size from your risk + SL)
$("formSel").onchange = () => { formKind = $("formSel").value; $("oneClick").checked = formKind === "one"; $("riskBox").style.display = formKind === "risk" ? "" : "none"; cancelPick(); riskCalc() };
function pick(side) {
  if (formKind === "one") return trade(side);
  pendSide = side; $("sellBtn").classList.toggle("sel", side === "sell"); $("buyBtn").classList.toggle("sel", side === "buy"); $("confirmBar").style.display = ""; stopInfo(); riskCalc(); syncLines();
}
function cancelPick() { pendSide = null; $("sellBtn").classList.remove("sel"); $("buyBtn").classList.remove("sel"); $("confirmBar").style.display = "none"; stopInfo(); if (S && S.positions) syncLines() }
$("cancelBtn").onclick = () => { window.aiPick = null; cancelPick() };      // a cancelled Claude idea is not "Claude's" any more
$("confirmBtn").onclick = async () => { const s = pendSide; if (!s) return; riskCalc(); await trade(s); cancelPick() };
function riskCalc() {      // Risk calculator form: volume = risk / (stop-loss distance x 100 oz)
  if (formKind !== "risk" || !S || !S.account) return; const side = sideNow(), ref = refFor(side), sl = level("sl", side, ref);
  const risk$ = $("rcUnit").value === "pct" ? S.account.equity * (parseFloat($("rcRisk").value) || 0) / 100 : (parseFloat($("rcRisk").value) || 0);
  if (sl === null || !(risk$ > 0)) { $("volInfo").textContent = "Risk calculator: enter a Risk and a Stop Loss to get the lot size."; return }
  const dist = Math.abs(ref - sl); if (!dist) return; const lots = Math.max(0.01, Math.floor(risk$ / (dist * 100) * 100) / 100);
  $("vol").value = lots.toFixed(2); $("volInfo").textContent = `Risk calculator: lot size ${lots.toFixed(2)} → loss at the stop ≈ ${(lots * dist * 100).toFixed(2)} USD`;
}
["rcRisk", "rcUnit", "sl", "slUnit"].forEach(id => { $(id).addEventListener("input", riskCalc); $(id).addEventListener("change", riskCalc) });
// decision memory: where the idea came from (a Claude card or you), your reason and the timeframe go with the order
function decisionInfo(side) {
  const sug = window.aiPick && window.aiPick.side === side ? window.aiPick : null, why = ($("why").value || "").trim();
  window.aiPick = null; $("why").value = "";
  return { source: sug ? "claude" : "own", why, tf, suggestion: sug ? sug.text : "" };
}
async function trade(side) {
  if (!started) return flash("Press Start first");
  const lots = volVal(), ref = side === "buy" ? S.ask : S.bid, { sl, tp } = stops(side, ref);
  try { const r = await api("order", { side, lots, type: "market", sl, tp, ...decisionInfo(side) }); flash(r.queued ? `${side.toUpperCase()} ${lots} sent - executing in ~${r.exec_in}s` : `${side.toUpperCase()} ${lots} executed`, true); openKey = ""; tick(); } catch (e) { flash(e.message) }
}
$("sellBtn").onclick = () => pick("sell"); $("buyBtn").onclick = () => pick("buy");
$("placePending").onclick = async () => {
  if (!started) return flash("Press Start first");
  const [side, type] = $("pType").value.split("_"), price = parseFloat($("pPrice").value), { sl, tp } = stops(side, price);
  try { await api("order", { side, lots: volVal(), type, price, sl, tp, ...decisionInfo(side) }); flash("Pending order placed", true); pendKey = ""; tick(); } catch (e) { flash(e.message) }
};
$("closeAll").onclick = async () => { try { await api("close_all", {}); openKey = ""; tick() } catch (e) { flash(e.message) } };

// ---------- bottom tables ----------
document.querySelectorAll(".tabs [data-tab]").forEach(b => b.onclick = () => {
  document.querySelectorAll(".tabs [data-tab]").forEach(x => x.classList.toggle("on", x === b));
  $("tOpen").style.display = b.dataset.tab === "open" ? "" : "none"; $("tPend").style.display = b.dataset.tab === "pend" ? "" : "none"; $("tHist").style.display = b.dataset.tab === "hist" ? "" : "none"; $("newsPane").style.display = b.dataset.tab === "news" ? "" : "none";
});
const cls = v => v >= 0 ? "pos" : "neg", sgn = v => (v >= 0 ? "+" : "") + f2(v);
const inp = (cls_, v) => `<input class="${cls_}" type="number" step="0.01" value="${v ?? ""}" placeholder="none">`;
function renderOpen() {
  const key = S.positions.map(p => p.id).join(","), tb = $("tOpen").tBodies[0]; $("nOpen").textContent = S.positions.length;
  if (key !== openKey) {
    openKey = key;
    tb.innerHTML = S.positions.map(p => `<tr data-id="${p.id}"><td>#${p.id}</td><td>${fmtT(p.open_time)}</td><td class="${p.side}T">${p.side}</td><td>${p.lots.toFixed(2)}</td><td>${f3(p.open_price)}</td>
      <td>${inp("sl", p.sl)}</td><td>${inp("tp", p.tp)}</td><td class="px"></td><td class="sw"></td><td class="pl"></td>
      <td><input class="lots" type="number" step="0.01" min="0.01" placeholder="lots"><button class="cp">Close part</button> <button class="cl">Close</button></td></tr>`).join("");
  }
  for (const tr of tb.rows) { const p = S.positions.find(x => x.id == tr.dataset.id); if (!p) continue;
    tr.querySelector(".px").textContent = f3(p.price); tr.querySelector(".sw").textContent = f2(p.swap || 0); const pl = tr.querySelector(".pl"); pl.textContent = sgn(p.profit); pl.className = "pl " + cls(p.profit);
    for (const f of ["sl", "tp"]) { const i = tr.querySelector("." + f); if (document.activeElement !== i) i.value = p[f] ?? "" } }
}
function renderPend() {
  const key = S.pendings.map(p => p.id).join(","), tb = $("tPend").tBodies[0]; $("nPend").textContent = S.pendings.length;
  if (key !== pendKey) {
    pendKey = key;
    tb.innerHTML = S.pendings.map(o => `<tr data-id="${o.id}"><td>#${o.id}</td><td>${fmtT(o.time)}</td><td class="${o.side}T">${typeName(o.type)}</td><td>${o.lots.toFixed(2)}</td>
      <td>${inp("pr", o.price)}</td><td>${inp("sl", o.sl)}</td><td>${inp("tp", o.tp)}</td><td class="px"></td><td><button class="cx">Cancel</button></td></tr>`).join("");
  }
  for (const tr of tb.rows) { const o = S.pendings.find(x => x.id == tr.dataset.id); if (o) tr.querySelector(".px").textContent = f3(o.side === "buy" ? S.ask : S.bid) }
}
async function renderHist() {
  if (S.closed_count === closedCount) return; closedCount = S.closed_count;
  const rows = await api("closed"); $("tHist").tBodies[0].innerHTML = rows.map(c => `<tr><td>#${c.ticket}</td><td>${fmtT(c.open_time)}</td><td class="${c.side}T">${c.side}</td><td>${c.lots.toFixed(2)}</td><td>${f3(c.open_price)}</td>
    <td>${fmtT(c.close_time)}</td><td>${f3(c.close_price)}</td><td>${c.reason}</td><td>${f2(c.commission)}</td><td class="${cls(c.net)}">${sgn(c.net)}</td></tr>`).join("");
}
$("tOpen").onclick = async e => { const tr = e.target.closest("tr"); if (!tr || !tr.dataset.id) return; const id = tr.dataset.id;
  try { if (e.target.classList.contains("cl")) await api(`position/${id}/close`, {}); else if (e.target.classList.contains("cp")) { const l = parseFloat(tr.querySelector(".lots").value); await api(`position/${id}/close`, { lots: l }) } else return; openKey = ""; tick() } catch (er) { flash(er.message) } };
$("tOpen").onchange = async e => { const tr = e.target.closest("tr"); if (!tr || !(e.target.classList.contains("sl") || e.target.classList.contains("tp"))) return;
  const v = x => tr.querySelector("." + x).value.trim() === "" ? null : parseFloat(tr.querySelector("." + x).value);
  try { await api(`position/${tr.dataset.id}/modify`, { sl: v("sl"), tp: v("tp") }); flash("Order modified", true) } catch (er) { flash(er.message); openKey = "" } };
$("tPend").onclick = async e => { if (!e.target.classList.contains("cx")) return; try { await api(`pending/${e.target.closest("tr").dataset.id}`, undefined, "DELETE"); pendKey = ""; tick() } catch (er) { flash(er.message) } };
$("tPend").onchange = async e => { const tr = e.target.closest("tr"); if (!tr) return; const v = x => tr.querySelector("." + x).value.trim() === "" ? null : parseFloat(tr.querySelector("." + x).value);
  try { await api(`pending/${tr.dataset.id}/modify`, { price: v("pr"), sl: v("sl"), tp: v("tp") }); flash("Pending order modified", true) } catch (er) { flash(er.message); pendKey = "" } };

// ---------- indicators ----------
const COLORS = ["#f0b90b", "#4c8dff", "#e040fb", "#26c6da", "#ff7043", "#9ccc65"];
const DEFS = {
  SMA: { label: "Moving average (SMA)", fields: [{ name: "p", label: "Period", value: 20 }], pane: false },
  EMA: { label: "Moving average (EMA)", fields: [{ name: "p", label: "Period", value: 50 }], pane: false },
  BB: { label: "Bollinger Bands", fields: [{ name: "p", label: "Period", value: 20 }, { name: "m", label: "Deviation", value: 2 }], pane: false },
  RSI: { label: "RSI", fields: [{ name: "p", label: "Period", value: 14 }], pane: true },
  MACD: { label: "MACD", fields: [{ name: "f", label: "Fast", value: 12 }, { name: "s", label: "Slow", value: 26 }, { name: "g", label: "Signal", value: 9 }], pane: true },
  ATR: { label: "ATR", fields: [{ name: "p", label: "Period", value: 14 }], pane: true },
  VOL: { label: "Volume", fields: [], pane: true },
};
let inds = [], indSeq = 0;
$("indMenu").innerHTML = Object.entries(DEFS).map(([k, d]) => `<div data-k="${k}">${d.label}</div>`).join("");
$("indBtn").onclick = e => { e.stopPropagation(); $("indMenu").classList.toggle("show") }; document.addEventListener("click", () => $("indMenu").classList.remove("show"));
$("indMenu").onclick = async e => { const k = e.target.dataset.k; if (!k) return; const d = DEFS[k];
  const v = d.fields.length ? await modalAsk(`<b>${d.label}</b>`, d.fields) : {}; if (v) addInd(k, v) };
function mk(type, opts) { const s = type === "hist" ? chart.addHistogramSeries(opts) : chart.addLineSeries(opts); return s }
function addInd(type, prm) {
  const id = ++indSeq, col = COLORS[(id - 1) % COLORS.length], sc = "ind" + id, base = { priceScaleId: sc, lastValueVisible: false, priceLineVisible: false, lineWidth: 1 };
  const ov = { priceScaleId: "right", lastValueVisible: false, priceLineVisible: false, lineWidth: 1 }, ind = { id, type, prm, sc, series: {} };
  if (type === "SMA" || type === "EMA") ind.series.v = mk("line", { ...ov, color: col });
  if (type === "BB") { ind.series.u = mk("line", { ...ov, color: "#4c8dff" }); ind.series.m = mk("line", { ...ov, color: "#f0b90b", lineStyle: 2 }); ind.series.l = mk("line", { ...ov, color: "#4c8dff" }) }
  if (type === "RSI") { ind.series.v = mk("line", { ...base, color: "#b388ff" }); ind.series.v.createPriceLine({ price: 70, color: "#555", lineWidth: 1, lineStyle: 2 }); ind.series.v.createPriceLine({ price: 30, color: "#555", lineWidth: 1, lineStyle: 2 }) }
  if (type === "MACD") { ind.series.h = mk("hist", { ...base }); ind.series.m = mk("line", { ...base, color: "#4c8dff" }); ind.series.s = mk("line", { ...base, color: "#f0b90b" }) }
  if (type === "ATR") ind.series.v = mk("line", { ...base, color: "#ff7043" });
  if (type === "VOL") ind.series.h = mk("hist", { ...base, color: "#5c6b8a" });
  inds.push(ind); layout(); updateInds(true);
}
function removeInd(id) { const i = inds.findIndex(x => x.id === id); for (const s of Object.values(inds[i].series)) chart.removeSeries(s); inds.splice(i, 1); layout(); legend(); }
function layout() {   // give every sub-pane indicator its own horizontal band under the price chart
  const subs = inds.filter(i => DEFS[i.type].pane), n = subs.length, h = n > 3 ? 0.12 : 0.16;
  chart.priceScale("right").applyOptions({ scaleMargins: { top: 0.05, bottom: n ? n * h + 0.03 : 0.05 } });
  subs.forEach((ind, i) => chart.priceScale(ind.sc).applyOptions({ scaleMargins: { top: 1 - (n - i) * h + 0.01, bottom: (n - i - 1) * h + 0.005 }, borderVisible: false }));
}
function pts(arr, c) { const o = []; for (let i = 0; i < arr.length; i++) if (arr[i] !== null && isFinite(arr[i])) o.push({ time: sh(c[i].time), value: arr[i] }); return o }
let indLen = 0;
function updateInds(full) {
  if (!data.length || !inds.length) { legend(); return }
  if (data.length !== indLen) full = true;     // a new candle appeared: rebuild (the chart only lets us update the newest point)
  indLen = data.length;
  const cl = data.map(c => c.close);
  for (const ind of inds) {
    const S_ = ind.series, p = ind.prm; let sets = {}, last = "";
    if (ind.type === "SMA") sets.v = IND.sma(cl, p.p); if (ind.type === "EMA") sets.v = IND.ema(cl, p.p);
    if (ind.type === "BB") { const b = IND.bb(cl, p.p, p.m); sets = { u: b.up, m: b.mid, l: b.lo } }
    if (ind.type === "RSI") sets.v = IND.rsi(cl, p.p); if (ind.type === "ATR") sets.v = IND.atr(data, p.p);
    if (ind.type === "MACD") { const m = IND.macd(cl, p.f, p.s, p.g); sets = { m: m.macd, s: m.signal }; ind.hist = m.hist }
    for (const k in sets) { const arr = pts(sets[k], data); if (full) S_[k].setData(arr); else for (const q of arr.slice(-1)) S_[k].update(q); const l = sets[k][sets[k].length - 1]; if (l !== null) last += " " + (+l).toFixed(2) }
    if (ind.type === "MACD" || ind.type === "VOL") {
      const vals = ind.type === "MACD" ? ind.hist : data.map(c => c.volume), arr = [];
      vals.forEach((v, i) => { if (v !== null) arr.push({ time: sh(data[i].time), value: v, color: ind.type === "VOL" ? (data[i].close >= data[i].open ? "#26a69a88" : "#ef535088") : (v >= 0 ? "#26a69a88" : "#ef535088") }) });
      if (full) S_.h.setData(arr); else for (const q of arr.slice(-1)) S_.h.update(q);
      const l = vals[vals.length - 1]; if (l !== null) last += " " + (+l).toFixed(2);
    }
    ind.last = last;
  }
  legend();
}
function legend() {
  $("legend").innerHTML = inds.map(i => `<span class="it" data-id="${i.id}" title="click to remove">${i.type}(${Object.values(i.prm).join(",")})${i.last || ""} ✕</span>`).join("");
  $("legend").querySelectorAll(".it").forEach(e => e.onclick = () => removeInd(+e.dataset.id));
}

// ---------- shared drawing helpers (the drawing tools themselves live in draw.js, news icons in news.js) ----------
let drawings = JSON.parse(localStorage.getItem(DRAW_KEY) || "[]"), cur = null;
const octx = $("overlay").getContext("2d");
let saveTimer = 0;
const save = () => { localStorage.setItem(DRAW_KEY, JSON.stringify(drawings)); clearTimeout(saveTimer); saveTimer = setTimeout(() => fetch("/api/drawings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ drawings }) }).catch(() => { }), 400) };
// drawings are also kept on disk by the server; if this browser has none (new browser, other port, cleared cache) load them from there
fetch("/api/drawings").then(r => r.json()).then(r => { if (r.drawings && (!drawings.length || !localStorage.getItem(DRAW_KEY))) { drawings = r.drawings; localStorage.setItem(DRAW_KEY, JSON.stringify(drawings)); if (typeof hist !== "undefined") { hist = [JSON.stringify(drawings)]; hi = 0 } } else if (!r.drawings && drawings.length) save() }).catch(() => { });
const X = t => tToX(t), Y = p => series.priceToCoordinate(p);
function loop() { const r = devicePixelRatio || 1; octx.setTransform(r, 0, 0, r, 0, 0); octx.clearRect(0, 0, $("overlay").clientWidth, $("overlay").clientHeight);
  try { if (typeof drawNewsIcons === "function") drawNewsIcons(); if (typeof drawAll === "function") drawAll() } catch (e) { console.error(e) } requestAnimationFrame(loop) }
requestAnimationFrame(loop);

// ---------- replay controls ----------
let dtEdited = false;              // true after you change the date box yourself; it follows the clock again after Start / Go live / Esc
$("dt").addEventListener("input", () => { dtEdited = true; $("dt").classList.add("edited"); $("dt").title = "Your new start date. Press Start replay to jump there (Esc = follow the clock again)." });
$("dt").addEventListener("keydown", e => { if (e.key === "Escape") { dtFollow(); $("dt").blur() } });
function dtFollow() { dtEdited = false; $("dt").classList.remove("edited"); $("dt").title = "Follows the chart clock. Change it and press Start replay to begin at another date." }
dtFollow();
$("startBtn").onclick = async () => {
  try { const s = await api("start", { time: $("dt").value.replace("T", " "), zone }); started = true; S = s; closedCount = -1; openKey = pendKey = ""; lastLog = 0; dtFollow();
    $("msg").textContent = "Replaying. No future data is ever sent to this page."; await reload(); chart.timeScale().scrollToRealTime(); render() } catch (e) { $("msg").textContent = e.message } };
const afterStart = async (s, msg) => { dtFollow(); started = true; S = s; closedCount = -1; openKey = pendKey = ""; lastLog = 0; lastNewsSeq = -1; $("msg").textContent = msg; await reload(); chart.timeScale().scrollToRealTime(); render() };
$("liveBtn").onclick = async () => { try { await afterStart(await api("live/start", {}), "LIVE: real-time prices from your MT5 demo terminal. Trades are paper trades."); shotTried.clear() } catch (e) { $("msg").textContent = e.message; flash(e.message) } };
$("acctReset").onclick = async () => { const v = await modalAsk("<b>Reset account</b><br>This deletes your balance history and starts again with the balance below.", [{ name: "b", label: "New balance", value: 1000 }]); if (!v) return;
  try { S = await api("account/reset", { balance: v.b }); closedCount = -1; openKey = pendKey = ""; jrnlKey = ""; flash("Account reset", true) } catch (e) { flash(e.message) } };
$("gotoBtn").onclick = async () => {
  try {
    if (!started) return flash("Press Start first");
    const v = $("dt").value; if (!v) return;
    const now = fmtT(S.now).slice(0, 16).replace(" ", "T");
    if (v < now && ((S.positions || []).length + (S.pendings || []).length) && !await modalAsk("Going back removes any open trade / order that you opened <b>after</b> that moment. Continue?")) return;
    await api("goto", { time: v.replace("T", " "), zone }); dtFollow(); openKey = pendKey = ""; closedCount = -1; await reload(); await tick(); flash("Moved to " + v.replace("T", " "), true);
  } catch (e) { flash(e.message) }
};
$("pause").onclick = () => api(S && S.running ? "pause" : "resume", {}).catch(e => $("msg").textContent = e.message);
document.querySelectorAll("[data-j]").forEach(b => b.onclick = async () => { try { await api("jump", { seconds: +b.dataset.j }); await reload() } catch (e) { $("msg").textContent = e.message } });
document.querySelectorAll("[data-b]").forEach(b => b.onclick = () => goBack(+b.dataset.b));
$("backCustom").onclick = async () => { const v = await modalAsk("<b>Go back in time</b><br>Type how many minutes (1, 2, 90, 1440 = one day).", [{ label: "Minutes", name: "m", value: 5 }]); if (v && v.m > 0) goBack(v.m * 60) };
async function goBack(sec) {
  try {
    if (!started) return flash("Press Start first");
    const target = S.now - sec, gone = (S.positions || []).filter(p => p.open_time > target).length + (S.pendings || []).filter(o => o.time > target).length;
    if (gone && !await modalAsk(`Going back removes <b>${gone}</b> trade(s) / order(s) that you opened after that moment. Continue?`)) return;
    await api("rewind", { seconds: sec }); openKey = pendKey = ""; await reload(); await tick(); flash(`Went back ${sec >= 3600 ? (sec / 3600).toFixed(1) + " h" : Math.round(sec / 60) + " min"}`, true);
  } catch (e) { flash(e.message); modalAsk("<b>Can't go back</b><br>" + e.message) }
}
$("news").onclick = async () => { try { await api("jump_news", {}); await reload() } catch (e) { $("msg").textContent = e.message } };
for (const s of [1, 2, 5, 10, 30, 60]) { const b = document.createElement("button"); b.textContent = s + "x"; b.dataset.s = s; b.onclick = () => api("speed", { speed: s }).catch(() => 0); $("spd").append(b) }
for (const t of ["M1", "M5", "M15", "M30", "H1", "H4", "D1"]) { const b = document.createElement("button"); b.textContent = { M1: "1m", M5: "5m", M15: "15m", M30: "30m", H1: "1h", H4: "4h", D1: "1d" }[t]; b.title = t; b.className = t === tf ? "on" : "";
  b.onclick = async () => { tf = t; document.querySelectorAll("#tfs button").forEach(x => x.classList.toggle("on", x === b)); if (started) await reload() }; $("tfs").append(b) }
api("meta").then(m => { for (const z of m.zones) { const o = document.createElement("option"); o.textContent = z; $("zone").append(o) } $("zone").value = zone });
$("zone").onchange = async () => { zone = $("zone").value; if (started) { await reload(); openKey = pendKey = ""; closedCount = -1 } };

// ---------- main refresh loop ----------
function render() {
  const a = S.account;
  $("clock").textContent = `${fmtT(S.now)} ${zone.split(" ")[0]}` + (S.running ? "" : " (paused)") + (S.market_open ? "" : " (quiet)");
  // the date/time box follows the chart clock (display time zone) - unless you are typing a new start date into it
  if (!dtEdited && document.activeElement !== $("dt")) { const v = fmtT(S.now).slice(0, 16).replace(" ", "T"); if ($("dt").value !== v) $("dt").value = v }
  $("pause").textContent = S.running ? "⏸ Pause" : "▶ Resume";
  document.querySelectorAll("#spd button").forEach(b => b.classList.toggle("on", +b.dataset.s === S.speed));
  bidLine.applyOptions({ price: S.bid }); askLine.applyOptions({ price: S.ask });
  $("sellPx").textContent = f2(S.bid); $("buyPx").textContent = f2(S.ask); $("sprMid").textContent = Math.round(S.spread / POINT);
  $("iBid").textContent = f2(S.bid); $("iAsk").textContent = f2(S.ask); $("iSpr").textContent = `Spread ${Math.round(S.spread / POINT)} pts`;
  const lots = volVal() || 0;
  $("aBal").textContent = f2(a.balance); $("aEq").textContent = f2(a.equity); $("aMar").textContent = f2(a.margin); $("aFree").textContent = f2(a.free_margin);
  $("aLvl").textContent = a.margin_level === null ? "-" : f2(a.margin_level) + "%"; const fl = $("aFl"); fl.textContent = sgn(a.floating); fl.className = cls(a.floating);
  $("account").className = a.margin_call ? "mc" : "";
  { updateOhlc();
    $("hSell").textContent = "Sell " + f3(S.bid); $("hBuy").textContent = "Buy " + f3(S.ask); $("hSpr").textContent = f2(S.spread); $("fClock").textContent = `${fmtT(S.now).slice(11)} ${zone.split(" ")[0]}` }
  renderTop(a); document.body.classList.toggle("live", S.mode === "live"); $("liveTag").style.display = S.mode === "live" ? "" : "none";
  renderOpen(); renderPend(); renderHist(); syncLines(); newsTick();
  const fresh = S.log.filter(l => l.time > lastLog); if (fresh.length) { lastLog = Math.max(...S.log.map(l => l.time)); const important = fresh.filter(l => /Closed|STOP|cancel|Opened/.test(l.text)).pop(); if (important) $("msg").textContent = important.text }
  if (S.events && S.events.length) $("msg").textContent = S.events.join(" | "); if (S.finished) $("msg").textContent = "End of data reached.";
}
function renderTop(a) { if (!a) return; $("tBal").textContent = f2(a.balance); $("tEq").textContent = f2(a.equity); $("tEq").className = a.equity >= a.balance ? "pos" : "neg" }
let viewDone = false;
async function tick() {
  if (!started && !busy) { busy = true;                       // not started on this page: show the saved account, and pick up a session the server restored
    try { const s = await api("state"); if (s.started) { await afterStart(s, s.mode === "live" ? "Resumed your LIVE session." : "Resumed your last session (paused/continuing).") } else { S = s; renderTop(s.account) }
      if (!viewDone) { viewDone = true; await restoreView() } } catch (e) { } finally { busy = false } return }
  if (!started || busy) return; busy = true;
  try {
    S = await api("state"); const c = await api(`candles?tf=${tf}&count=3`);
    if (c.length && data.length && c[0].time > lastT) await reload();
    else for (const x of c) if (x.time >= lastT) { series.update(shift(x)); lastT = x.time; const i = data.findIndex(d => d.time === x.time); if (i < 0) data.push(x); else data[i] = x }
    updateInds(false); render();
  } catch (e) { $("msg").textContent = e.message } finally { busy = false }
}
setInterval(tick, 300);

// ---------- demo account settings dialog ----------
let setInfo = null;
const opt = (list, cur, lab) => list.map(v => `<option value="${v}" ${String(v) === String(cur) ? "selected" : ""}>${lab ? lab(v) : v}</option>`).join("");
async function openSettings() {
  setInfo = await api("settings"); const s = setInfo.settings; $("setMsg").textContent = "";
  $("setForm").innerHTML = `
   <div class="row"><label>Starting balance</label><select id="sBalPre">${opt([100, 1000, 10000, "custom"], [100, 1000, 10000].includes(s.balance) ? s.balance : "custom")}</select><input id="sBal" type="number" min="1" value="${s.balance}"></div>
   <div class="hint">Changing the balance starts a fresh account (open trades are dropped).</div>
   <div class="row"><label>Account type</label><select id="sType">${opt(Object.keys(setInfo.types), s.account_type)}</select></div><div class="hint" id="sTypeInfo"></div>
   <div class="row"><label>Leverage</label><select id="sLev">${opt(setInfo.leverage_options, s.leverage, v => v === "unlimited" ? "Unlimited" : "1:" + v)}</select></div>
   <div class="row"><label>Spread</label><select id="sSpr">${opt(["variable", "fixed"], s.spread_mode)}</select><input id="sFix" type="number" step="0.01" min="0" placeholder="fixed $ (blank = type default)" value="${s.fixed_spread ?? ""}"></div>
   <div class="hint">Variable widens at news, rollover (NY 17:00), weekend open and thin hours. Fixed is constant.</div>
   <div class="row"><label>Slippage</label><select id="sSlip">${opt(setInfo.slippage_options, s.slippage)}</select></div>
   <div class="row"><label>Execution delay</label><select id="sDel">${opt(setInfo.delay_options, s.delay)}</select></div>
   <div class="row"><label>News rules</label><label style="width:auto"><input type="checkbox" id="sNews" ${s.news_rules ? "checked" : ""} style="flex:none"> wider spread, lower leverage, more slippage around news</label></div>
   <div class="row"><label>Swap (overnight)</label><label style="width:auto"><input type="checkbox" id="sSwap" ${s.swap ? "checked" : ""} style="flex:none"> charge swap at NY 17:00</label></div>`;
  const upd = () => { const t = setInfo.types[$("sType").value], c = setInfo.contract;
    $("sTypeInfo").textContent = `${t.description} Typical spread $${t.typical_spread.toFixed(2)}, commission $${(t.commission_per_lot_per_side * 2).toFixed(2)} per lot round turn.`;
    $("setInfo").innerHTML = `<b>${c.symbol} contract rules</b> (edit in config/account.json): 1 lot = ${c.contract_size} oz · min ${c.min_lot} · step ${c.lot_step} · max ${c.max_lot} lots · 1 point = ${c.point} = $${c.point_value_per_lot} per lot · margin = lots × ${c.contract_size} × price ÷ leverage · margin call ${c.margin_call_level}% · stop-out ${c.stop_out_level}% · swap long ${c.swap_long_points} / short ${c.swap_short_points} points per lot per night (×3 Wednesday).<br>All broker rules are approximations of Exness, not exact.` };
  $("sType").onchange = upd; upd();
  $("sBalPre").onchange = () => { if ($("sBalPre").value !== "custom") $("sBal").value = $("sBalPre").value };
  $("setModal").style.display = "flex";
}
$("acctBtn").onclick = openSettings; $("setCancel").onclick = () => $("setModal").style.display = "none";
$("setApply").onclick = async () => {
  const lev = $("sLev").value, fx = $("sFix").value.trim();
  const body = { balance: +$("sBal").value, account_type: $("sType").value, leverage: lev === "unlimited" ? lev : +lev, spread_mode: $("sSpr").value,
    fixed_spread: fx === "" ? null : +fx, slippage: $("sSlip").value, delay: $("sDel").value, swap: $("sSwap").checked, news_rules: $("sNews").checked };
  try { await api("settings", { settings: body, reset: false }); $("setMsg").textContent = "Applied"; $("setMsg").className = "msg ok";
    openKey = pendKey = ""; closedCount = -1; await refreshAcctInfo(); setTimeout(() => $("setModal").style.display = "none", 500) }
  catch (e) { $("setMsg").textContent = e.message; $("setMsg").className = "msg err" }
};
async function refreshAcctInfo() { const d = await api("settings"), s = d.settings;
  $("acctInfo").textContent = `${s.account_type} · ${d.leverage_label} · ${s.spread_mode} spread · slippage ${s.slippage}`; }
refreshAcctInfo();

// ---------- news: chart markers, tooltip, News tab, CSV import ----------
let news = { released: [], upcoming: [] }, lastNewsSeq = -1, newsTimer = 0;
const IMPC = { high: "#f6465d", medium: "#f0b90b", low: "#6b7280" };
async function loadNews() { try { news = await api("news"); renderNews(); renderSideNews() } catch (e) { } }
function renderNews() {
  const rows = [...news.upcoming.map(e => ({ ...e, up: true })), ...news.released.slice().reverse().slice(0, 80)];
  $("tNews").tBodies[0].innerHTML = rows.map(e => `<tr class="${e.up ? "upc" : ""}"><td>${fmtT(e.t)}${e.up ? " (upcoming)" : ""}</td><td class="imp-${e.impact}">${e.impact}</td><td>${e.event}</td><td>${e.forecast || ""}</td><td>${e.previous || ""}</td><td>${e.actual || ""}</td><td class="small">${e.source || ""}</td></tr>`).join("");
}
$("newsImport").onclick = () => $("newsFile").click();
$("newsFile").onchange = async () => {
  const f = $("newsFile").files[0]; if (!f) return; $("newsFile").value = "";
  try { const r = await api("news/import", { csv: await f.text() }); $("newsInfo").textContent = `Imported ${r.imported} rows. ` + (r.warnings.length ? "Warnings: " + r.warnings.slice(0, 3).join("; ") : "No problems."); await loadNews() }
  catch (e) { $("newsInfo").textContent = "Import failed: " + e.message }
};
$("newsTpl").onclick = async () => { const t = await fetch("/api/news/template").then(r => r.text()); const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([t], { type: "text/csv" })); a.download = "news_template.csv"; a.click() };
function newsTick() {   // called every render: refresh the list when an event is released, and show a countdown
  if (S.news_seq !== lastNewsSeq) { const first = lastNewsSeq < 0; lastNewsSeq = S.news_seq; loadNews().then(() => { const l = news.released[news.released.length - 1];
    if (!first && l && S.now - l.t < 120) $("msg").textContent = `NEWS: ${l.event}${l.actual ? " actual " + l.actual : ""}${l.previous ? " (prev " + l.previous + ")" : ""}` }) }
  const n = S.next_news; if (!n) { $("newsNext").textContent = ""; return } const d = n.t - S.now, mm = Math.floor(d / 60), hh = Math.floor(mm / 60);
  $("newsNext").innerHTML = `Next: <span class="imp-${n.impact}">${n.event}</span> in ${hh ? hh + "h " : ""}${mm % 60}m`;
}

// ---------- chart header / footer: quick Sell-Buy, screenshot, full screen, visible ranges ----------
$("hSell").onclick = () => trade("sell"); $("hBuy").onclick = () => trade("buy");
// Full screen = only the chart column. Uses the browser's real fullscreen; if the browser refuses, falls back to a page-covering overlay.
function setFS(on) { (on ? $("center") : document.body).appendChild($("modal")); document.body.classList.toggle("fs", on); $("hFull").classList.toggle("on", on); setTimeout(() => window.dispatchEvent(new Event("resize")), 100) }
$("hFull").onclick = async () => {
  if (document.fullscreenElement || document.body.classList.contains("fs")) { if (document.fullscreenElement) await document.exitFullscreen().catch(() => { }); return setFS(false) }
  setFS(true); try { await $("center").requestFullscreen() } catch (e) { }
};
document.addEventListener("fullscreenchange", () => { if (!document.fullscreenElement) setFS(false) });
document.addEventListener("keydown", e => { if (e.key === "Escape" && document.body.classList.contains("fs") && !document.fullscreenElement) setFS(false) });
$("hShot").onclick = () => { const s = chart.takeScreenshot(), c = document.createElement("canvas"); c.width = s.width; c.height = s.height; const x = c.getContext("2d"); x.drawImage(s, 0, 0); x.drawImage($("overlay"), 0, 0, s.width, s.height);
  c.toBlob(b => { const a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = "goldsim_chart.png"; a.click() }) };
for (const [lab, secs] of [["5y", 157680000], ["1y", 31536000], ["6m", 15768000], ["3m", 7884000], ["1m", 2592000], ["5d", 432000], ["1d", 86400]]) { const b = document.createElement("button"); b.textContent = lab;
  b.onclick = () => { if (!data.length) return; const n = data.length, k = Math.max(5, Math.round(secs / PER[tf] * (tf === "M1" || tf === "M5" || tf === "M15" || tf === "M30" || tf === "H1" || tf === "H4" ? 0.7 : 1)));
    chart.timeScale().setVisibleLogicalRange({ from: Math.max(-2, n - 1 - k), to: n + 8 }) }; $("ranges").append(b) }

// ---- candle info header: hover shows that candle's O/H/L/C, a click pins it (click again or Esc to unpin) - like the Exness chart
let hoverT = null, pinT = null;
function updateOhlc() {
  const last = data[data.length - 1], tt = pinT !== null ? pinT : hoverT; let L = tt !== null ? data.find(k => sh(k.time) === tt) : null; const isLast = !L; if (!L) L = last; if (!L) return;
  const ch = L.close - L.open, up = ch >= 0, col = up ? "#4c8dff" : "#ff6b70", TL = { M1: "1", M5: "5", M15: "15", M30: "30", H1: "60", H4: "240", D1: "1D" }[tf], rng = L.high - L.low;
  $("ohlc").innerHTML = `<b>Gold vs US Dollar</b> · ${TL}${isLast ? "" : ` · <span class="small">${fmtT(L.time)} ${zone.split(" ")[0]}${pinT !== null ? " 📌" : ""}</span>`} · <span style="color:${col}">O<b>${f3(L.open)}</b> H<b>${f3(L.high)}</b> L<b>${f3(L.low)}</b> C<b>${f3(L.close)}</b> ${ch >= 0 ? "+" : ""}${f3(ch)} (${(ch / L.open * 100).toFixed(2)}%)${isLast ? "" : ` · Range ${f3(rng)} · Vol ${L.volume ?? L.tick_volume ?? "-"}`}</span>`;
}
chart.subscribeCrosshairMove(p => { hoverT = p && p.time ? p.time : null; updateOhlc() });
chart.subscribeClick(p => { if (!p || !p.time) return; pinT = pinT === p.time ? null : p.time; updateOhlc() });
document.addEventListener("keydown", e => { if (e.key === "Escape" && pinT !== null) { pinT = null; updateOhlc() } });

// ---- side panel: upcoming news (name / time / impact only - never the result)
let snFilter = "all"; const KEYRE = /FOMC|Fed|Non-?Farm|Payroll|NFP|CPI|PCE|GDP|Interest|Powell|Unemployment|Retail Sales|ISM/i;
document.querySelectorAll("#snFilter button").forEach(b => b.onclick = () => { snFilter = b.dataset.f; document.querySelectorAll("#snFilter button").forEach(x => x.classList.toggle("on", x === b)); renderSideNews() });
function renderSideNews() {
  const el = $("sideNews"); if (!el || !news.upcoming) return; const now = (S && S.now) || news.now || 0;
  const rows = news.upcoming.filter(e => snFilter === "all" || (snFilter === "high" ? e.impact === "high" : KEYRE.test(e.event))).slice(0, 40);
  el.innerHTML = rows.length ? rows.map(e => { const d = e.t - now, cd = d < 3600 ? Math.max(0, Math.round(d / 60)) + "m" : d < 86400 ? Math.floor(d / 3600) + "h " + Math.round(d % 3600 / 60) + "m" : Math.floor(d / 86400) + "d " + Math.round(d % 86400 / 3600) + "h";
    return `<div class="sn ${e.impact}"><span class="nb" style="color:${NIMP[e.impact]}">${"▮".repeat(NBARS[e.impact] || 1)}</span><div><b>${e.event}</b><div class="small">${fmtT(e.t).slice(5, 16)} · in ${cd}</div></div></div>` }).join("") : '<div class="small">No upcoming events in this filter.</div>';
}
setInterval(renderSideNews, 3000);


// ---- resizable order panel: drag the thin bar on its left edge (double-click = reset); the width is remembered
{ const R = $("right"), g = document.createElement("div"); g.id = "rgrip"; g.title = "Drag to resize the order panel (double-click to reset)"; R.prepend(g);
  const setW = w => { w = Math.max(200, Math.min(w, innerWidth * 0.75)); R.style.width = w + "px"; try { localStorage.gsRightW = w } catch (e) {} };
  if (localStorage.gsRightW) setW(+localStorage.gsRightW);
  g.onmousedown = e => { e.preventDefault(); g.classList.add("on"); const mv = ev => setW(innerWidth - ev.clientX), up = () => { g.classList.remove("on"); removeEventListener("mousemove", mv); removeEventListener("mouseup", up); if (typeof chart !== "undefined") chart.resize && 0; dispatchEvent(new Event("resize")) };
    addEventListener("mousemove", mv); addEventListener("mouseup", up) };
  g.ondblclick = () => { setW(250); dispatchEvent(new Event("resize")) };
}

// ---- all panels resizable: left panel (drag its right edge), bottom panel (drag its top edge); double-click a bar to reset; sizes are remembered
function grip(el, id, axis, dflt, min, maxf, calc) {
  const g = document.createElement("div"); g.id = id; g.title = "Drag to resize (double-click to reset)"; el.prepend(g);
  const key = "gs_" + id, set = v => { v = Math.max(min, Math.min(v, maxf())); el.style[axis] = v + "px"; try { localStorage[key] = v } catch (e) {} dispatchEvent(new Event("resize")) };
  if (localStorage[key]) set(+localStorage[key]);
  g.onmousedown = e => { e.preventDefault(); g.classList.add("on"); const mv = ev => set(calc(ev)), up = () => { g.classList.remove("on"); removeEventListener("mousemove", mv); removeEventListener("mouseup", up) }; addEventListener("mousemove", mv); addEventListener("mouseup", up) };
  g.ondblclick = () => { set(dflt) };
}
grip($("left"), "lgrip", "width", 170, 120, () => innerWidth * 0.5, ev => ev.clientX);
grip($("bottom"), "bgrip", "height", 300, 60, () => innerHeight * 0.8, ev => innerHeight - ev.clientY);

// ---- full-screen control strip: go back / forward, pause, speed, and the money (balance, equity, open P/L)
{ const bar = document.createElement("div"); bar.id = "fsbar";
  bar.innerHTML = [["−1m", '[data-b="60"]'], ["−2m", '[data-b="120"]'], ["−…", "#backCustom"], ["pause", "#pause"], ["+1m", '[data-j="60"]'], ["+5m", '[data-j="300"]'], ["+1h", '[data-j="3600"]'], ["Next news", "#news"]]
    .map(([t, q]) => `<button data-q='${q}'>${t}</button>`).join("") + `<select id="fsSpd">${[1, 2, 5, 10, 30, 60].map(x => `<option value="${x}">${x}x</option>`).join("")}</select><span class="grow"></span><span id="fsMsg"></span><span id="fsAcct"></span>`;
  $("chartbar").after(bar);
  bar.onclick = e => { const q = e.target.dataset.q; if (q) document.querySelector(q).click() };
  $("fsSpd").onchange = () => api("speed", { speed: +$("fsSpd").value }).catch(() => 0);
  setInterval(() => {
    if (!document.body.classList.contains("fs") || !S || !S.account) return; const a = S.account, pl = a.floating || 0;
    bar.querySelector('[data-q="#pause"]').textContent = S.running ? "⏸ Pause" : "▶ Resume";
    if (document.activeElement !== $("fsSpd") && S.speed) $("fsSpd").value = S.speed;
    $("fsMsg").textContent = $("orderMsg").textContent; $("fsMsg").className = $("orderMsg").className;
    $("fsAcct").innerHTML = `${S.now ? fmtT(S.now) : ""} &nbsp; Balance <b>${f2(a.balance)}</b> &nbsp; Equity <b>${f2(a.equity)}</b> &nbsp; Open P/L <b class="${pl > 0 ? "up" : pl < 0 ? "dn" : ""}">${pl > 0 ? "+" : ""}${f2(pl)}</b> &nbsp; Trades <b>${(S.positions || []).length}</b>`;
  }, 300);
}
