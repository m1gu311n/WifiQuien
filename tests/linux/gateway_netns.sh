#!/usr/bin/env bash
# Prueba REAL del WifiQuién Gateway con nftables en Linux, sin hardware: tres espacios de red aislados
# (network namespaces) unidos por cables virtuales (veth):
#
#   [cli] 10.10.0.2 ── veth ── 10.10.0.1 [gw] 10.20.0.1 ── veth ── 10.20.0.2 [inet]
#    aparato de la casa        el gateway (hace de router)          «Internet»
#
# El gateway corre de verdad (python -m wifiquien_gateway serve --backend nftables) dentro de [gw] y se le
# piden bloqueos por su API. Se comprueba con tráfico real (ping, iperf3) que cada regla hace lo que dice.
# No toca la red del equipo anfitrión: todo vive dentro de los namespaces y se borra al terminar.
#
# Uso (como root):  PY=/ruta/a/python3 bash tests/linux/gateway_netns.sh
set -uo pipefail

PY="${PY:-python3}"
MAC="aa:00:00:00:00:20"
MAC_UP="AA:00:00:00:00:20"
STATE="$(mktemp -d)"
LOG="$STATE/gateway.log"
REPORT="${GITHUB_STEP_SUMMARY:-/dev/null}"
FAILS=0
GW_PID=""

pass() { echo "✅ $1"; echo "| ✅ | $1 |" >> "$REPORT"; }
fail() { echo "❌ $1"; echo "| ❌ | $1 |" >> "$REPORT"; FAILS=$((FAILS + 1)); }
check() { local name="$1"; shift; if "$@"; then pass "$name"; else fail "$name"; fi; }
not() { ! "$@"; }

cleanup() {
  [ -n "$GW_PID" ] && kill "$GW_PID" 2>/dev/null
  for ns in cli gw inet; do ip netns del "$ns" 2>/dev/null; done
}
trap cleanup EXIT

# ---------------------------------------------------------------- red de laboratorio
cleanup
ip netns add cli; ip netns add gw; ip netns add inet
ip link add cli0 type veth peer name gwlan
ip link add gwwan type veth peer name inet0
ip link set cli0 netns cli;  ip link set gwlan netns gw
ip link set gwwan netns gw;  ip link set inet0 netns inet
ip -n cli link set cli0 address "$MAC"
ip -n cli addr add 10.10.0.2/24 dev cli0;  ip -n cli link set cli0 up;  ip -n cli link set lo up
ip -n gw addr add 10.10.0.1/24 dev gwlan;  ip -n gw link set gwlan up
ip -n gw addr add 10.20.0.1/24 dev gwwan;  ip -n gw link set gwwan up;  ip -n gw link set lo up
ip -n inet addr add 10.20.0.2/24 dev inet0; ip -n inet link set inet0 up; ip -n inet link set lo up
ip -n cli route add default via 10.10.0.1
ip -n inet route add 10.10.0.0/24 via 10.20.0.1
ip netns exec gw sysctl -qw net.ipv4.ip_forward=1

C() { ip netns exec cli "$@"; }
G() { ip netns exec gw "$@"; }
ping_inet() { C ping -c 2 -W 1 -q 10.20.0.2 >/dev/null 2>&1; }
ping_gw() { C ping -c 2 -W 1 -q 10.10.0.1 >/dev/null 2>&1; }

echo "## Gateway en Linux real (nftables, network namespaces)" >> "$REPORT"
echo "" >> "$REPORT"; echo "| | Prueba |" >> "$REPORT"; echo "|---|---|" >> "$REPORT"
G nft --version | sed 's/^/nftables: /'

check "Sin gateway, el cliente llega a «Internet»" ping_inet

# ---------------------------------------------------------------- arrancar el gateway
G env PYTHONPATH="$PWD" "$PY" -m wifiquien_gateway init --state-dir "$STATE" >/dev/null
TOKEN="$(G env PYTHONPATH="$PWD" "$PY" -m wifiquien_gateway token --state-dir "$STATE")"
check "check: el sistema cumple los requisitos" \
  G env PYTHONPATH="$PWD" "$PY" -m wifiquien_gateway check --backend nftables --lan-if gwlan

start_gw() {
  # sin pasar por la función G: así $! es el PID del propio Python (ip netns exec y env hacen exec)
  ip netns exec gw env PYTHONPATH="$PWD" "$PY" -m wifiquien_gateway serve --backend nftables --lan-if gwlan \
    --listen 10.10.0.1 --port 8787 --state-dir "$STATE" >>"$LOG" 2>&1 &
  GW_PID=$!
  for _ in $(seq 1 50); do
    G curl -s -o /dev/null "http://10.10.0.1:8787/" && return 0
    sleep 0.2
  done
  return 1
}
api() {  # api MÉTODO RUTA [JSON]
  G curl -s -X "$1" -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
    ${3:+-d "$3"} "http://10.10.0.1:8787/api/v1$2"
}
jget() { "$PY" -c "import json,sys; d=json.load(sys.stdin); print(eval(sys.argv[1], {}, {'d': d}))" "$1"; }

check "El gateway arranca y sirve el panel web" start_gw
STATUS="$(api GET /status)"; echo "estado: $STATUS"
check "Estado: backend nftables" test "$(echo "$STATUS" | jget 'd["backend"]')" = "nftables"
check "Estado: contadores por aparato activos" test "$(echo "$STATUS" | jget 'd["accounting"]')" = "True"
check "La API rechaza peticiones sin token" \
  test "$(G curl -s -o /dev/null -w '%{http_code}' http://10.10.0.1:8787/api/v1/status)" = "401"
check "El panel web no lleva el token" not G sh -c "curl -s http://10.10.0.1:8787/ http://10.10.0.1:8787/panel.js | grep -q '$TOKEN'"

# ---------------------------------------------------------------- consumo por aparato
C ping -c 5 -s 1000 -q 10.20.0.2 >/dev/null 2>&1
USAGE="$(api GET /usage)"; echo "uso: $USAGE"
UP="$(echo "$USAGE" | jget '[x for x in d["devices"] if x["ip"]=="10.10.0.2"][0]["up_bytes"]' 2>/dev/null || echo 0)"
DOWN="$(echo "$USAGE" | jget '[x for x in d["devices"] if x["ip"]=="10.10.0.2"][0]["down_bytes"]' 2>/dev/null || echo 0)"
UMAC="$(echo "$USAGE" | jget '[x for x in d["devices"] if x["ip"]=="10.10.0.2"][0]["mac"]' 2>/dev/null || echo none)"
check "Consumo: subida contada (5 pings de 1000 B ≥ 5000 B, medido $UP B)" test "${UP:-0}" -ge 5000
check "Consumo: bajada contada (respuestas ≥ 5000 B, medido $DOWN B)" test "${DOWN:-0}" -ge 5000
check "Consumo: la IP se traduce a la MAC del aparato ($UMAC)" test "$UMAC" = "$MAC_UP"

# ---------------------------------------------------------------- bloqueo de Internet
R="$(api POST /block "{\"mac\":\"$MAC\",\"scope\":\"internet\",\"name\":\"prueba\"}")"; echo "bloqueo: $R"
check "Bloqueo de Internet: la API dice que se aplicó" test "$(echo "$R" | jget 'd["applied_ok"]')" = "True"
check "Bloqueo de Internet: el cliente YA NO llega a «Internet»" not ping_inet
check "Bloqueo de Internet: el cliente sigue llegando al gateway (red local)" ping_gw
check "Bloqueo de Internet: /verify lee la regla cargada en nftables" \
  test "$(api GET "/verify/$MAC" | jget 'd["verified"]')" = "True"
UP2="$(api GET /usage | jget '[x for x in d["devices"] if x["ip"]=="10.10.0.2"][0]["up_bytes"]' 2>/dev/null || echo 0)"
check "Consumo: los contadores se conservan al reaplicar reglas ($UP → $UP2)" test "${UP2:-0}" -ge "${UP:-0}"

# alguien borra las reglas a mano con el gateway en marcha: debe notarlo y reaplicarlas (bucle de 30 s)
G nft delete table inet wifiquien
check "Tras borrar la tabla a mano, el cliente vuelve a tener Internet" ping_inet
echo "Esperando a que el gateway note que faltan sus reglas (hasta 45 s)…"
OK=1; for _ in $(seq 1 15); do sleep 3; if ! ping_inet; then OK=0; break; fi; done
check "El gateway nota que borraron sus reglas y las reaplica solo" test "$OK" = 0

# reinicio real del gateway: las reglas guardadas se vuelven a cargar al arrancar
stop_gw() {
  kill "$GW_PID" 2>/dev/null; wait "$GW_PID" 2>/dev/null; GW_PID=""
  pkill -f "wifiquien_gateway serve" 2>/dev/null; sleep 1
  ! G curl -s -o /dev/null --max-time 2 "http://10.10.0.1:8787/"
}
check "El gateway se detiene de verdad (el puerto queda libre)" stop_gw
G nft delete table inet wifiquien 2>/dev/null
check "Con el gateway parado y sin tabla, el cliente tiene Internet" ping_inet
check "El gateway vuelve a arrancar" start_gw
check "Es un proceso nuevo (el registro muestra dos arranques)" test "$(grep -c 'Escuchando en' "$LOG")" = 2
check "Tras reiniciar, el bloqueo guardado se reaplica solo" not ping_inet

api POST /unblock "{\"mac\":\"$MAC\"}" >/dev/null
check "Desbloqueo: el cliente vuelve a llegar a «Internet»" ping_inet
check "Desbloqueo: /verify ya no encuentra regla" test "$(api GET "/verify/$MAC" | jget 'd["applied"]')" = "[]"

# ---------------------------------------------------------------- red completa
api POST /block "{\"mac\":\"$MAC\",\"scope\":\"red_completa\"}" >/dev/null
check "Red completa: sin «Internet»" not ping_inet
check "Red completa: tampoco llega al gateway" not ping_gw
api POST /unblock "{\"mac\":\"$MAC\"}" >/dev/null
check "Red completa retirada: todo vuelve" ping_inet

# ---------------------------------------------------------------- límite de velocidad
ip netns exec inet iperf3 -s -D -1 >/dev/null 2>&1; sleep 0.5
FREE="$(C iperf3 -c 10.20.0.2 -t 3 -J 2>/dev/null | jget 'int(d["end"]["sum_sent"]["bits_per_second"])' || echo 0)"
api POST /limit "{\"mac\":\"$MAC\",\"kbit\":800}" >/dev/null
ip netns exec inet iperf3 -s -D -1 >/dev/null 2>&1; sleep 0.5
LIM="$(C iperf3 -c 10.20.0.2 -t 5 -J 2>/dev/null | jget 'int(d["end"]["sum_received"]["bits_per_second"])' || echo 0)"
echo "iperf3 sin límite: $FREE bit/s; con límite de 800 kbit/s: $LIM bit/s"
check "Límite: sin límite pasan más de 10 Mbit/s (medido $((FREE / 1000000)) Mbit/s)" test "${FREE:-0}" -gt 10000000
check "Límite de 800 kbit/s: llegan menos de 1,2 Mbit/s (medido $((LIM / 1000)) kbit/s)" \
  test "${LIM:-0}" -gt 0 -a "${LIM:-0}" -lt 1200000
api POST /limit "{\"mac\":\"$MAC\",\"kbit\":null}" >/dev/null

# ---------------------------------------------------------------- pausa temporal (caduca sola)
api POST /block "{\"mac\":\"$MAC\",\"scope\":\"pausa\",\"minutes\":1}" >/dev/null
check "Pausa de 1 minuto: sin «Internet» al empezar" not ping_inet
echo "Esperando a que caduque la pausa (hasta 100 s)…"
OK=1; for _ in $(seq 1 50); do sleep 2; if ping_inet; then OK=0; break; fi; done
check "Pausa de 1 minuto: se retira sola al caducar" test "$OK" = 0

# ---------------------------------------------------------------- fin
echo "" >> "$REPORT"
G nft list ruleset > "$STATE/ruleset.txt" 2>&1
echo "---- registro del gateway ----"; tail -n 40 "$LOG"
echo "---- tablas nftables al terminar ----"; cat "$STATE/ruleset.txt"
if [ "$FAILS" -gt 0 ]; then
  echo "**$FAILS prueba(s) fallida(s).**" >> "$REPORT"; echo "FALLOS: $FAILS"; exit 1
fi
echo "**Todo correcto.**" >> "$REPORT"; echo "Todo correcto."
