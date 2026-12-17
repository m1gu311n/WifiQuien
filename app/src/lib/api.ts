// Puente con el núcleo en Rust: cada función llama a un comando de Tauri.
import { invoke } from '@tauri-apps/api/core'
import { listen, type UnlistenFn } from '@tauri-apps/api/event'

export interface Device {
  key: string
  network: string
  mac: string | null
  ip: string | null
  hostname: string | null
  vendor: string | null
  alias: string | null
  known: boolean
  first_seen: string
  last_seen: string
  is_gateway: boolean
  is_self: boolean
  open_ports: number[] | null
  ports_checked_at: string | null
  notes: string | null
  room: string | null
  tags: string[]
  trust: string | null
  owner: string | null
  critical: boolean
  watch: boolean
  is_new: boolean
  online: boolean
  // calculados en Rust
  name: string
  type_id: string
  type_label: string
  user_type: string | null
  auto_type: string | null
  icon: string
  private_mac: boolean
  seen_ago: string
}

export interface NetworkInfo {
  ip: string
  network: string
  interface: string | null
}

export interface ScanSummary {
  network: string
  devices: Device[]
  new_count: number
}

export interface HistoryEvent {
  at: string
  kind: string
  key: string
  name: string
  ip: string | null
  device_type: string
  detail: string | null
}

export interface PortInfo {
  port: number
  service: string
  explanation: string
  risk: 'ok' | 'ojo' | 'riesgo'
}

export interface TypeOption {
  id: string
  icon: string
  label: string
}

export const api = {
  version: () => invoke<string>('app_version'),
  networkInfo: () => invoke<NetworkInfo>('network_info'),
  scan: () => invoke<ScanSummary>('scan'),
  devices: () => invoke<Device[]>('devices'),
  events: (limit = 200) => invoke<HistoryEvent[]>('events', { limit }),
  historyEvents: (since: string | null, until: string | null, kind: string | null, text: string) =>
    invoke<HistoryEvent[]>('history_events', { since, until, kind, text }),
  exportEventsCsv: (events: HistoryEvent[], path: string) => invoke<number>('export_events_csv', { events, path }),
  rename: (key: string, alias: string) => invoke<boolean>('rename_device', { key, alias }),
  setKnown: (key: string, known: boolean) => invoke<boolean>('set_known', { key, known }),
  setType: (key: string, typeId: string | null) => invoke<boolean>('set_type', { key, typeId }),
  deviceTypes: () => invoke<TypeOption[]>('device_types'),
  checkPorts: (key: string) => invoke<PortInfo[]>('check_ports', { key }),
  getSetting: (key: string) => invoke<string | null>('get_setting', { key }),
  setSetting: (key: string, value: string) => invoke<void>('set_setting', { key, value }),
}

export function onScanProgress(fn: (done: number, total: number) => void): Promise<UnlistenFn> {
  return listen<{ done: number; total: number }>('scan-progress', (e) => fn(e.payload.done, e.payload.total))
}

/** Texto de error legible venga de donde venga. */
export function errorText(e: unknown): string {
  return typeof e === 'string' ? e : e instanceof Error ? e.message : 'Algo ha fallado.'
}

export const EVENT_LABELS: Record<string, string> = {
  nuevo: 'Aparato nuevo',
  entra: 'Se conecta',
  sale: 'Se desconecta',
  puertos: 'Cambian sus puertos',
  cambio_ip: 'Cambia de IP',
  cambio_mac: 'Cambia de MAC privada',
  desaparecido: 'Desaparecido',
  config: 'Configuración',
  auditoria: 'Auditoría',
  bloqueo: 'Bloqueado',
  desbloqueo: 'Desbloqueado',
}

// ------------------------------------------------------------------ fase 2: conexión, wifi y seguridad
export type Level = 'ok' | 'ojo' | 'riesgo' | 'manual' | 'info'

export interface ConnState {
  router_ok: boolean
  internet_ok: boolean
  router_ms: number | null
  internet_ms: number | null
  loss_pct: number | null
  jitter_ms: number | null
  status: 'ok' | 'sin_internet' | 'sin_red'
  text: string
  latency_words?: string
  notice?: string | null
}

export interface LatencySample {
  at: string
  router_ms: number | null
  internet_ms: number | null
  loss_pct: number | null
  jitter_ms: number | null
}

export interface OutageView {
  scope: string
  started_at: string
  ended_at: string | null
  label: string
  duration: string
}

export interface SpeedResult {
  at?: string
  down_mbps: number | null
  up_mbps: number | null
  ping_ms: number | null
  words?: string
}

export interface LineView {
  sent: number
  received: number
  avg_ms: number | null
  jitter_ms: number | null
  min_ms: number | null
  max_ms: number | null
  loss_pct: number
  level: Level
  words: string
}

export interface BloatResult {
  idle_ms: number | null
  loaded_ms: number | null
  down_mbps: number | null
  loaded_loss_pct: number
  increase_ms: number | null
  grade: string
  grade_text: string
}

export interface DnsBench {
  server: string
  label: string
  median_ms: number | null
  failures: number
  queries: number
}

export interface PerfEvent {
  kind: string
  label: string
  start: string
  end: string | null
  scope: string
  scope_label: string
  detail: string
}

export interface PerfReport {
  samples: number
  availability_internet: number | null
  availability_local: number | null
  latency_avg: number | null
  latency_p95: number | null
  router_avg: number | null
  jitter_avg: number | null
  loss_avg: number | null
  stability: number | null
  events: PerfEvent[]
  dns_avg: number | null
  dns_fail_pct: number | null
  verdict: [string, string]
}

export interface Delta {
  rx: number
  tx: number
  seconds: number
  down_bps: number
  up_bps: number
}

export interface TrafficNow {
  internet: Delta | null
  equipo: Delta | null
  router_error: string | null
}

export interface TrafficHistory {
  series: { at: string; rx: number; tx: number }[]
  rx_total: number
  tx_total: number
  rx_human: string
  tx_human: string
  peaks: [string, number][]
}

export interface Neighbor {
  ssid: string
  channel: number | null
  band: string | null
  signal: number | null
  bssid: string | null
  auth: string | null
}

export interface WifiStatus {
  connected: boolean
  ssid: string | null
  bssid: string | null
  band: string | null
  channel: number | null
  signal: number | null
  radio: string | null
  rx_mbps: number | null
  auth: string | null
  cipher: string | null
  neighbors: Neighbor[]
}

export interface Recommendation {
  band: string
  current: number | null
  best: number
  current_load: number | null
  best_load: number
  worth_it: boolean
  reason: string
}

export interface TwinWarning {
  level: Level
  bssid: string | null
  title: string
  detail: string
}

export interface MeshInfo {
  current_bssid: string | null
  current_signal: number | null
  points: Neighbor[]
  better: Neighbor | null
  advice: string
}

export interface WifiView {
  status: WifiStatus
  signal_words: string
  advice: string[]
  same_channel: number
  load: Record<string, number>
  recommendations: Recommendation[]
  twins: TwinWarning[]
  mesh: MeshInfo | null
  known_bssids: string[]
}

export interface Snapshot {
  at: string
  channel: number | null
  signal: number | null
  rx_mbps: number | null
  router_ms: number | null
  load: number | null
}

export interface Comparison {
  before: Snapshot | null
  after: Snapshot | null
  rows: [string, string][]
}

export interface PlaceSummary {
  place: string
  signal: number | null
  router_ms: number | null
  count: number
  level: Level
}

export interface SurveyView {
  places: PlaceSummary[]
  advice: string[]
  points: number
}

export interface PasswordCheck {
  score: number
  label: string
  entropy_bits: number
  crack_time: string
  issues: string[]
  valid_wpa: boolean
}

export interface Alert {
  id: number
  at: string
  category: string
  severity: string
  severity_label: string
  device_key: string | null
  title: string
  detail: string | null
  reason: string | null
  advice: string | null
  reviewed: boolean
}

export interface AlertCategory {
  id: string
  label: string
  enabled: boolean
  notify: boolean
}

export interface Finding {
  id: string
  area: string
  title: string
  severity: string
  severity_label: string
  verified: boolean
  detail: string
  advice: string
  status: string
  passed: boolean
}

export interface PortMapping {
  external_port: number
  protocol: string
  internal_client: string
  internal_port: number
  description: string
  enabled: boolean
}

export interface AuditBundle {
  result: { score: number; grade: string; findings: Finding[] }
  counts: [string, number][]
  facts: {
    gateway: string | null
    open_ports: number[]
    upnp_server: string | null
    wifi: { ssid: string | null; auth: string | null; cipher: string | null }
  }
  upnp: PortMapping[]
  upnp_error: string | null
  dhcp_offers: { server: string; offered_ip: string | null; router: string | null; dns: string[] }[]
  dhcp: [Level, string]
  dns: [Level, string][]
  host: {
    firewall: Record<string, boolean | null>
    listeners: { proto: string; address: string; port: number; pid: number | null; process: string | null }[]
    shares: string[]
    smb_devices: [string, string][]
    errors: string[]
  }
  at: string
}

export interface AuditRecord {
  at: string
  score: number
  findings: Finding[]
}

export interface AnomalyRow {
  id: number
  at: string
  kind: string
  device_key: string
  title: string
  evidence: Record<string, unknown>
  reason: string
  confidence: number
  score: number
  explanations: string[]
  advice: string
  reviewed: boolean
}

export interface GuardSettings {
  sensitivity: 'baja' | 'normal' | 'alta'
  interval: number
  watching: boolean
}

export interface Progress {
  done: number
  total: number
}

export const conn = {
  check: () => invoke<ConnState>('check_connection'),
  last: () => invoke<ConnState | null>('last_connection'),
  latency: (hours = 24) => invoke<LatencySample[]>('latency_history', { hours }),
  outages: (limit = 50) => invoke<OutageView[]>('outages', { limit }),
  speedTest: () => invoke<SpeedResult>('speed_test'),
  speeds: (limit = 30) => invoke<SpeedResult[]>('speeds', { limit }),
  lineQuality: (count = 20) => invoke<LineView>('line_quality', { count }),
  bufferbloat: () => invoke<BloatResult>('bufferbloat_test'),
  dnsBench: () => invoke<{ results: DnsBench[]; verdict: string }>('dns_benchmark'),
  performance: (hours = 24) => invoke<PerfReport>('performance_report', { hours }),
  probe: (targets: string) => invoke<{ lines: string[] }>('performance_probe', { targets }),
  trafficNow: () => invoke<TrafficNow>('traffic_now'),
  trafficHistory: (scope: string, hours = 24) => invoke<TrafficHistory>('traffic_history', { scope, hours }),
}

export const wifiApi = {
  overview: (allowDfs = false) => invoke<WifiView>('wifi_overview', { allowDfs }),
  trustBssid: (ssid: string, bssid: string) => invoke<void>('trust_bssid', { ssid, bssid }),
  snapshot: (which: 'before' | 'after') => invoke<Comparison>('wifi_snapshot', { which }),
  comparison: () => invoke<Comparison>('wifi_comparison'),
  survey: () => invoke<SurveyView>('survey'),
  surveyMeasure: (place: string) => invoke<SurveyView>('survey_measure', { place }),
  surveyClear: () => invoke<SurveyView>('survey_clear'),
  checkPassword: (password: string) => invoke<PasswordCheck>('check_password', { password }),
  qr: (ssid: string, password: string, auth: string, hidden: boolean) =>
    invoke<{ svg: string }>('wifi_qr', { ssid, password, auth, hidden }),
}

export const guard = {
  alerts: (onlyOpen = false, category: string | null = null, minSeverity: string | null = null) =>
    invoke<Alert[]>('alerts', { onlyOpen, category, minSeverity }),
  count: () => invoke<{ open: number; worst: string | null }>('alert_count'),
  review: (id: number, reviewed: boolean) => invoke<void>('review_alert', { id, reviewed }),
  reviewAll: () => invoke<number>('review_all_alerts'),
  categories: () => invoke<AlertCategory[]>('alert_categories'),
  setCategory: (id: string, enabled: boolean, notify: boolean) =>
    invoke<void>('set_alert_category', { id, enabled, notify }),
  auditRun: () => invoke<AuditBundle>('audit_run'),
  lastAudit: () => invoke<AuditBundle | null>('last_audit'),
  auditHistory: (limit = 20) => invoke<AuditRecord[]>('audit_history', { limit }),
  setRiskStatus: (id: string, status: string | null, manual: boolean) =>
    invoke<void>('set_risk_status', { id, status, manual }),
  trustGateway: () => invoke<void>('trust_gateway'),
  anomalies: (days = 30, onlyOpen = false) => invoke<AnomalyRow[]>('anomalies', { days, onlyOpen }),
  reviewAnomaly: (id: number) => invoke<void>('review_anomaly', { id }),
  settings: () => invoke<GuardSettings>('guard_settings'),
  setSettings: (s: GuardSettings) => invoke<void>('set_guard_settings', { ...s }),
}

/** Escucha un evento de progreso (test de velocidad, auditoría…). */
export function onProgress(event: string, fn: (p: Progress) => void): Promise<UnlistenFn> {
  return listen<Progress>(event, (e) => fn(e.payload))
}

export function onEvent<T>(event: string, fn: (payload: T) => void): Promise<UnlistenFn> {
  return listen<T>(event, (e) => fn(e.payload))
}

export const SEVERITY_TONE: Record<string, string> = {
  critica: 'text-danger',
  alta: 'text-danger',
  media: 'text-warn',
  baja: 'text-info',
  info: 'text-muted',
}

export const LEVEL_TONE: Record<string, string> = {
  ok: 'text-accent',
  ojo: 'text-warn',
  riesgo: 'text-danger',
  manual: 'text-muted',
  info: 'text-muted',
}

/** «2026-01-01T10:20:30» → «01/01 10:20». */
export function shortDate(iso: string | null | undefined): string {
  if (!iso) return '—'
  const [d, t] = iso.split('T')
  const [, m, day] = d.split('-')
  return `${day}/${m} ${(t ?? '').slice(0, 5)}`
}

export function fmt(v: number | null | undefined, unit = '', digits = 0): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—'
  return `${v.toLocaleString('es-ES', { maximumFractionDigits: digits })}${unit ? ' ' + unit : ''}`
}

export function rate(bps: number | null | undefined): string {
  if (bps === null || bps === undefined) return '—'
  return bps < 1_000_000 ? `${Math.round(bps / 1000)} kbit/s` : `${(bps / 1e6).toLocaleString('es-ES', { maximumFractionDigits: 1 })} Mbit/s`
}

export function bytes(n: number | null | undefined): string {
  if (n === null || n === undefined) return '—'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let v = n
  let i = 0
  while (Math.abs(v) >= 1000 && i < units.length - 1) {
    v /= 1000
    i++
  }
  return i === 0 ? `${Math.round(v)} B` : `${v.toLocaleString('es-ES', { maximumFractionDigits: 1 })} ${units[i]}`
}
