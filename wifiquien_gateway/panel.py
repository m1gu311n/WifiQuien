"""Panel web del gateway (para el móvil o cualquier navegador de la red local).

La página no contiene datos: los pide a la API con el token, que el usuario escribe y que se guarda solo en la
sesión del navegador (sessionStorage). Sin dependencias ni recursos externos.
"""

HTML = """<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>WifiQuién Gateway</title>
<style>
:root{--bg:#f4f6f8;--card:#fff;--text:#1d2733;--muted:#6b7785;--accent:#0f8f87;--bad:#c93c3c;--line:#e3e8ee}
@media (prefers-color-scheme: dark){:root{--bg:#10161d;--card:#18212b;--text:#e6edf3;--muted:#93a1b0;--line:#26323f}}
*{box-sizing:border-box}body{margin:0;font-family:system-ui,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--text)}
header{background:var(--accent);color:#fff;padding:14px 18px;font-weight:600;font-size:18px}
main{max-width:860px;margin:auto;padding:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px;margin-bottom:12px}
h2{font-size:15px;margin:0 0 10px}.muted{color:var(--muted);font-size:13px}
input,select,button{font:inherit;padding:9px 10px;border-radius:8px;border:1px solid var(--line);background:var(--card);color:var(--text)}
button{background:var(--accent);color:#fff;border-color:var(--accent);cursor:pointer}
button.ghost{background:transparent;color:var(--accent)}button.bad{background:var(--bad);border-color:var(--bad)}
table{width:100%;border-collapse:collapse;font-size:14px}td,th{text-align:left;padding:7px 4px;border-bottom:1px solid var(--line)}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}.row>*{flex:1 1 140px}
.err{color:var(--bad)}.ok{color:var(--accent)}
</style></head><body>
<header>WifiQuién Gateway</header>
<main>
<div class="card" id="login"><h2>Conectar</h2>
<p class="muted">Escribe el token del gateway (en el gateway: <code>wifiquien-gateway token</code>). Se guarda solo
mientras esta pestaña esté abierta.</p>
<div class="row"><input id="token" type="password" placeholder="Token" autocomplete="off"><button id="go">Entrar</button></div>
<p id="loginErr" class="err"></p></div>
<div id="app" hidden>
<div class="card"><h2>Estado</h2><div id="status" class="muted"></div></div>
<div class="card"><h2>Consumo por aparato</h2>
<p class="muted">Velocidad calculada entre dos lecturas (cada 10 s) y total desde que arrancó el gateway. Solo el
tráfico que pasa por el gateway.</p>
<table><thead><tr><th>Aparato</th><th>Bajada</th><th>Subida</th><th>Total</th><th></th></tr></thead><tbody id="usage"></tbody></table></div>
<div class="card"><h2>Bloquear o pausar</h2>
<div class="row"><input id="mac" placeholder="MAC (AA:BB:CC:DD:EE:FF)">
<select id="scope"><option value="pausa">Pausa de Internet</option><option value="internet">Sin Internet</option>
<option value="red_completa">Sin red</option></select>
<input id="minutes" type="number" min="1" max="43200" placeholder="Minutos (vacío = sin fin)">
<button id="block">Aplicar</button></div><p id="blockMsg" class="muted"></p></div>
<div class="card"><h2>Reglas activas</h2><table><thead><tr><th>MAC</th><th>Ámbito</th><th>Hasta</th><th>Estado</th><th></th></tr></thead>
<tbody id="rules"></tbody></table></div>
<div class="card"><h2>Horarios</h2><table><thead><tr><th>Nombre</th><th>MAC</th><th>Franja</th><th>Días</th></tr></thead>
<tbody id="schedules"></tbody></table></div>
<button class="ghost" id="logout">Salir</button>
</div></main>
<script src="/panel.js"></script></body></html>
"""

JS = r"""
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
"""
