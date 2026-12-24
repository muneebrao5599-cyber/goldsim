// "Ask Claude": a chat docked beside the chart (also in full screen). Every question is sent together with a fresh snapshot of the platform
// (prices up to the simulated time, account, open trades, drawings, news, what you are looking at). Claude only suggests - you press the buttons.
(function () {
  const esc = s => String(s).replace(/[&<>]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
  const md = s => esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`([^`]+)`/g, "<code>$1</code>").replace(/^#{1,3} (.+)$/gm, "<b>$1</b>").replace(/^[-*] (.+)$/gm, "• $1").replace(/\n/g, "<br>");
  const btn = document.createElement("button"); btn.id = "aiBtn"; btn.title = "Ask Claude about this chart"; btn.textContent = "✨ Ask Claude"; $("hShot").before(btn);
  const P = document.createElement("div"); P.id = "aiPanel"; P.style.display = "none";
  P.innerHTML = `<div class="aih"><b>✨ Claude</b><span id="aiSt" class="small"></span><span class="grow"></span><button id="aiTrade" title="Let Claude open/close/change trades when you tell it to">🤖</button><button id="aiMem" title="What Claude remembers about your decisions">🧠</button><button id="aiClr" title="New conversation">⟲</button><button id="aiX" title="Close">✕</button></div>
   <div id="aiMsgs"></div>
   <div id="aiChips"></div>
   <div class="aif"><textarea id="aiIn" rows="2" placeholder="Ask anything about the chart or your trade…  (Enter = send, 🎤 = speak)"></textarea>
     <div class="aiv"><button id="aiMic" title="Speak your question (click again to stop)">🎤</button><select id="aiLang" title="Language you speak"><option value="en-IN">EN-IN</option><option value="hi-IN">हिंदी</option><option value="en-US">EN-US</option></select></div>
     <button id="aiGo" class="primary">Send</button></div>`;
  $("chartrow").append(P); grip(P, "agrip", "width", 360, 260, () => innerWidth * 0.6, ev => $("chartrow").getBoundingClientRect().right - ev.clientX);
  const chips = [["Suggest SL & TP", "Look at the chart and suggest a stop loss and take profit for a trade now. Give both directions if unclear, with the reason and the money at risk."],
    ["Read the chart", "Read the chart for me: trend on M15/H1/H4, key support and resistance levels, and what you would watch next."],
    ["Check my trade", "Check my open trade(s): are my SL and TP sensible? Should I move them? Be specific with prices."],
    ["News risk", "How risky is the upcoming news for my position or a new trade? What should I do before it?"],
    ["Lot size 1% risk", "What lot size should I use to risk 1% of my equity with a stop loss that fits the current chart?"],
    ["Fundamentals", "Give me a fundamental analysis of gold as of the simulated date and time, for the timeframe I am on: big picture, the latest US data and what it means, upcoming risk events, and the fundamental bias for my timeframe."],
    ["Learn from my trades", "Review my past trades: what am I doing well, what mistakes do I repeat, and give me 3 concrete rules to follow on my next trades."]];
  $("aiChips").innerHTML = chips.map((c, i) => `<button data-i="${i}">${c[0]}</button>`).join("");
  const msgs = $("aiMsgs"); let hist = [], busy = false, ready = null;
  const add = (cls, html) => { const d = document.createElement("div"); d.className = "aim " + cls; d.innerHTML = html; msgs.append(d); msgs.scrollTop = msgs.scrollHeight; return d };
  async function check(force) {
    try { const s = await api("ai/status" + (force ? "?force=true" : "")); ready = s.ready; $("aiSt").textContent = s.ready ? "● ready" : "● not signed in"; $("aiSt").style.color = s.ready ? "#2ebd85" : "#f0b90b";
      if (!s.ready) add("sys", `<b>${esc(s.detail)}</b><br>${esc(s.fix || "")}<br><button id="aiRe">Check again</button>`); else if (force) add("sys", esc(s.detail)); return s } catch (e) { add("sys err", esc(e.message)) }
  }
  msgs.onclick = e => { if (e.target.id === "aiRe") { e.target.closest(".aim").remove(); check(true) } };
  function open(on) { P.style.display = on ? "flex" : "none"; btn.classList.toggle("on", on); window.dispatchEvent(new Event("resize"));
    if (on && ready === null) { add("sys", "Ask me about the chart you are looking at. I see your prices (up to the simulated time), account, open trades, drawings and the news calendar. I only <b>suggest</b>: nothing is traded unless you press the buttons.<br>Each question uses your Claude account; answers take 10–40 s."); check(false) } }
  btn.onclick = () => open(P.style.display === "none"); $("aiX").onclick = () => open(false);
  // 🧠 what Claude remembers: same summary it receives with every question + the latest lessons, and the auto-lesson switch
  $("aiMem").onclick = async () => { open(true);
    try { const m = await api("ai/memory"); const rows = m.decisions.slice(-12).reverse().map(r =>
        `<div class="memr ${r.net > 0 ? "up" : "dn"}"><b>${r.side.toUpperCase()} ${r.lots} @ ${r.entry}</b> → ${r.net > 0 ? "+" : ""}${r.net} USD (${r.reason})${r.source === "claude" ? " · Claude's idea" : ""}${r.why ? "<br><i>Why: " + esc(r.why) + "</i>" : ""}<br>${r.lesson ? "💡 " + esc(r.lesson) : "<span class='small'>lesson " + (m.auto_lessons ? "being written…" : "off") + "</span>"}</div>`).join("");
      add("sys", `<b>🧠 Claude's memory</b> (${m.count} decision(s))${m.waiting_for_lesson ? ` · ${m.waiting_for_lesson} lesson(s) being written` : ""}<br>
        <label class="small"><input type="checkbox" id="aiAutoL" ${m.auto_lessons ? "checked" : ""}> Write a lesson after every closed trade (uses your Claude plan, ~1 short question per trade)</label>
        <details><summary class="small">What Claude sees</summary><pre class="memsum">${esc(m.summary.trim())}</pre></details>${rows || "<br>No closed trades remembered yet."}`) }
    catch (e) { add("sys err", esc(e.message)) } };
  msgs.addEventListener("change", async e => { if (e.target.id === "aiAutoL") { try { await api("ai/memory/settings", { auto_lessons: e.target.checked }); flash(e.target.checked ? "Lessons on" : "Lessons off", true) } catch (er) { flash(er.message) } } });
  $("aiClr").onclick = () => { hist = []; msgs.innerHTML = ""; ready = null; open(true) };
  $("aiChips").onclick = e => { const i = e.target.dataset.i; if (i !== undefined) send(chips[i][1], chips[i][0]) };
  $("aiGo").onclick = () => send($("aiIn").value); $("aiIn").onkeydown = e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send($("aiIn").value) } e.stopPropagation() };
  // ---- voice input: speak, the words are typed into the box (you still press Send). Uses the browser's own speech
  // recognition (Chrome sends the audio to Google, Edge to Microsoft; free, no key). Fallback: Windows voice typing (Win+H).
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition, mic = $("aiMic"), lang = $("aiLang");
  lang.value = localStorage.getItem("aiLang") || "en-IN"; lang.onchange = () => { localStorage.setItem("aiLang", lang.value); if (rec) { stopMic(true); startMic() } };
  let rec = null, base = "", said = "";
  const micOn = on => { mic.classList.toggle("rec", on); mic.textContent = on ? "■" : "🎤"; mic.title = on ? "Listening… click to stop" : "Speak your question (click again to stop)" };
  function startMic() {
    if (!SR) return add("sys", "Voice input does not work in this browser. Use <b>Chrome</b> or <b>Edge</b>, or click in the box and press <b>Win + H</b> (Windows voice typing).");
    const r = rec = new SR(); r.lang = lang.value; r.continuous = true; r.interimResults = true;
    base = $("aiIn").value.trim(); base = base ? base + " " : ""; said = "";
    const join = (a, b) => (a && b && !/\s$/.test(a) && !/^\s/.test(b)) ? a + " " + b : a + b;   // pieces of speech come without a space
    r.onresult = e => { if (r.dead) return; let tmp = ""; for (let i = e.resultIndex; i < e.results.length; i++) { const t = e.results[i][0].transcript; if (e.results[i].isFinal) said = join(said, t); else tmp = join(tmp, t) }
      $("aiIn").value = base + join(said, tmp) };
    r.onerror = e => { const m = { "not-allowed": "Microphone blocked. Click the 🔒/camera icon in the address bar, allow the microphone, then try again.",
        "service-not-allowed": "Microphone blocked. Click the 🔒/camera icon in the address bar, allow the microphone, then try again.",
        "audio-capture": "No microphone found. Check that one is plugged in and chosen in Windows sound settings.",
        "network": "Voice input needs the internet (the browser turns speech into text online). Or press Win + H in the box." }[e.error];
      if (m) add("sys err", m) };
    r.onend = () => { if (rec === r) { rec = null; micOn(false) } };       // Chrome stops by itself after a long silence
    try { r.start(); micOn(true); $("aiIn").focus() } catch (er) { rec = null; add("sys err", esc(er.message)) }
  }
  // stop = keep the last words; drop = throw away anything still coming (used when the question is sent)
  function stopMic(drop) { if (rec) { const r = rec; rec = null; micOn(false); if (drop) { r.dead = true; r.abort() } else r.stop() } }
  mic.onclick = () => rec ? stopMic() : startMic();

  // streaming: the answer appears while Claude writes it; the final text (with buttons and actions) replaces it when done
  async function askStream(body, waiter) {
    const resp = await fetch("/api/ai/ask_stream", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    if (!resp.ok) { const j = await resp.json().catch(() => ({})); throw new Error(j.detail || resp.statusText) }
    const rd = resp.body.getReader(), dec = new TextDecoder(); let buf = "", text = "", box = null, final = null;
    const visible = t => t.replace(/```(suggest|actions)[\s\S]*$/, "").trim();
    const paint = () => { if (!box) { waiter.remove(); box = add("ai streaming", "") } box.innerHTML = md(visible(text)) + '<span class="cur">▌</span>'; msgs.scrollTop = msgs.scrollHeight };
    for (;;) {
      const { value, done } = await rd.read(); if (done) break; buf += dec.decode(value, { stream: true });
      let i; while ((i = buf.indexOf("\n")) >= 0) { const line = buf.slice(0, i); buf = buf.slice(i + 1); if (!line.trim()) continue;
        const m = JSON.parse(line); if (m.t === "delta") { text += m.text; paint() } else if (m.t === "done") final = m; else if (m.t === "error") { if (box) box.remove(); waiter.remove(); throw new Error(m.message) } }
    }
    if (box) box.remove(); else waiter.remove();
    if (!final) throw new Error("The answer was cut off. Ask again.");
    return final;
  }
  // the conversation belongs to the session tab: tabs.js saves it and puts it back
  window.aiChat = { busy: () => busy, get: () => hist.slice(-40),
    set: h => { if (!h.length) return; hist = h.slice(); open(true); for (const m of h) add(m.role === "user" ? "me" : "ai", md(String(m.text || ""))) } };
  async function send(q, label) {
    q = (q || "").trim(); if (!q || busy) return; stopMic(true); if (!started) return add("sys err", "Press Start first, then ask.");
    busy = true; $("aiGo").disabled = true; $("aiIn").value = ""; add("me", esc(label || q)); const w = add("sys", "Claude is looking at your chart… 0s"); let n = 0; const iv = setInterval(() => w.textContent = `Claude is looking at your chart… ${++n}s`, 1000);
    try {
      const ui = Object.assign(collectUi(), { pending_side: pendSide });
      const r = await askStream({ question: q, history: hist, ui, drawings, chip: !!label }, w);
      show(r.answer); let done = "";
      if (r.as_of) { const o = document.createElement("div"); o.className = "small asof"; o.textContent = `Based on the chart at ${fmtT(r.as_of.time).slice(5, 19)}, price ${r.as_of.bid}` + (S && S.now - r.as_of.time > 20 ? ` - now ${Math.round(S.now - r.as_of.time)}s later, price ${S.bid}` : ""); msgs.append(o); msgs.scrollTop = msgs.scrollHeight }
      if (r.actions_done) done = showDone(r.actions_done);
      if (r.actions_blocked) add("sys", "🤖 " + esc(r.actions_blocked));
      if (r.actions_pending) askDoIt(r.actions_pending, q, r.answer, ui.tf);
      hist.push({ role: "user", text: q }, { role: "assistant", text: r.answer + (done ? "\n[Carried out: " + done + "]" : "") });
    } catch (e) { w.remove(); add("sys err", esc(e.message)); if (/sign|login|not found/i.test(e.message)) { ready = null; check(true) } }
    finally { clearInterval(iv); busy = false; $("aiGo").disabled = false }
  }
  // ---- 🤖 Claude operating the practice account
  function showDone(res) {
    add("sys act", "<b>🤖 Claude did:</b><br>" + res.map(x => (x.ok ? "✅ " : "❌ ") + esc(x.text)).join("<br>"));
    openKey = ""; pendKey = ""; if (typeof closedCount !== "undefined") closedCount = -1; tick(); return res.map(x => x.text).join("; ");
  }
  function askDoIt(list, q, answer, tfNow) {
    const d = add("sys act", "<b>🤖 Claude wants to:</b><br>" + list.map(x => "• " + esc(x.text)).join("<br>") + `<br><button data-go="1" class="primary">Do it</button> <button data-go="0">No</button>`);
    d.onclick = async e => { const g = e.target.dataset.go; if (g === undefined) return; d.querySelectorAll("button").forEach(b => b.disabled = true);
      if (g === "0") { d.append(" - not done."); hist.push({ role: "assistant", text: "[The user declined: " + list.map(x => x.text).join("; ") + "]" }); return }
      try { const r = await api("ai/act", { actions: list.map(x => x.action), question: q, answer, tf: tfNow }); const t = showDone(r.actions_done); hist.push({ role: "assistant", text: "[Carried out: " + t + "]" }) }
      catch (er) { add("sys err", esc(er.message)) } };
  }
  async function tradeMode() { try { const s = await api("ai/trading"); $("aiTrade").textContent = { off: "🤖 off", confirm: "🤖 ask", auto: "🤖 on" }[s.mode]; $("aiTrade").classList.toggle("on", s.mode !== "off"); return s } catch (e) { } }
  tradeMode();
  $("aiTrade").onclick = async () => { open(true); const s = await tradeMode(); if (!s) return;
    const opt = (v, t, x) => `<label style="display:block"><input type="radio" name="aiTM" value="${v}" ${s.mode === v ? "checked" : ""}> <b>${t}</b> <span class="small">${x}</span></label>`;
    add("sys", `<b>🤖 Let Claude trade for me</b> (practice account only)<br>` + opt("off", "Off", "- suggestions only") + opt("confirm", "Ask me first", "- you press Do it") +
      opt("auto", "Do it when I tell it", '- e.g. "buy 0.01 now", "close my trade", "move SL to breakeven"') +
      `<label class="small">Max lots per order <input id="aiMaxL" type="number" step="0.01" min="0.01" value="${s.max_lots}" style="width:70px"></label> <button id="aiTSave" class="primary">Save</button>
      <div class="small">Claude only acts when <b>your own message</b> asks for it - never on its own, never from the quick buttons.</div>`) };
  msgs.addEventListener("click", async e => { if (e.target.id !== "aiTSave") return; const box = e.target.closest(".aim"), m = box.querySelector("input[name=aiTM]:checked");
    try { const s = await api("ai/trading", { mode: m ? m.value : undefined, max_lots: parseFloat(box.querySelector("#aiMaxL").value) }); await tradeMode(); box.querySelectorAll("input,button").forEach(x => x.disabled = true);
      flash({ off: "Claude trading off", confirm: "Claude asks before trading", auto: "Claude trades when you tell it" }[s.mode] + ` (max ${s.max_lots} lots)`, true) } catch (er) { flash(er.message) } });
  function show(text) {
    const m = text.match(/```suggest\s*([\s\S]*?)```/); let sug = null; if (m) { try { sug = JSON.parse(m[1]) } catch (e) { } }
    const d = add("ai", md(text.replace(/```suggest[\s\S]*?```/, "").trim()));
    if (sug && (sug.sl || sug.tp)) {
      const c = document.createElement("div"); c.className = "sug";
      const drift = !sug.trade_id && sug.entry && S && S.bid ? Math.abs(S.bid - sug.entry) : 0;
      c.innerHTML = (drift > 1.5 ? `<div class="small dn">Price is now ${S.bid} - ${Math.round(drift * 10)} pips from this entry. Check the levels before you confirm.</div>` : "") + `<div><b>${sug.trade_id ? "Trade #" + sug.trade_id : (sug.side || "").toUpperCase()}</b> ${sug.entry ? "@ " + sug.entry : ""} &nbsp; ${sug.sl ? "SL <b class='dn'>" + sug.sl + "</b>" : ""} &nbsp; ${sug.tp ? "TP <b class='up'>" + sug.tp + "</b>" : ""} &nbsp; ${sug.lots ? sug.lots + " lots" : ""}</div>` +
        (sug.trade_id ? `<button data-a="mod">Set SL/TP on trade #${sug.trade_id}</button>` : `<button data-a="fill">Fill order panel</button>`);
      c.onclick = async e => { const a = e.target.dataset.a; if (!a) return;
        try {
          if (a === "fill") {
            if (formKind === "one") { $("formSel").value = "regular"; $("formSel").onchange() }
            $("slUnit").value = $("tpUnit").value = "price"; if (sug.sl) $("sl").value = sug.sl; if (sug.tp) $("tp").value = sug.tp; if (sug.lots) $("vol").value = Number(sug.lots).toFixed(2);
            if (sug.side === "buy" || sug.side === "sell") pick(sug.side); stopInfo(); syncLines(); flash("Order panel filled. Check it, then press Confirm.", true)
            window.aiPick = { side: sug.side, text: `${(sug.side || "").toUpperCase()} @ ${sug.entry ?? "market"} SL ${sug.sl ?? "-"} TP ${sug.tp ?? "-"} ${sug.lots ?? ""} lots. ${sug.note || ""} | ${text.replace(/```suggest[\s\S]*?```/, "").trim().slice(0, 400)}` }
          } else if (await modalAsk(`Set <b>SL ${sug.sl ?? "unchanged"}</b> and <b>TP ${sug.tp ?? "unchanged"}</b> on trade #${sug.trade_id}?`)) {
            const p = S.positions.find(x => x.id === sug.trade_id); if (!p) throw new Error("That trade is not open any more");
            await api(`position/${p.id}/modify`, { sl: sug.sl ?? p.sl, tp: sug.tp ?? p.tp }); openKey = ""; tick(); flash("SL/TP updated", true) }
        } catch (er) { flash(er.message) } };
      d.append(c);
    }
  }
})();
