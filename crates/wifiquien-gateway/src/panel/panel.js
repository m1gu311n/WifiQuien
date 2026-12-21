"use strict";
const $ = (id) => document.getElementById(id);
let token = sessionStorage.getItem("wq_token") || "";
let last = null;
const SCOPE = {internet: "Sin Internet", red_completa: "Sin red", pausa: "Pausa"};

async function api(method, path, body) {
  const r = await fetch("/api/v1" + path, {method, headers: {"Authorization": "Bearer " + token,
    "Content-Type": "application/json"}, body: body ? JSON.stringify(body) : undefined});
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || ("Error " + r.status));
  return data;
}
function cell(tr, text) { const td = document.createElement("td"); td.textContent = text; tr.appendChild(td); return td; }
function rate(bps) { if (bps == null) return "—"; const m = bps * 8 / 1e6; return m >= 1 ? m.toFixed(1) + " Mbit/s" : (m * 1000).toFixed(0) + " kbit/s"; }
function size(b) { return b >= 1e9 ? (b / 1e9).toFixed(2) + " GB" : (b / 1e6).toFixed(1) + " MB"; }

async function refresh() {
  try {
    const st = await api("GET", "/status");
    $("status").textContent = `v${st.version} · backend ${st.backend} · ${st.rules} reglas · ${st.schedules} horarios` +
      (st.problems.length ? " · Problemas: " + st.problems.join("; ") : "") +
      (st.accounting_problem ? " · " + st.accounting_problem : "");
    const u = await api("GET", "/usage");
    const now = Date.now(); const tb = $("usage"); tb.textContent = "";
    for (const d of u.devices) {
      const prev = last && last.map[d.ip]; const dt = last ? (now - last.at) / 1000 : 0;
      const tr = document.createElement("tr");
      cell(tr, (d.mac || "?") + " · " + d.ip);
      cell(tr, prev && dt > 0 ? rate(Math.max(0, d.down_bytes - prev.down_bytes) / dt) : "—");
      cell(tr, prev && dt > 0 ? rate(Math.max(0, d.up_bytes - prev.up_bytes) / dt) : "—");
      cell(tr, size(d.down_bytes + d.up_bytes));
      const td = cell(tr, "");
      if (d.mac) { const b = document.createElement("button"); b.className = "ghost"; b.textContent = "Pausar 1 h";
        b.onclick = () => doBlock(d.mac, "pausa", 60); td.appendChild(b); }
      tb.appendChild(tr);
    }
    if (!u.devices.length) { const tr = document.createElement("tr"); cell(tr, u.note || "Sin datos todavía."); tb.appendChild(tr); }
    last = {at: now, map: Object.fromEntries(u.devices.map(d => [d.ip, d]))};
    const r = await api("GET", "/rules"); const rb = $("rules"); rb.textContent = "";
    for (const x of r.rules.filter(x => x.scope)) {
      const tr = document.createElement("tr"); cell(tr, x.mac); cell(tr, SCOPE[x.scope] || x.scope);
      cell(tr, x.until ? x.until.replace("T", " ").slice(0, 16) : "—");
      const ok = (r.applied[x.mac] || []).includes(x.scope);
      const s = cell(tr, ok ? "Verificado" : "No cargado"); s.className = ok ? "ok" : "err";
      const td = cell(tr, ""); const b = document.createElement("button"); b.className = "bad"; b.textContent = "Quitar";
      b.onclick = async () => { await api("POST", "/unblock", {mac: x.mac}); refresh(); }; td.appendChild(b);
      rb.appendChild(tr);
    }
    const sb = $("schedules"); sb.textContent = "";
    for (const x of r.schedules) { const tr = document.createElement("tr"); cell(tr, x.name || "—"); cell(tr, x.mac);
      cell(tr, x.start + "–" + x.end); cell(tr, x.days || "todos"); sb.appendChild(tr); }
  } catch (e) {
    if (String(e.message).includes("token")) { logout(); $("loginErr").textContent = e.message; }
    else $("status").textContent = "Error: " + e.message;
  }
}
async function doBlock(mac, scope, minutes) {
  try {
    const body = {mac, scope}; if (minutes) body.minutes = minutes;
    const r = await api("POST", "/block", body);
    $("blockMsg").textContent = r.applied_ok ? "Aplicado." : "No se pudo aplicar: " + r.detail;
  } catch (e) { $("blockMsg").textContent = "Error: " + e.message; }
  refresh();
}
function logout() { token = ""; sessionStorage.removeItem("wq_token"); $("app").hidden = true; $("login").hidden = false; }
function start() { $("login").hidden = true; $("app").hidden = false; refresh(); }
$("go").onclick = () => { token = $("token").value.trim(); sessionStorage.setItem("wq_token", token); $("loginErr").textContent = ""; start(); };
$("block").onclick = () => doBlock($("mac").value.trim(), $("scope").value, parseInt($("minutes").value) || null);
$("logout").onclick = logout;
setInterval(() => { if (token) refresh(); }, 10000);
if (token) start();
