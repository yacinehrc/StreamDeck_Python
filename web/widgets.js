/* =====================================================================
   StreamDeck Python — widgets (météo, température, stats PC, minuteur…)
   Inspiré des tableaux de bord type PhoneBox. Vanilla JS, licence MIT.
   ===================================================================== */
"use strict";
(function () {
  const TYPES = ["weather", "temp", "stat", "timer", "stopwatch", "countdown", "note", "counter", "battery"];
  const DATA = { weather: null, stats: null, battery: null };
  const timers = {};      // id -> { state: idle|run|pause, phase: work|break, endAt, left }
  const chronos = {};     // id -> { running, startAt, acc }
  const JOURS_C = ["dim.", "lun.", "mar.", "mer.", "jeu.", "ven.", "sam."];
  const JOURS = ["dimanche", "lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi"];
  const MOIS_C = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
  const pad = n => String(n).padStart(2, "0");
  const esc = s => String(s == null ? "" : s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const ls = {
    get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* ignoré */ } },
  };

  // ------------------------------------------------------------ icônes météo (SVG couleur)
  const SUN = (cx, cy, r) => {
    let rays = "";
    for (let i = 0; i < 8; i++) {
      const a = i * Math.PI / 4, x1 = cx + Math.cos(a) * (r + 4), y1 = cy + Math.sin(a) * (r + 4);
      const x2 = cx + Math.cos(a) * (r + 9), y2 = cy + Math.sin(a) * (r + 9);
      rays += `<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}"/>`;
    }
    return `<g stroke="#FFC83D" stroke-width="3.4" stroke-linecap="round">${rays}</g><circle cx="${cx}" cy="${cy}" r="${r}" fill="#FFC83D"/>`;
  };
  const MOON = (dx, dy, s) => `<path transform="translate(${dx} ${dy}) scale(${s})" d="M36 10a20 20 0 1 0 18 28A16 16 0 1 1 36 10z" fill="#F2E6A8"/>`;
  const CLOUD = (fill, dx, dy, s) => `<path transform="translate(${dx} ${dy}) scale(${s})" d="M17 50h31a11 11 0 0 0 1.5-21.9A15 15 0 0 0 21 25a12.5 12.5 0 0 0-4 25z" fill="${fill}"/>`;
  const RAIN = `<g stroke="#4FA3FF" stroke-width="3.4" stroke-linecap="round"><path d="M24 50l-3 7M34 50l-3 7M44 50l-3 7"/></g>`;
  const SNOW = `<g fill="#FFFFFF"><circle cx="23" cy="53" r="2.6"/><circle cx="33" cy="58" r="2.6"/><circle cx="43" cy="53" r="2.6"/></g>`;
  const BOLT = `<path d="M35 40l-8 12h6l-3 10 11-14h-6l4-8z" fill="#FFD23D"/>`;
  const FOG = `<g stroke="#B7C0D0" stroke-width="3.4" stroke-linecap="round"><path d="M14 50h36M18 57h30"/></g>`;
  function wxIcon(code, day) {
    let body;
    const sky = day === false ? MOON(14, 2, .55) : SUN(22, 20, 9);
    if (code === 0) body = day === false ? MOON(6, 4, 1) : SUN(32, 32, 13);
    else if (code === 1 || code === 2) body = sky + CLOUD(code === 1 ? "#F1F4FA" : "#E4E9F2", 6, 4, .95);
    else if (code === 3) body = CLOUD("#AEB7C8", -2, -4, .85) + CLOUD("#E4E9F2", 6, 6, .9);
    else if (code === 45 || code === 48) body = CLOUD("#CED5E2", 4, -8, .95) + FOG;
    else if ([95, 96, 99].indexOf(code) >= 0) body = CLOUD("#7E889C", 4, -10, .95) + BOLT;
    else if ([71, 73, 75, 77, 85, 86].indexOf(code) >= 0) body = CLOUD("#E4E9F2", 4, -10, .95) + SNOW;
    else if (code >= 51) body = (code >= 80 && day !== false ? SUN(20, 14, 7) : "") + CLOUD("#D5DCE8", 4, -10, .95) + RAIN;
    else body = CLOUD("#E4E9F2", 4, 4, .9);
    return `<svg viewBox="0 0 64 64" class="wx">${body}</svg>`;
  }

  // ------------------------------------------------------------ outils
  function sizeOf(t, cols) {
    const w = Math.min(t.span || 1, cols || 8), hh = t.rows || 1;
    if (w >= 2 && hh >= 2) return "b";
    if (w >= 2) return "w";
    if (hh >= 2) return "t";
    return "s";
  }
  function deg(v) { return v == null ? "–" : Math.round(v) + "°"; }
  function ring(pct, color, inner) {
    const r = 42, c = 2 * Math.PI * r, p = Math.max(0, Math.min(100, pct || 0));
    return `<div class="wring"><svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="${r}" class="rbg"/>` +
      `<circle cx="50" cy="50" r="${r}" class="rfg" style="stroke:${color};stroke-dasharray:${(c * p / 100).toFixed(1)} ${c.toFixed(1)}"/></svg>` +
      `<div class="rin">${inner}</div></div>`;
  }
  function levelColor(p, accent) { return p >= 90 ? "#ff4d4d" : p >= 75 ? "#ff9f1a" : accent; }
  function speed(b) {
    if (b == null) return "–";
    if (b >= 1048576) return (b / 1048576).toFixed(1) + " Mo/s";
    if (b >= 1024) return Math.round(b / 1024) + " Ko/s";
    return b + " o/s";
  }
  function fmtDur(ms, tenths) {
    ms = Math.max(0, ms);
    const tot = Math.floor(ms / 1000), hh = Math.floor(tot / 3600), m = Math.floor(tot / 60) % 60, s = tot % 60;
    const base = (hh ? hh + ":" + pad(m) : pad(m)) + ":" + pad(s);
    return tenths ? base + "." + Math.floor((ms % 1000) / 100) : base;
  }
  function beep() {
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      const ctx = beep.ctx || (beep.ctx = new AC());
      [0, .25, .5].forEach(d => {
        const o = ctx.createOscillator(), g = ctx.createGain();
        o.frequency.value = 880; o.connect(g); g.connect(ctx.destination);
        g.gain.setValueAtTime(.25, ctx.currentTime + d);
        g.gain.exponentialRampToValueAtTime(.001, ctx.currentTime + d + .2);
        o.start(ctx.currentTime + d); o.stop(ctx.currentTime + d + .22);
      });
    } catch (e) { /* audio indisponible */ }
    if (navigator.vibrate) { try { navigator.vibrate([200, 100, 200]); } catch (e) { /* ignoré */ } }
  }

  // ------------------------------------------------------------ rendus
  function rWeather(t, size) {
    const w = DATA.weather;
    if (!w) return `<div class="wcol">${wxIcon(2, true)}<div class="wsub">Chargement…</div></div>`;
    if (!w.ok) return `<div class="wcol">${wxIcon(3, true)}<div class="wsub">${esc(w.error || "Météo indisponible")}</div></div>`;
    const c = w.current, d0 = w.days[0] || {};
    const minmax = `<span class="wmax">↑ ${deg(d0.tmax)}</span> <span class="wmin">↓ ${deg(d0.tmin)}</span>`;
    if (size === "s") {
      return `<div class="wcol"><div class="wico">${wxIcon(c.code, c.is_day)}</div><div class="wbig">${deg(c.temp)}</div>` +
        `<div class="wsub">${esc(t.label || w.place)}</div></div>`;
    }
    const head = `<div class="wrow"><div class="wico l">${wxIcon(c.code, c.is_day)}</div><div class="wcolL">` +
      `<div class="wbig">${deg(c.temp)}</div><div class="wtxt">${esc(c.label)}</div><div class="wtxt">${minmax}</div></div></div>`;
    if (size === "w") return head + `<div class="wplace">${esc(w.place)}</div>`;
    if (size === "t") {
      return `<div class="wcol"><div class="wico">${wxIcon(c.code, c.is_day)}</div><div class="wbig">${deg(c.temp)}</div>` +
        `<div class="wtxt">${esc(c.label)}</div><div class="wtxt">${minmax}</div><div class="wplace">${esc(w.place)}</div></div>`;
    }
    const days = w.days.slice(1, 6).map(d => {
      const dt = new Date(d.date + "T12:00:00");
      return `<div class="wday"><div>${JOURS_C[dt.getDay()]}</div><div class="wdi">${wxIcon(d.code, true)}</div>` +
        `<div><b>${deg(d.tmax)}</b> <span class="wmin">${deg(d.tmin)}</span></div></div>`;
    }).join("");
    const extra = `<div class="wextra">Ressenti ${deg(c.feels)} · 💧 ${c.humidity == null ? "–" : c.humidity + "%"} · 💨 ${c.wind == null ? "–" : Math.round(c.wind) + " km/h"}` +
      (d0.sunrise ? ` · ☀️ ${d0.sunrise} – ${d0.sunset}` : "") + `</div>`;
    return `<div class="wtop"><div class="wplace">${esc(w.place)}</div><div class="wupd">maj ${esc(w.updated)}</div></div>` +
      head + extra + `<div class="wdays">${days}</div>`;
  }
  function rTemp(t) {
    const w = DATA.weather;
    if (!w || !w.ok) return `<div class="wcol"><div class="wbig">–°</div><div class="wsub">${esc(t.label || "Température")}</div></div>`;
    const c = w.current;
    return `<div class="wcol"><div class="wbig xl">${deg(c.temp)}</div><div class="wtxt">Ressenti ${deg(c.feels)}</div>` +
      `<div class="wsub">${esc(t.label || w.place)}${c.humidity != null ? " · 💧" + c.humidity + "%" : ""}</div></div>`;
  }
  function rStat(t, cfg) {
    const s = DATA.stats, accent = cfg.theme.accent, label = esc(t.label);
    if (!s) return `<div class="wcol">${ring(0, accent, "–")}<div class="wsub">${label || "Stats PC"}</div></div>`;
    const m = t.metric || "cpu";
    if (m === "net") {
      return `<div class="wcol"><div class="wnet"><div><span class="ar dn">↓</span> ${speed(s.down)}</div>` +
        `<div><span class="ar up">↑</span> ${speed(s.up)}</div></div><div class="wsub">${label || "Réseau"}</div></div>`;
    }
    let pct, sub;
    if (m === "cpu") { pct = s.cpu; sub = "utilisation"; }
    else if (m === "ram") { pct = s.ram; sub = s.ramUsed + " / " + s.ramTotal + " Go"; }
    else if (m === "disk") { pct = s.disk; sub = s.diskFree + " Go libres"; }
    else {
      if (!s.battery) return `<div class="wcol">${ring(0, accent, "–")}<div class="wsub">${label || "Batterie PC"} · aucune</div></div>`;
      pct = s.battery.percent; sub = s.battery.plugged ? "⚡ secteur" : "sur batterie";
    }
    const col = m === "pcbattery" ? (pct <= 15 ? "#ff4d4d" : accent) : levelColor(pct, accent);
    return `<div class="wcol">${ring(pct, col, `<b>${pct}</b><small>%</small>`)}<div class="wsub">${label}</div>` +
      `<div class="wmini">${sub}</div></div>`;
  }
  function timerLeft(t) {
    const st = timers[t.id];
    const full = (st && st.phase === "break" ? t.breakMinutes : t.minutes) * 60000;
    if (!st || st.state === "idle") return { left: t.minutes * 60000, full: t.minutes * 60000, st };
    return { left: st.state === "run" ? st.endAt - Date.now() : st.left, full, st };
  }
  function rTimer(t, cfg) {
    const o = timerLeft(t), st = o.st;
    const pct = o.full ? 100 * o.left / o.full : 0;
    const phase = st && st.phase === "break" ? "Pause" : (t.breakMinutes > 0 ? "Travail" : "");
    const state = !st || st.state === "idle" ? "toucher pour démarrer" : st.state === "pause" ? "en pause" : phase;
    const col = st && st.phase === "break" ? "#38d27a" : cfg.theme.accent;
    return `<div class="wcol">${ring(pct, col, `<b class="tnum">${fmtDur(o.left)}</b>`)}` +
      `<div class="wsub">${esc(t.label)}</div><div class="wmini">${state}</div></div>`;
  }
  function rStopwatch(t) {
    const c = chronos[t.id] || { running: false, acc: 0 };
    const ms = c.acc + (c.running ? Date.now() - c.startAt : 0);
    return `<div class="wcol"><div class="wbig tnum">${fmtDur(ms, true)}</div><div class="wsub">${esc(t.label)}</div>` +
      `<div class="wmini">${c.running ? "en cours" : ms ? "arrêté · appui long : zéro" : "toucher pour démarrer"}</div></div>`;
  }
  function rCountdown(t) {
    if (!t.date) return `<div class="wcol"><div class="wbig">J-?</div><div class="wsub">${esc(t.label)}</div><div class="wmini">date à choisir</div></div>`;
    const today = new Date(); today.setHours(0, 0, 0, 0);
    const target = new Date(t.date + "T00:00:00");
    const days = Math.round((target - today) / 86400000);
    const big = days > 0 ? "J-" + days : days === 0 ? "Jour J" : "+" + (-days) + " j";
    return `<div class="wcol"><div class="wbig">${big}</div><div class="wsub">${esc(t.label)}</div>` +
      `<div class="wmini">${target.getDate()} ${MOIS_C[target.getMonth()]} ${target.getFullYear()}</div></div>`;
  }
  function rNote(t) {
    const txt = t.text || "";
    const cls = txt.length > 90 ? "xs" : txt.length > 40 ? "sm" : "";
    return `<div class="wnote ${cls}">${esc(txt) || "<i>Note vide</i>"}</div>` + (t.label ? `<div class="wmini">${esc(t.label)}</div>` : "");
  }
  function rCounter(t) {
    const v = parseInt(ls.get("deck_counter_" + t.id) || "0", 10);
    return `<div class="wcol"><div class="wbig xl tnum">${v}</div><div class="wsub">${esc(t.label)}</div><div class="wmini">+1 · appui long : zéro</div></div>`;
  }
  function rBattery(t, cfg) {
    const b = DATA.battery;
    if (!b) return `<div class="wcol">${ring(0, cfg.theme.accent, "–")}<div class="wsub">${esc(t.label)}</div><div class="wmini">non disponible</div></div>`;
    const p = Math.round(b.level * 100);
    return `<div class="wcol">${ring(p, p <= 15 ? "#ff4d4d" : "#38d27a", `<b>${p}</b><small>%</small>`)}` +
      `<div class="wsub">${esc(t.label)}</div><div class="wmini">${b.charging ? "⚡ en charge" : "sur batterie"}</div></div>`;
  }
  function rAnalog(t) {
    const d = new Date(), hh = d.getHours() % 12, m = d.getMinutes(), s = d.getSeconds();
    const ah = (hh + m / 60) * 30, am = (m + s / 60) * 6, as = s * 6;
    let ticks = "";
    for (let i = 0; i < 12; i++) ticks += `<line x1="50" y1="7" x2="50" y2="${i % 3 ? 11 : 15}" transform="rotate(${i * 30} 50 50)"/>`;
    return `<svg viewBox="0 0 100 100" class="analog"><circle cx="50" cy="50" r="46" class="face"/><g class="ticks">${ticks}</g>` +
      `<line x1="50" y1="50" x2="50" y2="27" class="hh" transform="rotate(${ah} 50 50)"/>` +
      `<line x1="50" y1="50" x2="50" y2="16" class="mh" transform="rotate(${am} 50 50)"/>` +
      `<line x1="50" y1="56" x2="50" y2="12" class="sh" transform="rotate(${as} 50 50)"/><circle cx="50" cy="50" r="3" class="hub"/></svg>`;
  }
  function rDate(t) {
    const d = new Date();
    return `<div class="wcol"><div class="wsub up">${JOURS[d.getDay()]}</div><div class="wbig xl">${d.getDate()}</div>` +
      `<div class="wsub">${MOIS_C[d.getMonth()]} ${d.getFullYear()}</div></div>`;
  }

  function isWidget(t) { return TYPES.indexOf(t.type) >= 0 || (t.type === "clock" && t.style && t.style !== "digital"); }
  function render(el, t, cfg, cols) {
    const size = sizeOf(t, cols);
    el.classList.add("widget", "ws-" + size);
    let html = "";
    switch (t.type) {
      case "weather": html = rWeather(t, size); break;
      case "temp": html = rTemp(t); break;
      case "stat": html = rStat(t, cfg); break;
      case "timer": html = rTimer(t, cfg); break;
      case "stopwatch": html = rStopwatch(t); break;
      case "countdown": html = rCountdown(t); break;
      case "note": html = rNote(t); break;
      case "counter": html = rCounter(t); break;
      case "battery": html = rBattery(t, cfg); break;
      case "clock": html = t.style === "analog" ? rAnalog(t) : rDate(t); break;
    }
    el.innerHTML = html;
  }
  function refreshAll(root, cfg, find, cols) {
    root.querySelectorAll(".widget").forEach(el => {
      const t = find(el.dataset.id);
      if (t) render(el, t, cfg, cols);
    });
  }

  // ------------------------------------------------------------ interactions
  function tick() {
    for (const id in timers) {
      const st = timers[id];
      if (st.state !== "run" || Date.now() < st.endAt) continue;
      const t = st.tile;
      beep();
      if (t.breakMinutes > 0) {                       // Pomodoro : on enchaîne travail / pause
        st.phase = st.phase === "work" ? "break" : "work";
        st.endAt = Date.now() + (st.phase === "break" ? t.breakMinutes : t.minutes) * 60000;
        if (window.deckToast) window.deckToast(st.phase === "break" ? "☕ Pause !" : "💪 Au travail !");
      } else {
        st.state = "idle";
        if (window.deckToast) window.deckToast("⏰ " + (t.label || "Minuteur") + " terminé");
      }
    }
  }
  function tap(t) {
    if (t.type === "timer") {
      const st = timers[t.id];
      if (!st || st.state === "idle") timers[t.id] = { state: "run", phase: "work", endAt: Date.now() + t.minutes * 60000, tile: t };
      else if (st.state === "run") { st.left = st.endAt - Date.now(); st.state = "pause"; }
      else { st.endAt = Date.now() + st.left; st.state = "run"; st.tile = t; }
      return true;
    }
    if (t.type === "stopwatch") {
      const c = chronos[t.id] || (chronos[t.id] = { running: false, acc: 0 });
      if (c.running) { c.acc += Date.now() - c.startAt; c.running = false; }
      else { c.startAt = Date.now(); c.running = true; }
      return true;
    }
    if (t.type === "counter") {
      const k = "deck_counter_" + t.id;
      ls.set(k, String(parseInt(ls.get(k) || "0", 10) + 1));
      return true;
    }
    if (t.type === "weather" || t.type === "temp") { loadWeather(true); return true; }
    return isWidget(t);
  }
  function longPress(t) {
    if (t.type === "timer") { delete timers[t.id]; return true; }
    if (t.type === "stopwatch") { delete chronos[t.id]; return true; }
    if (t.type === "counter") { ls.set("deck_counter_" + t.id, "0"); return true; }
    return false;
  }
  const hasLongPress = t => ["timer", "stopwatch", "counter"].indexOf(t.type) >= 0;

  // ------------------------------------------------------------ données
  let lastWeather = 0;
  async function loadWeather(force) {
    if (!force && Date.now() - lastWeather < 5 * 60000) return;
    lastWeather = Date.now();
    try {
      const r = await fetch("/api/weather", { cache: "no-store" });
      DATA.weather = await r.json();
    } catch (e) { DATA.weather = { ok: false, error: "PC injoignable" }; }
  }
  function initBattery() {
    if (!navigator.getBattery) return;
    navigator.getBattery().then(b => {
      const upd = () => { DATA.battery = { level: b.level, charging: b.charging }; };
      upd();
      b.addEventListener("levelchange", upd);
      b.addEventListener("chargingchange", upd);
    }).catch(() => { /* non supporté */ });
  }
  initBattery();

  window.W = { TYPES, DATA, isWidget, render, refreshAll, tap, longPress, hasLongPress, tick, loadWeather, wxIcon };
})();
