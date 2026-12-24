// GoldSim Phase 6 front-end: trade journal, statistics, sessions, entry screenshots and hotkeys.
// Loaded after terminal.js and uses its globals (S, api, zone, fmtT, f2, f3, sgn, cls, drawings, chart ...).
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const showPane = tab => { $("jrnlPane").style.display = tab === "jrnl" ? "" : "none"; $("statsPane").style.display = tab === "stats" ? "" : "none"; $("balPane").style.display = tab === "bal" ? "" : "none"; jrnlKey = ""; if (tab === "stats") loadStats(); if (tab === "bal") loadBal() };
document.querySelectorAll(".tabs [data-tab]").forEach(b => b.addEventListener("click", () => showPane(b.dataset.tab)));
const tabOn = t => document.querySelector(`.tabs [data-tab="${t}"]`).classList.contains("on");

// ---------- automatic chart screenshot when a position opens ----------
const shotTried = new Set();
let shotsReady = false;
function chartShot() {
  const src = chart.takeScreenshot(), ov = $("overlay"), w = Math.min(1000, src.width), h = Math.round(src.height * w / src.width);
  const c = document.createElement("canvas"); c.width = w; c.height = h; const x = c.getContext("2d");
  x.drawImage(src, 0, 0, w, h); x.drawImage(ov, 0, 0, w, h);                       // candles + your drawings + news lines
  x.fillStyle = "#ffffffcc"; x.font = "12px Segoe UI"; x.fillText(`${fmtT(S.now)} ${zone.split(" ")[0]}   bid ${f3(S.bid)}  ask ${f3(S.ask)}   ${tf}`, 8, h - 8);
  return c.toDataURL("image/jpeg", 0.8);
}
setInterval(async () => {
  if (!started || !S || !S.positions) return;
  if (shotsReady !== true) { if (!shotsReady) { shotsReady = "loading"; await resetShots(); shotsReady = true } return }
  const fresh = S.positions.filter(p => !shotTried.has(p.id)); if (!fresh.length) return;
  fresh.forEach(p => shotTried.add(p.id));
  try { const d = chartShot(); for (const p of fresh) await api(`journal/${p.id}/shot`, { data: d }); jrnlKey = "" } catch (e) { console.warn("screenshot failed", e) }
}, 400);
async function resetShots() { shotTried.clear(); try { (await api("journal")).forEach(r => { if (r.shot) shotTried.add(r.ticket) }) } catch (e) { } }
$("startBtn").addEventListener("click", () => setTimeout(() => { shotTried.clear(); jrnlKey = "" }, 50));
$("liveBtn").addEventListener("click", () => setTimeout(() => { shotTried.clear(); jrnlKey = "" }, 50));

// ---------- journal table ----------
let jrnlKey = "";
async function renderJournal() {
  if (!started || !S || !tabOn("jrnl")) return;
  const key = S.closed_count + ":" + S.positions.map(p => p.id).join(",") + ":" + jrnlKey; if (key === renderJournal.last) return; renderJournal.last = key;
  if ($("jrnlPane").contains(document.activeElement) && document.activeElement.tagName === "INPUT") return;
  const rows = await api("journal"), tb = $("tJrnl").tBodies[0];
  tb.innerHTML = rows.map(r => `<tr data-id="${r.ticket}"><td>#${r.ticket}</td><td>${fmtT(r.open_time)}</td><td class="${r.side}T">${r.side}</td><td>${r.lots.toFixed(2)}</td><td>${f3(r.open_price)}</td>
    <td>${r.sl0 ?? "-"}</td><td>${r.tp0 ?? "-"}</td><td>${r.close_price == null ? "open" : f3(r.close_price)}</td><td>${r.reason || ""}</td>
    <td class="${r.net == null ? "" : cls(r.net)}">${r.net == null ? "-" : sgn(r.net)}</td><td>${r.r == null ? "-" : r.r.toFixed(2) + "R"}</td>
    <td><input class="note" maxlength="500" value="${esc(r.note)}" placeholder="why did I take this trade?"></td><td>${r.shot ? '<button class="vs">📷 view</button>' : ""}</td></tr>`).join("");
}
$("tJrnl").onchange = async e => { if (!e.target.classList.contains("note")) return; const id = e.target.closest("tr").dataset.id;
  try { await api(`journal/${id}/note`, { text: e.target.value }); flash("Note saved", true) } catch (er) { flash(er.message) } };
$("tJrnl").onclick = e => { if (!e.target.classList.contains("vs")) return; const id = e.target.closest("tr").dataset.id;
  $("shotImg").src = `/api/journal/${id}/shot?ws=${WS}&` + Date.now(); $("shotView").style.display = "flex" };
$("shotView").onclick = () => $("shotView").style.display = "none";
$("jrnlCsv").onclick = () => { location.href = "/api/journal.csv?ws=" + WS };
setInterval(renderJournal, 600);

// ---------- statistics ----------
const money = v => v == null ? "-" : (v < 0 ? "-" : "") + Math.abs(v).toFixed(2);
async function loadStats() {
  
  let s; try { s = await api("stats?zone=" + encodeURIComponent(zone) + "&scope=" + $("statScope").value) } catch (e) { $("statsCards").textContent = e.message; return }
  const card = (k, v, c) => `<div class="sc"><small>${k}</small><b class="${c || ""}">${v}</b></div>`, pf = s.profit_factor;
  $("statsCards").innerHTML = card("Trades", s.trades) + card("Win rate", s.win_rate == null ? "-" : s.win_rate + "%") + card("Net profit", s.trades ? sgn(s.net_profit) : "-", s.trades ? cls(s.net_profit) : "")
    + card("Profit factor", pf == null ? "-" : pf) + card("Avg win", money(s.avg_win), "pos") + card("Avg loss", money(s.avg_loss), "neg") + card("Reward : risk", s.risk_reward ?? "-")
    + card("Expectancy / trade", s.trades ? sgn(s.expectancy) : "-") + card("Avg R (trades with SL)", s.avg_r == null ? "-" : s.avg_r + "R") + card("Max drawdown", money(s.max_drawdown) + (s.max_drawdown_pct ? ` (${s.max_drawdown_pct}%)` : ""), "neg")
    + card("Best / worst", s.trades ? `${sgn(s.largest_win)} / ${sgn(s.largest_loss)}` : "-") + card("Win / loss streak", s.trades ? `${s.max_consec_wins} / ${s.max_consec_losses}` : "-") + card("Avg hold", s.trades ? s.avg_hold_minutes + " min" : "-");
  drawEquity(s.equity_curve, s.start_balance); drawBars("barHour", s.by_hour, b => String(b.key).padStart(2, "0")); drawBars("barDay", s.by_weekday, b => b.name.slice(0, 3));
}
function setup(cv) { const r = devicePixelRatio || 1, w = cv.clientWidth, h = cv.clientHeight; cv.width = w * r; cv.height = h * r; const x = cv.getContext("2d"); x.setTransform(r, 0, 0, r, 0, 0); x.clearRect(0, 0, w, h); x.font = "10px Segoe UI"; return [x, w, h] }
function drawEquity(pts, start) {
  const [x, w, h] = setup($("eqCanvas")); x.fillStyle = "#9aa0ad"; x.fillText("Equity curve (balance + floating P/L)", 6, 11);
  if (!pts || pts.length < 2) { x.fillText("Trade a little and the curve appears here.", 6, 30); return }
  const ys = pts.map(p => p[1]).concat(start), lo = Math.min(...ys), hi = Math.max(...ys), t0 = pts[0][0], t1 = pts[pts.length - 1][0], pad = (hi - lo || 1) * 0.1;
  const X = t => 40 + (t - t0) / ((t1 - t0) || 1) * (w - 48), Y = v => h - 14 - (v - lo + pad) / (hi - lo + 2 * pad) * (h - 30);
  x.strokeStyle = "#363a45"; x.beginPath(); x.moveTo(40, Y(start)); x.lineTo(w - 8, Y(start)); x.stroke(); x.fillStyle = "#9aa0ad"; x.fillText(f2(hi), 2, Y(hi)); x.fillText(f2(lo), 2, Y(lo));
  x.strokeStyle = "#2962ff"; x.lineWidth = 1.5; x.beginPath(); pts.forEach((p, i) => i ? x.lineTo(X(p[0]), Y(p[1])) : x.moveTo(X(p[0]), Y(p[1]))); x.stroke(); x.lineWidth = 1;
}
function drawBars(id, list, label) {
  const [x, w, h] = setup($(id)), mx = Math.max(1, ...list.map(b => Math.abs(b.net))), bw = (w - 12) / list.length, mid = h / 2 + 2;
  x.fillStyle = "#9aa0ad"; x.fillText(id === "barHour" ? "Net P/L by entry hour (display time zone)" : "Net P/L by entry weekday", 6, 11);
  x.strokeStyle = "#363a45"; x.beginPath(); x.moveTo(6, mid); x.lineTo(w - 6, mid); x.stroke(); x.textAlign = "center";
  list.forEach((b, i) => { const hh = b.net / mx * (h / 2 - 22), cx = 6 + bw * (i + 0.5); x.fillStyle = b.net >= 0 ? "#2ebd85" : "#f6465d"; x.fillRect(6 + bw * i + 1, hh >= 0 ? mid - hh : mid, bw - 2, Math.abs(hh));
    x.fillStyle = "#9aa0ad"; x.fillText(label(b), cx, h - 3); if (b.trades) x.fillText(b.trades, cx, hh >= 0 ? mid - hh - 3 : mid + 10 - hh) }); x.textAlign = "left";
}
setInterval(() => { if (started && tabOn("stats")) loadStats() }, 2500);

// ---------- sessions (save / load) ----------
const when = t => new Date(t * 1000).toLocaleString();
async function openSessions() {
  $("sessMsg").textContent = ""; $("sessModal").style.display = "flex"; $("sessName").value = $("sessName").value || "Practice " + new Date().toISOString().slice(0, 10);
  const list = await api("sessions");
  $("sessList").innerHTML = list.length ? list.map(s => `<tr data-n="${esc(s.name)}"><td><b>${esc(s.name)}</b></td><td>saved ${when(s.saved_at)}</td><td>sim ${fmtT(s.sim_time)}</td><td>${s.trades} trades, bal ${f2(s.balance)}</td>
    <td><button class="sc0" title="Overwrite this save with what you have on screen right now">Update</button> <button class="sc1">Continue</button> <button class="sc2" title="Same day again from the start with a fresh account">Replay day</button> <button class="sc3">Delete</button></td></tr>`).join("") : "<tr><td class='small'>No saved sessions yet.</td></tr>";
}
$("sessBtn").onclick = openSessions; $("sessClose").onclick = () => $("sessModal").style.display = "none";
$("sessSave").onclick = async () => { try { const r = await api("session/save", { name: $("sessName").value, drawings, ui: collectUi() }); $("sessMsg").textContent = `Saved "${r.name}": balance ${f2(r.balance)}, ${r.trades} closed trades, ${(S.positions || []).length} open trades, ${drawings.length} drawings, chart position`; $("sessMsg").className = "msg ok"; openSessionsKeepMsg() } catch (e) { $("sessMsg").textContent = e.message; $("sessMsg").className = "msg err" } };
async function openSessionsKeepMsg() { const m = $("sessMsg").textContent, c = $("sessMsg").className; await openSessions(); $("sessMsg").textContent = m; $("sessMsg").className = c }
$("sessList").onclick = async e => { const tr = e.target.closest("tr"); if (!tr || !tr.dataset.n) return; const name = tr.dataset.n;
  try {
    if (e.target.classList.contains("sc3")) { if (!confirm(`Delete saved session "${name}"?`)) return; await api("session/" + encodeURIComponent(name), undefined, "DELETE"); return openSessions() }
    if (e.target.classList.contains("sc0")) {
      if (!confirm(`Update "${name}" with the current situation? The old version of this save is replaced.`)) return;
      const r = await api("session/save", { name, drawings, ui: collectUi() }); await openSessions();
      $("sessMsg").textContent = `Updated "${r.name}": balance ${f2(r.balance)}, ${r.trades} closed trades, ${(S.positions || []).length} open trades, ${drawings.length} drawings`; $("sessMsg").className = "msg ok"; return }
    const mode = e.target.classList.contains("sc2") ? "restart" : e.target.classList.contains("sc1") ? "continue" : null; if (!mode) return;
    const r = await api("session/load", { name, mode }); started = true; S = r.state; closedCount = -1; openKey = pendKey = ""; lastLog = 0; renderJournal.last = "";
    if (r.drawings) drawings = r.drawings; if (hist) { hist = [JSON.stringify(drawings)]; hi = 0 } if (mode === "continue") await applyUi(r.ui); save(); $("sessModal").style.display = "none";
    await resetShots(); $("msg").textContent = mode === "continue" ? `Session "${name}" loaded (paused). Press Resume.` : `Replaying "${name}" from its first day again.`; await reload(); if (mode === "continue" && r.ui && r.ui.range) { try { chart.timeScale().setVisibleRange(r.ui.range) } catch (e) { chart.timeScale().scrollToRealTime() } } else chart.timeScale().scrollToRealTime(); render();
  } catch (er) { $("sessMsg").textContent = er.message; $("sessMsg").className = "msg err" } };

// ---------- hotkeys ----------
// B = buy, S = sell, C = close all (uses the volume / SL / TP typed in the order panel; no confirmation, like one-click trading).
let hkBusy = false;
document.addEventListener("keydown", async e => {
  if (e.ctrlKey || e.altKey || e.metaKey || e.repeat) return; const el = document.activeElement; if (el && /^(INPUT|SELECT|TEXTAREA)$/.test(el.tagName)) return;
  const k = e.key.toLowerCase(); if (!["b", "s", "c"].includes(k)) return; e.preventDefault();
  if (!started) return flash("Press Start first"); if (hkBusy) return; hkBusy = true;
  try {
    if (k === "c") { await api("close_all", {}); openKey = ""; flash("Hotkey C: all positions closed", true) }
    else { const side = k === "b" ? "buy" : "sell", lots = volVal(), { sl, tp } = stops(side, side === "buy" ? S.ask : S.bid);
      const r = await api("order", { side, lots, type: "market", sl, tp, source: "hotkey", tf }); flash(r.queued ? `Hotkey: ${side.toUpperCase()} ${lots} sent` : `Hotkey: ${side.toUpperCase()} ${lots} executed`, true); openKey = "" }
    tick();
  } catch (er) { flash(er.message) } finally { hkBusy = false }
});

$("statScope").onchange = loadStats;
// ---------- balance history (permanent: every closed trade of the account, across sessions and restarts) ----------
let balRows = [];
async function loadBal() {
  const d = await api("balance_history"); balRows = d.rows;
  $("balInfo").textContent = `Account balance ${f2(d.balance)} (deposit ${f2(d.deposit)}, net ${sgn(d.balance - d.deposit)}). ${d.rows.length} closed trades are saved permanently in data/account/ledger.json after every close.`;
  const pts = [[0, d.deposit], ...d.rows.map((r, i) => [i + 1, r.balance_after])];
  const [x, w, h] = setup($("balCanvas")); x.fillStyle = "#9aa0ad"; x.fillText("Balance after each closed trade", 6, 11);
  if (pts.length > 1) { const ys = pts.map(p => p[1]), lo = Math.min(...ys), hi = Math.max(...ys), pad = (hi - lo || 1) * .1, n = pts.length - 1;
    const X2 = i => 44 + i / n * (w - 52), Y2 = v => h - 14 - (v - lo + pad) / (hi - lo + 2 * pad) * (h - 30);
    x.strokeStyle = "#363a45"; x.beginPath(); x.moveTo(44, Y2(d.deposit)); x.lineTo(w - 8, Y2(d.deposit)); x.stroke(); x.fillText(f2(hi), 2, Y2(hi) + 3); x.fillText(f2(lo), 2, Y2(lo));
    x.strokeStyle = "#f0b90b"; x.lineWidth = 1.6; x.beginPath(); pts.forEach((p, i) => i ? x.lineTo(X2(i), Y2(p[1])) : x.moveTo(X2(i), Y2(p[1]))); x.stroke(); x.lineWidth = 1 }
  $("tBal2").tBodies[0].innerHTML = d.rows.slice().reverse().map(r => `<tr><td>${r.n}</td><td>${fmtT(r.close_time)}</td><td>#${r.ticket}</td><td class="${r.side}T">${r.side}</td><td>${r.lots.toFixed(2)}</td><td class="${cls(r.net)}">${sgn(r.net)}</td><td><b>${f2(r.balance_after)}</b></td><td>${r.sess}</td><td>${r.reason}</td></tr>`).join("");
}
$("balCsv").onclick = () => { const l = ["n,ticket,close_time_sim_utc,type,lots,net,balance_after,session,reason", ...balRows.map(r => [r.n, r.ticket, new Date(r.close_time * 1000).toISOString().slice(0, 19), r.side, r.lots, r.net, r.balance_after, r.sess, r.reason].join(","))];
  const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([l.join("\n")], { type: "text/csv" })); a.download = "goldsim_balance_history.csv"; a.click() };
setInterval(() => { if (tabOn("bal")) loadBal() }, 4000);

// ---------- what the chart looked like when you saved: time frame, time zone, indicators, visible date range, order panel ----------
function collectUi() {
  const vr = chart.timeScale().getVisibleRange();
  return { tf, zone, inds: inds.map(i => ({ type: i.type, prm: i.prm })), range: vr ? { from: vr.from, to: vr.to } : null,
    order: { vol: $("vol").value, slUnit: $("slUnit").value, tpUnit: $("tpUnit").value, sl: $("sl").value, tp: $("tp").value, form: $("formSel").value }, speed: S && S.speed };
}
async function applyUi(u) {
  if (!u) return;
  if (u.zone) { zone = u.zone; $("zone").value = zone }
  if (u.tf) { tf = u.tf; document.querySelectorAll("#tfs button").forEach(x => x.classList.toggle("on", x.title === tf)) }
  while (inds.length) removeInd(inds[0].id);
  await reload();                                                    // loads candles in the restored time frame / zone
  for (const i of (u.inds || [])) try { addInd(i.type, i.prm) } catch (e) { }
  if (u.order) { for (const k of ["vol", "sl", "tp", "slUnit", "tpUnit"]) if (u.order[k] !== undefined) $(k).value = u.order[k]; if (u.order.form) { $("formSel").value = u.order.form; $("formSel").onchange() } }
  if (u.range) setTimeout(() => { try { chart.timeScale().setVisibleRange(u.range) } catch (e) { } }, 300);
}
