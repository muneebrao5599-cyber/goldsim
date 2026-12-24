// Extra drawing tools (TradingView / Exness set): every toolbar group now has the same flyout lists as the real Exness web terminal.
// Loaded after draw.js. Registers renderers in EXTRA / HITX, extends ICO / NAMES / NEED, rebuilds GROUPS and the toolbar.
(() => {
  const I = (n, p) => { ICO[n] = p };
  // ---- icons
  I("info", '<path d="M3 15L13 5"/><circle cx="3" cy="15" r="1.5"/><rect x="10" y="9" width="6" height="5" rx="1"/>'); I("tangle", '<path d="M2 15h14M2 15L13 5"/><path d="M7 15a5 5 0 00-2-4"/>');
  I("cross", '<path d="M1 9h16M9 1v16"/>'); I("pchan", '<path d="M2 11L12 3M6 16L16 8"/>'); I("regr", '<path d="M2 12L16 6M2 7l14-6M2 17L16 11" opacity=".7"/>');
  I("flat", '<path d="M3 14L9 5h7M3 14h13"/>'); I("disj", '<path d="M2 6L9 3M2 15l7-9M9 14l7-3"/>');
  I("fork", '<path d="M3 15L15 3M6 9l9 3M3 15l12-3M9 6l6 6" opacity=".9"/>'); I("fork2", '<path d="M3 13L15 3M3 13l12-6M3 13l12 1"/>');
  I("fibext", '<path d="M2 4h14M2 9h14M2 14h14M3 15l4-8 4 4"/>'); I("fibch", '<path d="M2 9L11 3M4 14l10-7M6 17l10-8"/>'); I("fibtime", '<path d="M3 2v14M6 2v14M10 2v14M16 2v14"/>');
  I("fibfan", '<path d="M3 15L16 3M3 15L16 7M3 15L16 11"/>'); I("fibtt", '<path d="M4 2v14M9 2v14M13 2v14"/><path d="M2 9h14" opacity=".4"/>');
  I("fibcirc", '<circle cx="9" cy="9" r="7"/><circle cx="9" cy="9" r="4"/>'); I("fibspir", '<path d="M9 9a1 1 0 012 0 3 3 0 01-5 2 5 5 0 018-4 8 8 0 01-11 8"/>');
  I("fibarc", '<path d="M3 15a12 12 0 0111-11M3 15a8 8 0 017-7M3 15a4 4 0 013-3"/>'); I("fibwedge", '<path d="M3 15L15 4M3 15L15 11M8 7a8 8 0 013 7"/>');
  I("pfan", '<path d="M3 15L16 3M3 15L16 7M3 15L16 11M3 15L16 15"/>');
  I("gbox", '<rect x="2" y="2" width="14" height="14"/><path d="M2 2l14 14M9 2v14M2 9h14"/>'); I("gsqf", '<rect x="2" y="2" width="14" height="14"/><path d="M2 16L16 2M2 2l14 14M2 6h14M2 12h14M6 2v14M12 2v14" opacity=".7"/>');
  I("gsq", '<rect x="2" y="3" width="14" height="12"/><path d="M2 15L16 3M2 3l14 12M2 9h14M9 3v12" opacity=".7"/>'); I("gfan", '<path d="M3 15L16 2M3 15L16 7M3 15L16 11M3 15L11 2M3 15L7 2"/>');
  I("xabcd", '<path d="M2 14l3-9 4 6 3-8 4 11"/>'); I("cypher", '<path d="M2 12l3-8 4 9 3-5 4 7"/>'); I("hs", '<path d="M1 14l3-5 2 3 3-8 3 8 2-3 3 5"/>');
  I("abcd", '<path d="M3 14l4-9 4 7 4-9"/>'); I("tri", '<path d="M2 14l12-9M2 4l12 10M2 14V4"/>'); I("three", '<path d="M1 14l2-5 2 3 2-6 2 6 2-4 2 6 2-5"/>');
  I("e5", '<path d="M1 14l3-5 2 3 5-9 2 6 3-1"/>'); I("e3", '<path d="M2 13l4-9 4 7 6-6"/>'); I("e6", '<path d="M1 12l3-6 3 4 3-5 3 5 3-3"/>');
  I("ewxy", '<path d="M2 13l5-8 3 5 6-5"/>'); I("ewxyxz", '<path d="M1 13l3-6 3 4 3-6 3 6 3-4"/>');
  I("cyc", '<path d="M3 2v14M7 2v14M11 2v14M15 2v14"/>'); I("tcyc", '<path d="M1 12a4 7 0 018 0 4 7 0 018 0"/>'); I("sine", '<path d="M1 9c3-9 5-9 8 0s5 9 8 0"/>');
  I("fcast", '<path d="M3 14L13 5M13 5h-4M13 5v4"/><path d="M15 2v14" opacity=".5"/>'); I("barp", '<path d="M4 4v10M2 7h2M4 11h2M10 3v11M8 6h2M10 10h2M15 5v9"/>'); I("ghost", '<path d="M4 5v9M2 8h2M4 11h2M10 3v9M8 6h2M10 9h2" opacity=".6"/><path d="M13 4v8" stroke-dasharray="2 2"/>');
  I("proj", '<path d="M3 15l5-11 7 9z"/>'); I("avwap", '<path d="M2 14c4-1 5-6 8-6s4-2 6-5"/><circle cx="2" cy="14" r="1.5"/>'); I("vprof", '<path d="M3 3v12M3 4h9M3 7h6M3 10h10M3 13h5"/>');
  I("prange", '<path d="M9 2v14M6 2h6M6 16h6"/>'); I("drange", '<path d="M2 9h14M2 6v6M16 6v6"/>'); I("dprange", '<rect x="3" y="3" width="12" height="12"/><path d="M3 9h12M9 3v12" opacity=".6"/>');
  I("hlt", '<path d="M3 15l9-9 3 3-9 9z" opacity=".9"/><path d="M12 6l1.5-1.5 3 3L15 9"/>');
  I("amark", '<path d="M3 15L14 4M14 4l-6 1 5 5z" fill="currentColor"/>'); I("aup", '<path d="M9 2l6 7h-4v7H7V9H3z"/>'); I("adn", '<path d="M9 16l6-7h-4V2H7v7H3z"/>');
  I("alf", '<path d="M2 9l7-6v4h7v4H9v4z"/>'); I("art", '<path d="M16 9l-7-6v4H2v4h7v4z"/>');
  I("rrect", '<path d="M9 2l7 7-7 7-7-7z"/>'); I("path", '<path d="M2 14l4-6 4 3 6-8M16 3h-4M16 3v4"/>'); I("circle", '<circle cx="9" cy="9" r="6.5"/><circle cx="9" cy="9" r="1"/>');
  I("poly", '<path d="M3 5l7-2 5 6-4 6-7-3z"/>'); I("trian", '<path d="M3 15L9 3l6 12z"/>'); I("arc", '<path d="M3 14C4 4 14 4 15 14"/>'); I("curve", '<path d="M3 15C5 4 13 4 15 3"/>'); I("dcurve", '<path d="M3 15C9 15 9 3 15 3"/>');
  I("emoji", '<circle cx="9" cy="9" r="7"/><path d="M6 11c1 2 5 2 6 0M6.5 7v1M11.5 7v1"/>'); I("zoomin", '<circle cx="8" cy="8" r="5"/><path d="M12 12l4 4M8 6v4M6 8h4"/>');
  // ---- names / point counts / shortcuts
  const T = [   // id, name, points (99 = until double-click / Enter, 0 = freehand), icon
    ["info", "Info Line", 2, "info"], ["tangle", "Trend Angle", 2, "tangle"], ["cross", "Cross Line", 1, "cross"],
    ["regr", "Regression Trend", 2, "regr"], ["flat", "Flat Top/Bottom", 3, "flat"], ["disj", "Disjoint Channel", 4, "disj"],
    ["pitchfork", "Pitchfork", 3, "fork"], ["schiff", "Schiff Pitchfork", 3, "fork"], ["mschiff", "Modified Schiff Pitchfork", 3, "fork2"], ["ipitch", "Inside Pitchfork", 3, "fork2"],
    ["fibext", "Trend-Based Fib Extension", 3, "fibext"], ["fibch", "Fib Channel", 3, "fibch"], ["fibtime", "Fib Time Zone", 2, "fibtime"], ["fibfan", "Fib Speed Resistance Fan", 2, "fibfan"],
    ["fibtt", "Trend-Based Fib Time", 3, "fibtt"], ["fibcirc", "Fib Circles", 2, "fibcirc"], ["fibspir", "Fib Spiral", 2, "fibspir"], ["fibarc", "Fib Speed Resistance Arcs", 2, "fibarc"],
    ["fibwedge", "Fib Wedge", 3, "fibwedge"], ["pfan", "Pitchfan", 3, "pfan"],
    ["gbox", "Gann Box", 2, "gbox"], ["gsqf", "Gann Square Fixed", 2, "gsqf"], ["gsq", "Gann Square", 2, "gsq"], ["gfan", "Gann Fan", 2, "gfan"],
    ["xabcd", "XABCD Pattern", 5, "xabcd"], ["cypher", "Cypher Pattern", 5, "cypher"], ["hs", "Head and Shoulders", 7, "hs"], ["abcd", "ABCD Pattern", 4, "abcd"], ["tri", "Triangle Pattern", 4, "tri"], ["three", "Three Drives Pattern", 7, "three"],
    ["e5", "Elliott Impulse Wave (12345)", 6, "e5"], ["e3", "Elliott Correction Wave (ABC)", 4, "e3"], ["e6", "Elliott Triangle Wave (ABCDE)", 6, "e6"], ["ewxy", "Elliott Double Combo Wave (WXY)", 4, "ewxy"], ["ewxyxz", "Elliott Triple Combo Wave (WXYXZ)", 6, "ewxyxz"],
    ["cyc", "Cyclic Lines", 2, "cyc"], ["tcyc", "Time Cycles", 2, "tcyc"], ["sine", "Sine Line", 2, "sine"],
    ["fcast", "Forecast", 2, "fcast"], ["barp", "Bars Pattern", 3, "barp"], ["ghost", "Ghost Feed", 3, "ghost"], ["proj", "Projection", 3, "proj"],
    ["avwap", "Anchored VWAP", 1, "avwap"], ["vprof", "Fixed Range Volume Profile", 2, "vprof"],
    ["prange", "Price Range", 2, "prange"], ["drange", "Date Range", 2, "drange"], ["dprange", "Date and Price Range", 2, "dprange"],
    ["highlighter", "Highlighter", 0, "hlt"], ["amark", "Arrow Marker", 2, "amark"], ["aup", "Arrow Mark Up", 1, "aup"], ["adn", "Arrow Mark Down", 1, "adn"], ["alf", "Arrow Mark Left", 1, "alf"], ["art", "Arrow Mark Right", 1, "art"],
    ["rrect", "Rotated Rectangle", 3, "rrect"], ["path", "Path", 99, "path"], ["circle", "Circle", 2, "circle"], ["poly", "Polyline", 99, "poly"], ["trian", "Triangle", 3, "trian"], ["arc", "Arc", 3, "arc"], ["curve", "Curve", 2, "curve"], ["dcurve", "Double Curve", 2, "dcurve"],
    ["emoji", "Emoji", 1, "emoji"], ["zoom", "Zoom In", 2, "zoomin"],
  ];
  const ICN = {}; for (const [id, nm, n, ic] of T) { NAMES[id] = nm; NEED[id] = n; ICN[id] = ic; ICO[id] = ICO[ic] }
  Object.assign(NAMES, { pchan: "Parallel Channel", channel: "Parallel Channel", fib: "Fib Retracement", measure: "Measure" });
  NEED.channel = 3; ICO.pchan = ICO.channel; DEFC.zoom = "#2962ff";
  Object.assign(KEYS, { trend: "Alt + T", hline: "Alt + H", hray: "Alt + J", vline: "Alt + V", cross: "Alt + C", fib: "Alt + F", rect: "Alt + Shift + R" });
  EMOJI.push(..."😀😃😄😁😆😅😂🙂😉😊😍😘😎🤔😐😴😢😭😡🤯😱🤑👍👎👏🙏💪🔥💥⭐✨💎💰📈📉🚀🎯✅❌⚠️🔔⏰🏁🐂🐻❤️💔💡🔒".match(/\p{Extended_Pictographic}(️)?/gu));
  // ---- toolbar structure (same groups / sections as the Exness terminal)
  const S = {
    1: [["Lines", ["trend", "ray", "info", "ext", "tangle", "hline", "hray", "vline", "cross"]], ["Channels", ["channel", "regr", "flat", "disj"]], ["Pitchforks", ["pitchfork", "schiff", "mschiff", "ipitch"]]],
    2: [["Fibonacci", ["fib", "fibext", "fibch", "fibtime", "fibfan", "fibtt", "fibcirc", "fibspir", "fibarc", "fibwedge", "pfan"]], ["Gann", ["gbox", "gsqf", "gsq", "gfan"]]],
    3: [["Patterns", ["xabcd", "cypher", "hs", "abcd", "tri", "three"]], ["Elliott Waves", ["e5", "e3", "e6", "ewxy", "ewxyxz"]], ["Cycles", ["cyc", "tcyc", "sine"]]],
    4: [["Projection", ["long", "short", "fcast", "barp", "ghost", "proj"]], ["Volume-based", ["avwap", "vprof"]], ["Measurer", ["prange", "drange", "dprange"]]],
    5: [["Brushes", ["brush", "highlighter"]], ["Arrows", ["amark", "arrow", "aup", "adn", "alf", "art"]], ["Shapes", ["rect", "rrect", "path", "circle", "ellipse", "poly", "trian", "arc", "curve", "dcurve"]]],
  };
  GROUPS = [["cursor"], S[1].flatMap(x => x[1]), S[2].flatMap(x => x[1]), S[3].flatMap(x => x[1]), S[4].flatMap(x => x[1]), S[5].flatMap(x => x[1]), ["text"], ["emoji"], ["measure"], ["zoom"]];
  SECT = S; GSEP.length = 0; GSEP.push(0, 5, 7); groupTool.length = 0; groupTool.push(...GROUPS.map(g => g[0]));
  KEYS.hline = "Alt + H";

  // ---- geometry helpers
  const PHI = 1.618034, mid = (a, b) => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 });
  const poly = (c, P, close) => { c.beginPath(); P.forEach((q, i) => i ? c.lineTo(q.x, q.y) : c.moveTo(q.x, q.y)); if (close) c.closePath() };
  const ln = (c, x0, y0, x1, y1) => { c.beginPath(); c.moveTo(x0, y0); c.lineTo(x1, y1); c.stroke() };
  const txt = (c, s, x, y, col) => { c.save(); c.setLineDash([]); c.font = "11px Segoe UI"; c.fillStyle = col; c.fillText(s, x, y); c.restore() };
  const dashed = (c, f) => { c.save(); c.setLineDash([5, 4]); f(); c.restore() };
  const bw = () => { const n = data.length; return n ? Math.max(2, Math.abs(tToX(data[n - 1].time) - tToX(data[n - 1].time - per()))) : 6 };
  const FIB = [0, .236, .382, .5, .618, .786, 1], FCOL = ["#9aa0ad", "#f6465d", "#f0b90b", "#2ebd85", "#26c6da", "#4c8dff", "#9aa0ad"];
  const barsBetween = (t0, t1) => data.filter(b => b.time >= Math.min(t0, t1) && b.time <= Math.max(t0, t1));
  const sideLines = (c, P, pairs) => pairs.forEach(([i, j]) => { if (P[i] && P[j]) ln(c, P[i].x, P[i].y, P[j].x, P[j].y) });

  // pattern definitions: labels, dashed helper links, filled triangles
  const PAT = {
    xabcd: { L: ["X", "A", "B", "C", "D"], D: [[0, 2], [2, 4], [1, 3], [0, 4]], F: [[0, 1, 2], [2, 3, 4]] }, cypher: { L: ["X", "A", "B", "C", "D"], D: [[0, 2], [1, 3], [0, 3]], F: [[0, 1, 2], [2, 3, 4]] },
    hs: { L: ["", "Left Shoulder", "", "Head", "", "Right Shoulder", ""], D: [[2, 4]], F: [[1, 2, 3]] }, abcd: { L: ["A", "B", "C", "D"], D: [[0, 2], [1, 3]], F: [[0, 1, 2], [1, 2, 3]] },
    tri: { L: ["A", "B", "C", "D"], D: [[0, 2], [1, 3]], F: [] }, three: { L: ["", "1", "", "2", "", "3", ""], D: [[0, 2], [2, 4], [4, 6]], F: [] },
    e5: { L: ["(0)", "(1)", "(2)", "(3)", "(4)", "(5)"], D: [], F: [] }, e3: { L: ["(0)", "(A)", "(B)", "(C)"], D: [], F: [] }, e6: { L: ["(0)", "(A)", "(B)", "(C)", "(D)", "(E)"], D: [], F: [] },
    ewxy: { L: ["(0)", "(W)", "(X)", "(Y)"], D: [], F: [] }, ewxyxz: { L: ["(0)", "(W)", "(X)", "(Y)", "(X)", "(Z)"], D: [], F: [] },
  };
  const FORKS = { pitchfork: 0, schiff: 1, mschiff: 2, ipitch: 3 };

  const R = EXTRA;
  R.cross = (c, d, P, st, u) => { const a = P[0]; ln(c, 0, a.y, u.W, a.y); ln(c, a.x, 0, a.x, u.H) };
  R.info = (c, d, P, st, u) => { const [a, b] = P; if (!b) return; u.line(a, b); const dp = b.p - a.p, bars = Math.round(tToL(b.t) - tToL(a.t)), ang = Math.atan2(-(b.y - a.y), b.x - a.x) * 180 / Math.PI;
    u.tag(c, `${dp >= 0 ? "+" : ""}${f2(dp)} (${(dp / a.p * 100).toFixed(2)}%)  ${bars} bars  ${ang.toFixed(0)}°`, (a.x + b.x) / 2 - 70, (a.y + b.y) / 2 - 14, al(st.color, .9)) };
  R.tangle = (c, d, P, st, u) => { const [a, b] = P; if (!b) return; u.line(a, b); dashed(c, () => ln(c, a.x, a.y, a.x + Math.max(60, Math.abs(b.x - a.x)), a.y)); const ang = Math.atan2(-(b.y - a.y), b.x - a.x);
    c.beginPath(); c.arc(a.x, a.y, 28, 0, -ang, ang > 0); c.stroke(); txt(c, (ang * 180 / Math.PI).toFixed(0) + "°", a.x + 32, a.y - 4, st.color) };
  R.regr = (c, d, P, st, u) => { const [a, b] = P; if (!b) return; const bs = barsBetween(a.t, b.t); if (bs.length < 2) return u.line(a, b); const n = bs.length; let sx = 0, sy = 0, sxy = 0, sxx = 0; bs.forEach((k, i) => { sx += i; sy += k.close; sxy += i * k.close; sxx += i * i });
    const m = (n * sxy - sx * sy) / (n * sxx - sx * sx || 1), q = (sy - m * sx) / n; let v = 0; bs.forEach((k, i) => { v += (k.close - (q + m * i)) ** 2 }); const sd = Math.sqrt(v / n), x0 = tToX(bs[0].time), x1 = tToX(bs[n - 1].time);
    const yy = (i, k) => Y(q + m * i + k * sd), pts = k => [[x0, yy(0, k)], [x1, yy(n - 1, k)]];
    c.fillStyle = al(st.color, .1); c.beginPath(); c.moveTo(x0, yy(0, 2)); c.lineTo(x1, yy(n - 1, 2)); c.lineTo(x1, yy(n - 1, -2)); c.lineTo(x0, yy(0, -2)); c.fill();
    for (const k of [-2, 0, 2]) { c.save(); if (k) c.setLineDash([5, 4]); const [p0, p1] = pts(k); ln(c, p0[0], p0[1], p1[0], p1[1]); c.restore() } };
  R.flat = (c, d, P, st, u) => { const [a, b, e] = P; if (!b) return; u.line(a, b); if (!e) return; c.fillStyle = al(st.color, .1); c.beginPath(); c.moveTo(a.x, a.y); c.lineTo(b.x, b.y); c.lineTo(b.x, e.y); c.lineTo(a.x, e.y); c.fill(); ln(c, a.x, e.y, b.x, e.y); ln(c, a.x, a.y, a.x, e.y); ln(c, b.x, b.y, b.x, e.y) };
  R.disj = (c, d, P, st, u) => { const [a, b, e, f] = P; if (!b) return; u.line(a, b); if (!e) return; const g = f || { x: e.x + (b.x - a.x), y: e.y + (b.y - a.y) }; u.line(e, g); c.fillStyle = al(st.color, .1); poly(c, [a, b, g, e], true); c.fill() };
  for (const k of Object.keys(FORKS)) R[k] = (c, d, P, st, u) => {
    const [a, b, e] = P; if (!b) return; u.line(a, b); if (!e) return; u.line(a, e); u.line(b, e); const kind = FORKS[k];
    const o = kind === 1 ? { x: a.x, y: (a.y + b.y) / 2 } : kind === 2 ? mid(a, b) : a, m = mid(b, e), dx = m.x - o.x, dy = m.y - o.y, ray = p => u.far(p, { x: p.x + dx, y: p.y + dy }, false);
    const [p0, p1] = ray(o), [q0, q1] = ray(b), [r0, r1] = ray(e);
    c.fillStyle = al(st.color, .08); poly(c, [q0, q1, r1, r0], true); c.fill(); c.save(); c.lineWidth = st.width + .5; ln(c, p0.x, p0.y, p1.x, p1.y); c.restore();
    ln(c, q0.x, q0.y, q1.x, q1.y); ln(c, r0.x, r0.y, r1.x, r1.y); if (kind === 3) dashed(c, () => { const h = ray({ x: (o.x + m.x) / 2, y: (o.y + m.y) / 2 }); ln(c, h[0].x, h[0].y, h[1].x, h[1].y) }) };
  R.fibext = (c, d, P, st, u) => { const [a, b, e] = P; if (!b) return; dashed(c, () => { ln(c, a.x, a.y, b.x, b.y); if (e) ln(c, b.x, b.y, e.x, e.y) }); if (!e) return;
    const lv = [0, .618, 1, 1.272, 1.618, 2, 2.618], x0 = Math.min(a.x, b.x, e.x), x1 = Math.max(a.x, b.x, e.x) + 40, col = ["#9aa0ad", "#26c6da", "#2ebd85", "#f0b90b", "#f6465d", "#e040fb", "#4c8dff"];
    lv.forEach((l, i) => { const p = e.p + (b.p - a.p) * l, y = Y(p); if (y === null) return; c.strokeStyle = col[i]; ln(c, x0, y, x1, y); txt(c, `${l} (${f2(p)})`, x0 + 4, y - 3, col[i]) }) };
  R.fibch = (c, d, P, st, u) => { const [a, b, e] = P; if (!b) return; u.line(a, b); if (!e) return; const o = chanOff(P);
    FIB.concat([1.618]).forEach((l, i) => { c.strokeStyle = FCOL[i] || "#e040fb"; c.globalAlpha = .9; ln(c, a.x, a.y + o * l, b.x, b.y + o * l); txt(c, String(l), b.x + 4, b.y + o * l + 3, c.strokeStyle) }); c.globalAlpha = 1 };
  R.fibtime = (c, d, P, st, u) => { const [a, b] = P; if (!b) return; const un = b.t - a.t || per(); [0, 1, 2, 3, 5, 8, 13, 21, 34].forEach(f => { const x = tToX(a.t + un * f); c.strokeStyle = al(st.color, .8); ln(c, x, 0, x, u.H); txt(c, String(f), x + 3, 14, st.color) }); dashed(c, () => ln(c, a.x, a.y, b.x, a.y)) };
  R.fibtt = (c, d, P, st, u) => { const [a, b, e] = P; if (!b) return; dashed(c, () => ln(c, a.x, a.y, b.x, b.y)); if (!e) return; const un = b.t - a.t || per(); [0, .382, .618, 1, 1.382, 1.618, 2, 2.618].forEach(f => { const x = tToX(e.t + un * f); ln(c, x, 0, x, u.H); txt(c, String(f), x + 3, 14, st.color) }) };
  R.fibfan = (c, d, P, st, u) => { const [a, b] = P; if (!b) return; dashed(c, () => ln(c, a.x, a.y, b.x, b.y)); [.25, .382, .5, .618, .75, 1].forEach((l, i) => { const q = { x: b.x, y: a.y + (b.y - a.y) * l }, [p0, p1] = u.far(a, q, false); c.strokeStyle = FCOL[i + 1] || st.color; ln(c, p0.x, p0.y, p1.x, p1.y); txt(c, String(l), q.x + 4, q.y, c.strokeStyle) }) };
  R.fibcirc = (c, d, P, st, u) => { const [a, b] = P; if (!b) return; const m = mid(a, b), r = Math.hypot(b.x - a.x, b.y - a.y) / 2; dashed(c, () => ln(c, a.x, a.y, b.x, b.y)); [.236, .382, .5, .618, .786, 1, 1.618].forEach((l, i) => { c.strokeStyle = FCOL[Math.min(i + 1, 6)]; c.beginPath(); c.arc(m.x, m.y, r * l, 0, 7); c.stroke() }) };
  R.fibspir = (c, d, P, st, u) => { const [a, b] = P; if (!b) return; const R0 = Math.hypot(b.x - a.x, b.y - a.y), an = Math.atan2(b.y - a.y, b.x - a.x), tm = 3.2 * Math.PI; c.beginPath();
    for (let t = 0; t <= tm; t += .05) { const r = R0 * Math.exp((t - tm) * Math.log(PHI) / (Math.PI / 2)), x = a.x + r * Math.cos(an + t - tm), y = a.y + r * Math.sin(an + t - tm); t ? c.lineTo(x, y) : c.moveTo(x, y) } c.stroke() };
  R.fibarc = (c, d, P, st, u) => { const [a, b] = P; if (!b) return; const D = Math.hypot(b.x - a.x, b.y - a.y), an = Math.atan2(a.y - b.y, a.x - b.x); dashed(c, () => ln(c, a.x, a.y, b.x, b.y));
    [.236, .382, .5, .618, .786, 1].forEach((l, i) => { c.strokeStyle = FCOL[i + 1] || st.color; c.beginPath(); c.arc(b.x, b.y, D * l, an - Math.PI / 2, an + Math.PI / 2); c.stroke() }) };
  R.fibwedge = (c, d, P, st, u) => { const [a, b, e] = P; if (!b) return; u.line(a, b); if (!e) return; u.line(a, e); const r = Math.hypot(b.x - a.x, b.y - a.y), a1 = Math.atan2(b.y - a.y, b.x - a.x), a2 = Math.atan2(e.y - a.y, e.x - a.x);
    [.236, .382, .5, .618, .786, 1, 1.618].forEach((l, i) => { c.strokeStyle = FCOL[Math.min(i + 1, 6)]; c.beginPath(); c.arc(a.x, a.y, r * l, a1, a2, ((a2 - a1 + 7 * Math.PI) % (2 * Math.PI)) > Math.PI); c.stroke() }) };
  R.pfan = (c, d, P, st, u) => { const [a, b, e] = P; if (!b) return; u.line(a, b); if (!e) return; u.line(b, e); [0, .25, .382, .5, .618, .75, 1].forEach((l, i) => { const q = { x: b.x + (e.x - b.x) * l, y: b.y + (e.y - b.y) * l }, [p0, p1] = u.far(a, q, false); c.strokeStyle = FCOL[Math.min(i, 6)]; ln(c, p0.x, p0.y, p1.x, p1.y) }) };
  const grid = (c, a, b, n, diag) => { const x0 = Math.min(a.x, b.x), y0 = Math.min(a.y, b.y), w = Math.abs(b.x - a.x), h = Math.abs(b.y - a.y); c.strokeRect(x0, y0, w, h); c.save(); c.globalAlpha = .6;
    for (let i = 1; i < n; i++) { ln(c, x0 + w * i / n, y0, x0 + w * i / n, y0 + h); ln(c, x0, y0 + h * i / n, x0 + w, y0 + h * i / n) } if (diag) { ln(c, x0, y0, x0 + w, y0 + h); ln(c, x0 + w, y0, x0, y0 + h) } c.restore() };
  R.gbox = (c, d, P, st) => { const [a, b] = P; if (!b) return; c.fillStyle = al(st.color, .06); c.fillRect(a.x, a.y, b.x - a.x, b.y - a.y); grid(c, a, b, 4, true) };
  R.gsq = (c, d, P, st) => { const [a, b] = P; if (!b) return; c.fillStyle = al(st.color, .06); c.fillRect(a.x, a.y, b.x - a.x, b.y - a.y); grid(c, a, b, 8, true) };
  R.gsqf = (c, d, P, st) => { const [a, b] = P; if (!b) return; const s = Math.max(Math.abs(b.x - a.x), Math.abs(b.y - a.y)), bb = { x: a.x + (b.x >= a.x ? s : -s), y: a.y + (b.y >= a.y ? s : -s) }; c.fillStyle = al(st.color, .06); c.fillRect(a.x, a.y, bb.x - a.x, bb.y - a.y); grid(c, a, bb, 8, true) };
  R.gfan = (c, d, P, st, u) => { const [a, b] = P; if (!b) return; [[8, "8x1"], [4, "4x1"], [3, "3x1"], [2, "2x1"], [1, "1x1"], [.5, "1x2"], [1 / 3, "1x3"], [.25, "1x4"], [.125, "1x8"]].forEach(([r, lb], i) => { const q = { x: b.x, y: a.y + (b.y - a.y) * r }, [p0, p1] = u.far(a, q, false); c.strokeStyle = r === 1 ? st.color : al(st.color, .65); ln(c, p0.x, p0.y, p1.x, p1.y);
    if (Math.abs(q.y - a.y) < 400) txt(c, lb, q.x + 3, q.y, st.color) }) };
  for (const k of Object.keys(PAT)) R[k] = (c, d, P, st, u) => { const cf = PAT[k], n = P.length; c.fillStyle = al(st.color, .1); cf.F.forEach(f => { if (f.every(i => P[i])) { poly(c, f.map(i => P[i]), true); c.fill() } });
    poly(c, P, false); c.stroke(); dashed(c, () => { c.globalAlpha = .7; sideLines(c, P, cf.D) }); P.forEach((q, i) => { const lb = cf.L[i]; if (lb) txt(c, lb, q.x + 4, q.y + (i && P[i - 1] && q.y > P[i - 1].y ? 14 : -6), st.color) }) };
  R.cyc = (c, d, P, st, u) => { const [a, b] = P; if (!b) return; const w = b.x - a.x || 30; for (let x = a.x - Math.ceil(a.x / Math.abs(w)) * Math.abs(w); x < u.W; x += Math.abs(w)) if (x >= -1) ln(c, x, 0, x, u.H) };
  R.tcyc = (c, d, P, st, u) => { const [a, b] = P; if (!b) return; const w = Math.abs(b.x - a.x) || 30, h = Math.max(20, Math.abs(b.y - a.y)), x0 = Math.min(a.x, b.x); for (let x = x0; x < u.W + w; x += w) { c.beginPath(); c.ellipse(x + w / 2, a.y, w / 2, h, 0, Math.PI, 0); c.stroke() } };
  R.sine = (c, d, P, st, u) => { const [a, b] = P; if (!b) return; const w = (b.x - a.x) || 30, amp = (b.y - a.y); c.beginPath(); for (let x = a.x - Math.abs(w) * 3; x < u.W + 2; x += 3) { const y = a.y + amp * Math.sin((x - a.x) / w * Math.PI); x === a.x - Math.abs(w) * 3 ? c.moveTo(x, y) : c.lineTo(x, y) } c.stroke() };
  R.fcast = (c, d, P, st, u) => { const [a, b] = P; if (!b) return; dashed(c, () => u.line(a, b)); const dp = b.p - a.p; c.save(); c.setLineDash([]); c.fillStyle = al(dp >= 0 ? "#2ebd85" : "#f6465d", .18); c.fillRect(a.x, Math.min(a.y, b.y), b.x - a.x, Math.abs(b.y - a.y)); c.restore();
    u.tag(c, `${dp >= 0 ? "+" : ""}${f2(dp)} (${(dp / a.p * 100).toFixed(2)}%)`, b.x + 6, b.y, dp >= 0 ? "#2ebd85" : "#f6465d") };
  const candles = (c, P, st, faded) => { const [a, b, e] = P; if (!b) { c.save(); c.setLineDash([3, 3]); c.strokeRect(a.x, 0, b ? 0 : 1, 1); c.restore(); return } const bs = barsBetween(a.t, b.t); if (!bs.length) return; if (!e) { c.save(); c.setLineDash([4, 3]); c.strokeRect(a.x, Math.min(a.y, b.y), b.x - a.x, Math.abs(b.y - a.y)); c.restore(); return }
    const w = bw(), base = bs[0].close, dy = e.p - base; bs.forEach((k, i) => { const x = e.x + i * w, up = k.close >= k.open, col = up ? "#2ebd85" : "#f6465d"; c.save(); c.globalAlpha = faded ? .5 : .85; c.strokeStyle = c.fillStyle = col; c.setLineDash([]); c.lineWidth = 1;
      const yh = Y(k.high + dy), yl = Y(k.low + dy), yo = Y(k.open + dy), yc = Y(k.close + dy); if (yh === null) { c.restore(); return } ln(c, x, yh, x, yl); c.fillRect(x - w * .35, Math.min(yo, yc), w * .7, Math.max(1, Math.abs(yc - yo))); c.restore() }) };
  R.barp = (c, d, P, st) => candles(c, P, st, false); R.ghost = (c, d, P, st) => candles(c, P, st, true);
  R.proj = (c, d, P, st, u) => { const [a, b, e] = P; if (!b) return; u.line(a, b); if (!e) return; u.line(b, e); dashed(c, () => u.line(a, e)); c.fillStyle = al(st.color, .1); poly(c, [a, b, e], true); c.fill(); const dp = e.p - a.p; txt(c, `${dp >= 0 ? "+" : ""}${f2(dp)}`, e.x + 6, e.y, st.color) };
  R.avwap = (c, d, P, st, u) => { const a = P[0], i0 = data.findIndex(k => k.time >= d.pts[0].t); if (i0 < 0) return; let sv = 0, sw = 0; c.beginPath(); let first = true;
    for (let i = i0; i < data.length; i++) { const k = data[i], w = k.volume || k.tick_volume || k.vol || 1; sv += (k.high + k.low + k.close) / 3 * w; sw += w; const x = tToX(k.time), y = Y(sv / sw); if (y === null) continue; first ? c.moveTo(x, y) : c.lineTo(x, y); first = false } c.stroke(); c.beginPath(); c.arc(a.x, a.y, 4, 0, 7); c.fill() };
  R.vprof = (c, d, P, st, u) => { const [a, b] = P; if (!b) return; const lo = Math.min(a.p, b.p), hi = Math.max(a.p, b.p), bs = barsBetween(a.t, b.t); const x0 = Math.min(a.x, b.x), W = Math.abs(b.x - a.x); c.save(); c.setLineDash([]); c.strokeStyle = al(st.color, .4); c.strokeRect(x0, Math.min(a.y, b.y), W, Math.abs(b.y - a.y));
    if (bs.length && hi > lo) { const N = 24, v = new Array(N).fill(0); bs.forEach(k => { const i = Math.min(N - 1, Math.max(0, Math.floor((k.close - lo) / (hi - lo) * N))); v[i] += k.volume || k.tick_volume || k.vol || 1 }); const mx = Math.max(...v), poc = v.indexOf(mx), sh = (hi - lo) / N;
      v.forEach((q, i) => { const y1 = Y(lo + sh * i), y2 = Y(lo + sh * (i + 1)); if (y1 === null || y2 === null) return; c.fillStyle = al(i === poc ? "#f0b90b" : st.color, i === poc ? .6 : .35); c.fillRect(x0, y2 + 1, q / mx * W * .6, Math.max(1, y1 - y2 - 1)) }) } c.restore() };
  R.prange = (c, d, P, st, u) => { const [a, b] = P; if (!b) return; const dp = b.p - a.p, up = dp >= 0, mc = up ? "#2962ff" : "#f6465d"; c.strokeStyle = mc; ln(c, a.x, a.y, a.x, b.y); ln(c, a.x - 8, a.y, a.x + 8, a.y); ln(c, a.x - 8, b.y, a.x + 8, b.y);
    u.tag(c, `${dp >= 0 ? "+" : ""}${f2(dp)} (${(dp / a.p * 100).toFixed(2)}%) ${Math.round(dp / POINT)} pts`, a.x + 10, (a.y + b.y) / 2, mc) };
  R.drange = (c, d, P, st, u) => { const [a, b] = P; if (!b) return; const s = Math.abs(b.t - a.t), bars = Math.round(Math.abs(tToL(b.t) - tToL(a.t))), dur = s >= 86400 ? (s / 86400).toFixed(1) + "d" : `${Math.floor(s / 3600)}h ${Math.round(s % 3600 / 60)}m`;
    c.strokeStyle = "#2962ff"; ln(c, a.x, a.y, b.x, a.y); ln(c, a.x, a.y - 8, a.x, a.y + 8); ln(c, b.x, a.y - 8, b.x, a.y + 8); u.tag(c, `${bars} bars, ${dur}`, (a.x + b.x) / 2 - 36, a.y - 14, "#2962ff") };
  R.dprange = (c, d, P, st, u) => { const [a, b] = P; if (!b) return; const dp = b.p - a.p, s = Math.abs(b.t - a.t), bars = Math.round(Math.abs(tToL(b.t) - tToL(a.t))), dur = s >= 86400 ? (s / 86400).toFixed(1) + "d" : `${Math.floor(s / 3600)}h ${Math.round(s % 3600 / 60)}m`, mc = dp >= 0 ? "#2962ff" : "#f6465d";
    c.fillStyle = al(mc, .12); c.fillRect(a.x, a.y, b.x - a.x, b.y - a.y); c.strokeStyle = mc; c.strokeRect(a.x, a.y, b.x - a.x, b.y - a.y); dashed(c, () => { const m = mid(a, b); ln(c, a.x, m.y, b.x, m.y); ln(c, m.x, a.y, m.x, b.y) });
    u.tag(c, `${dp >= 0 ? "+" : ""}${f2(dp)} (${(dp / a.p * 100).toFixed(2)}%)  ${bars} bars, ${dur}`, (a.x + b.x) / 2 - 80, Math.min(a.y, b.y) - 14, mc) };
  R.highlighter = (c, d, P, st) => { c.globalAlpha = .35; c.lineWidth = Math.max(10, st.width * 5); c.lineCap = "butt"; poly(c, P, false); c.stroke() };
  R.amark = (c, d, P, st) => { const [a, b] = P; if (!b) return; const an = Math.atan2(b.y - a.y, b.x - a.x), L = Math.hypot(b.x - a.x, b.y - a.y), hw = 10 + st.width * 2, hl = Math.min(L, 22), nx = -Math.sin(an), ny = Math.cos(an), bx = b.x - hl * Math.cos(an), by = b.y - hl * Math.sin(an);
    c.beginPath(); c.moveTo(a.x, a.y); c.lineTo(bx + nx * 3, by + ny * 3); c.lineTo(bx + nx * hw, by + ny * hw); c.lineTo(b.x, b.y); c.lineTo(bx - nx * hw, by - ny * hw); c.lineTo(bx - nx * 3, by - ny * 3); c.closePath(); c.fill() };
  const arrowShape = (dx, dy) => (c, d, P, st) => { const a = P[0], s = 11 + st.width * 3; c.save(); c.translate(a.x, a.y); c.rotate(Math.atan2(dy, dx) + Math.PI / 2); c.beginPath(); c.moveTo(0, 0); c.lineTo(s * .75, s * .9); c.lineTo(s * .3, s * .9); c.lineTo(s * .3, s * 2.1); c.lineTo(-s * .3, s * 2.1); c.lineTo(-s * .3, s * .9); c.lineTo(-s * .75, s * .9); c.closePath(); c.fill(); c.restore() };
  R.aup = arrowShape(0, -1); R.adn = arrowShape(0, 1); R.alf = arrowShape(-1, 0); R.art = arrowShape(1, 0);
  R.rrect = (c, d, P, st, u) => { const [a, b, e] = P; if (!b) return; if (!e) return u.line(a, b); const dx = b.x - a.x, dy = b.y - a.y, L = Math.hypot(dx, dy) || 1, nx = -dy / L, ny = dx / L, h = (e.x - a.x) * nx + (e.y - a.y) * ny;
    const Q = [a, b, { x: b.x + nx * h, y: b.y + ny * h }, { x: a.x + nx * h, y: a.y + ny * h }]; c.fillStyle = al(st.color, .15); poly(c, Q, true); c.fill(); c.stroke() };
  R.path = (c, d, P, st) => { poly(c, P, false); c.stroke(); const n = P.length; if (n > 1) { const a = P[n - 2], b = P[n - 1], an = Math.atan2(b.y - a.y, b.x - a.x), s = 9 + st.width; c.setLineDash([]); c.beginPath(); c.moveTo(b.x, b.y); c.lineTo(b.x - s * Math.cos(an - .45), b.y - s * Math.sin(an - .45)); c.lineTo(b.x - s * Math.cos(an + .45), b.y - s * Math.sin(an + .45)); c.closePath(); c.fill() } };
  R.circle = (c, d, P, st) => { const [a, b] = P; if (!b) return; const r = Math.hypot(b.x - a.x, b.y - a.y); c.fillStyle = al(st.color, .12); c.beginPath(); c.arc(a.x, a.y, r, 0, 7); c.fill(); c.stroke() };
  R.poly = (c, d, P, st) => { c.fillStyle = al(st.color, .15); poly(c, P, P.length > 2); c.fill(); c.stroke() };
  R.trian = (c, d, P, st) => { c.fillStyle = al(st.color, .15); poly(c, P, P.length > 2); c.fill(); c.stroke() };
  R.arc = (c, d, P, st) => { const [a, b, e] = P; if (!b) return; const k = e ? { x: 2 * e.x - (a.x + b.x) / 2, y: 2 * e.y - (a.y + b.y) / 2 } : mid(a, b); c.fillStyle = al(st.color, .1); c.beginPath(); c.moveTo(a.x, a.y); c.quadraticCurveTo(k.x, k.y, b.x, b.y); c.fill(); c.stroke() };
  R.curve = (c, d, P, st) => { const [a, b] = P; if (!b) return; const m = mid(a, b), dx = b.x - a.x, dy = b.y - a.y; c.beginPath(); c.moveTo(a.x, a.y); c.quadraticCurveTo(m.x - dy * .3, m.y + dx * .3, b.x, b.y); c.stroke() };
  R.dcurve = (c, d, P, st) => { const [a, b] = P; if (!b) return; const mx = (a.x + b.x) / 2; c.beginPath(); c.moveTo(a.x, a.y); c.bezierCurveTo(mx, a.y, mx, b.y, b.x, b.y); c.stroke() };
  R.emoji = (c, d, P) => { c.font = "26px 'Segoe UI Emoji','Apple Color Emoji',sans-serif"; c.textBaseline = "middle"; c.textAlign = "center"; c.fillText(d.text || "😀", P[0].x, P[0].y) };
  R.zoom = (c, d, P, st) => { const [a, b] = P; if (!b) return; c.setLineDash([4, 3]); c.fillStyle = al("#2962ff", .12); c.fillRect(a.x, a.y, b.x - a.x, b.y - a.y); c.strokeRect(a.x, a.y, b.x - a.x, b.y - a.y) };

  // ---- hit testing: line-like tools use segment distance (draw.js fallback); points / filled shapes use their own rules
  const near = (P, x, y, r) => Math.hypot(P[0].x - x, P[0].y - y) <= r ? 0 : 1e9, box = (P, x, y) => { const xs = P.map(q => q.x), ys = P.map(q => q.y); return x >= Math.min(...xs) - 5 && x <= Math.max(...xs) + 5 && y >= Math.min(...ys) - 5 && y <= Math.max(...ys) + 5 ? 0 : 1e9 };
  const inPoly = (P, x, y) => { let r = false; for (let i = 0, j = P.length - 1; i < P.length; j = i++) if ((P[i].y > y) !== (P[j].y > y) && x < (P[j].x - P[i].x) * (y - P[i].y) / (P[j].y - P[i].y) + P[i].x) r = !r; return r };
  const seg = (P, x, y, close) => { let m = 1e9; for (let i = 1; i < P.length; i++) m = Math.min(m, segD(x, y, P[i - 1], P[i])); if (close && P.length > 2) m = Math.min(m, segD(x, y, P[P.length - 1], P[0])); return m };
  HITX.cross = (d, P, x, y) => Math.min(Math.abs(x - P[0].x), Math.abs(y - P[0].y));
  for (const k of ["emoji", "aup", "adn", "alf", "art", "avwap"]) HITX[k] = (d, P, x, y) => near(P, x, y, k === "emoji" ? 16 : 18);
  for (const k of ["fibext", "fibch", "fibtime", "fibfan", "fibtt", "fibcirc", "fibspir", "fibarc", "fibwedge", "pfan", "gbox", "gsq", "gsqf", "gfan", "vprof", "drange", "dprange", "prange", "regr", "cyc", "tcyc", "sine", "fcast", "barp", "ghost", "flat", "disj", "pitchfork", "schiff", "mschiff", "ipitch"]) HITX[k] = (d, P, x, y) => box(P, x, y);
  for (const k of ["xabcd", "cypher", "hs", "abcd", "tri", "three", "e5", "e3", "e6", "ewxy", "ewxyxz", "path", "highlighter", "info", "tangle", "amark", "curve", "dcurve", "arc"]) HITX[k] = (d, P, x, y) => seg(P, x, y);
  for (const k of ["poly", "trian", "rrect", "proj"]) HITX[k] = (d, P, x, y) => (P.length > 2 && inPoly(P, x, y)) ? 0 : seg(P, x, y, true);
  HITX.circle = (d, P, x, y) => { if (!P[1]) return 1e9; const r = Math.hypot(P[1].x - P[0].x, P[1].y - P[0].y), q = Math.hypot(x - P[0].x, y - P[0].y); return q <= r ? 0 : q - r };

  // ---- alt shortcuts (as in the Exness terminal) + rebuild toolbar
  const KMAP = { t: "trend", h: "hline", j: "hray", v: "vline", c: "cross", f: "fib" };
  document.addEventListener("keydown", e => { const el = document.activeElement; if (el && /^(INPUT|SELECT|TEXTAREA)$/.test(el.tagName) || !e.altKey) return; const t = e.shiftKey && e.key.toLowerCase() === "r" ? "rect" : KMAP[e.key.toLowerCase()]; if (t) { e.preventDefault(); setTool(t) } });
  buildBar();
})();
