// Session tabs: several practice sessions side by side. Each browser tab shows ONE of them and can switch.
// Loaded BEFORE the other scripts: it decides which session this page belongs to and tags every API call with it.
(function () {
  const q = new URLSearchParams(location.search).get("ws");
  const WS = q || sessionStorage.gsTab || localStorage.gsTab || "main";
  sessionStorage.gsTab = WS; localStorage.gsTab = WS;
  if (q) history.replaceState(null, "", location.pathname);
  window.WS = WS;
  window.DRAW_KEY = WS === "main" ? "goldsim.drawings" : "goldsim.drawings." + WS;
  const rawFetch = window.fetch.bind(window);
  window.fetch = (url, opt = {}) => (typeof url === "string" && url.startsWith("/api/")) ? rawFetch(url, { ...opt, headers: { ...(opt.headers || {}), "X-GoldSim-Tab": WS } }) : rawFetch(url, opt);

  const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const req = async (path, body, method) => {
    const r = await fetch("/api/" + path, body !== undefined || method ? { method: method || "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) } : {});
    const j = await r.json(); if (!r.ok) throw new Error(j.detail || r.statusText); return j;
  };

  // ---- what is on screen (chart, order panel, drawings, chat) is saved on the server for this session
  let restored = false;              // never save before the saved view has been put back, or defaults would overwrite it
  const snapshot = () => ({ ui: collectUi(), chat: window.aiChat ? aiChat.get() : [] });
  window.saveView = async function () {
    if (!restored) return;
    await req("view", snapshot()); await req("drawings", { drawings });
  };
  window.restoreView = async function () {                 // called by terminal.js once the session's state is known
    try {
      const v = await req("view");
      if (started) { await resetShots(); if (v.ui) await applyUi(v.ui) }
      else {
        if (v.ui && v.ui.zone) { zone = v.ui.zone; $("zone").value = zone }
      }
      if (v.chat && window.aiChat) aiChat.set(v.chat);
    } catch (e) { console.warn("could not restore the view", e) }
    restored = true;
  };
  setInterval(() => { if (restored && !document.hidden) req("view", snapshot()).catch(() => { }) }, 5000);
  addEventListener("pagehide", () => { if (restored) fetch("/api/view", { method: "POST", keepalive: true, headers: { "Content-Type": "application/json" }, body: JSON.stringify(snapshot()) }) });

  async function switchTo(id) {
    if (id === WS) return;
    if (window.aiChat && aiChat.busy() && !await modalAsk("Claude is still answering in this session. Switching now stops that answer. Switch anyway?")) return;
    try { await saveView() } catch (e) { if (!await modalAsk("Could not save what is on screen (" + e.message + "). Switch anyway?")) return }
    restored = false; sessionStorage.gsTab = localStorage.gsTab = id; location.reload();
  }

  // ---- the bar
  const bar = document.createElement("div"); bar.id = "wsbar"; bar.style.display = "none"; document.body.prepend(bar);
  let list = [], lastHtml = "";
  function paint() {
    const html = list.map(t => {
      const state = !t.started ? "not started" : t.live ? "LIVE" : t.running ? "▶" : "⏸";
      const when = t.started && typeof fmtT === "function" ? fmtT(t.now).slice(0, 16) : "";
      const pl = t.equity - t.balance;
      return `<div class="wst${t.id === WS ? " on" : ""}" data-id="${esc(t.id)}" title="Click to open. Double-click to rename.">
        <b>${esc(t.name)}</b> <span class="small">${state} ${when}</span> <span class="small">bal ${t.balance.toFixed(2)}${t.open ? ` · ${t.open} open <span class="${pl >= 0 ? "up" : "dn"}">${pl >= 0 ? "+" : ""}${pl.toFixed(2)}</span>` : ""}${t.pending ? ` · ${t.pending} pending` : ""}</span>
        ${t.id === WS && t.id !== "main" ? '<button class="wsx" title="Close this session tab">✕</button>' : ""}</div>`;
    }).join("") + `<button id="wsNew" title="Start another session; this one keeps running">＋ New session</button><button id="wsPop" title="Show this session in its own browser tab, so you can watch two side by side">⧉ Open in browser tab</button>`;
    if (html !== lastHtml) bar.innerHTML = lastHtml = html;
  }
  async function poll() {
    try { list = await req("workspaces") } catch (e) { return }          // an older server without tabs: the bar stays hidden
    if (!list.some(t => t.id === WS)) { sessionStorage.gsTab = localStorage.gsTab = "main"; location.reload(); return }
    bar.style.display = ""; paint();
  }
  bar.onclick = async e => {
    try {
      if (e.target.id === "wsNew") {
        const v = await modalAsk("<b>New session</b><br>It starts blank, with its own clock, balance, trades, drawings, saves and settings. The other sessions keep running.",
          [{ name: "n", label: "Name", type: "text", value: "Session " + (list.length + 1) }, { name: "b", label: "Balance", value: 1000 }]);
        if (!v) return;
        const t = await req("workspaces", { name: v.n, balance: +v.b }); return switchTo(t.id);
      }
      if (e.target.id === "wsPop") { await saveView().catch(() => { }); return window.open("/?ws=" + WS, "_blank") }
      const tab = e.target.closest(".wst"); if (!tab) return;
      if (e.target.classList.contains("wsx")) {
        const t = list.find(x => x.id === tab.dataset.id);
        const warn = t.open || t.pending ? `<br>It has ${t.open} open trade(s) and ${t.pending} pending order(s): they stop where they are.` : "";
        if (!await modalAsk(`<b>Close "${esc(t.name)}"?</b>${warn}<br>Its files are moved to data\\workspaces\\_closed, not deleted.`)) return;
        restored = false; await req("workspaces/" + t.id, {}, "DELETE"); sessionStorage.gsTab = localStorage.gsTab = "main"; location.reload(); return;
      }
      switchTo(tab.dataset.id);
    } catch (er) { flash(er.message) }
  };
  bar.ondblclick = async e => {
    const tab = e.target.closest(".wst"); if (!tab || tab.dataset.id !== WS) return;
    const t = list.find(x => x.id === WS), v = await modalAsk("<b>Rename session</b>", [{ name: "n", label: "Name", type: "text", value: String(t.name).replace(/"/g, "&quot;") }]);
    if (v && v.n) { await req(`workspaces/${WS}/rename`, { name: v.n }); poll() }
  };
  addEventListener("DOMContentLoaded", () => { poll(); setInterval(poll, 1500) });
})();
