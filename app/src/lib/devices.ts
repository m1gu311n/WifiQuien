// Fase 4: ficha completa de un aparato, diagnóstico, identificación, personas, presencia y resumen.
import { invoke } from '@tauri-apps/api/core'
import type { Device, HistoryEvent, PortInfo } from './api'

export interface OsGuess {
  name: string
  confidence: number
  evidence: string[]
}

export interface DeviceFull {
  device: Device
  ipv6: string[]
  events: HistoryEvent[]
  seen: number
  total: number
  rooms: string[]
  owners: string[]
  os: OsGuess
  router_serial: string | null
}

export interface PingResult {
  target: string
  ok: boolean
  ms: number | null
  elapsed: number
  error: string
}
export interface PingStats {
  sent: number
  received: number
  loss_pct: number
  min_ms: number | null
  avg_ms: number | null
  max_ms: number | null
  jitter_ms: number | null
  stdev_ms: number | null
}
export interface Hop {
  n: number
  ip: string | null
  times_ms: number[]
}
export interface TraceResult {
  target: string
  hops: Hop[]
  elapsed: number
  reached: boolean
  error: string
}
export interface LookupResult {
  query: string
  answers: string[]
  elapsed: number
  error: string
}
export interface TcpResult {
  target: string
  port: number
  state: string
  ms: number | null
  elapsed: number
  error: string
}
export interface Availability {
  target: string
  summary: string
  available: boolean
  elapsed: number
}

export interface Session {
  start: string
  end: string
  minutes: number
}
export interface Profile {
  scans_total: number
  scans_seen: number
  hours: number[]
  sessions: Session[]
  connected_minutes: number
  first_seen: string | null
  last_seen: string | null
  os: OsGuess | null
  presence_pct: number
  usual_hours: number[]
  pattern_text: string
}
export interface IntelRow {
  device: Device
  profile: Profile
  connected: string
}

export interface PresenceRow {
  device: Device
  at_home: boolean
  since: string
  since_ago: string
}
export interface PersonRow {
  name: string
  at_home: boolean
  devices: Device[]
  last_seen: string
}

export interface ScanInfo {
  id: number
  at: string
  device_count: number
  new_count: number
}
export interface DiffView {
  from: ScanInfo | null
  to: ScanInfo | null
  added: Device[]
  removed: Device[]
  stayed: number
}

export interface Overview {
  widgets: string[]
  online: number
  unknown: number
  availability: number | null
  checks: number
  latency_avg: number | null
  latency_p95: number | null
  open_anomalies: number
  blocks: number
  blocks_verified: number
  latency_series: [string, number][]
  device_series: [string, number][]
}

export interface Ipv6Summary {
  has_global: boolean
  own: string[]
  devices_with_v6: number
}

export interface Reservations {
  items: { name: string; mac: string; ip: string; reason: string; warning: string }[]
  steps: string[]
  text: string
  panel_url: string | null
}

export const dev = {
  exportCsv: (path: string) => invoke<number>('export_devices_csv', { path }),
  reservations: () => invoke<Reservations>('reservations'),
  full: (key: string) => invoke<DeviceFull>('device_full', { key }),
  update: (key: string, field: string, value: string | boolean) => invoke<boolean>('device_update', { key, field, value }),
  wake: (key: string) => invoke<void>('wake_device', { key }),
  explainPorts: (ports: number[]) => invoke<PortInfo[]>('explain_ports', { ports }),
  ping: (target: string) => invoke<PingResult>('diag_ping', { target }),
  stats: (results: PingResult[]) => invoke<PingStats>('diag_stats', { results }),
  trace: (target: string, hops: number) => invoke<TraceResult>('diag_trace', { target, hops }),
  resolve: (target: string) => invoke<LookupResult>('diag_resolve', { target }),
  reverse: (ip: string) => invoke<LookupResult>('diag_reverse', { ip }),
  tcp: (target: string, port: number) => invoke<TcpResult>('diag_tcp', { target, port }),
  availability: (ip: string) => invoke<Availability>('diag_availability', { ip }),
  intel: (days: number) => invoke<IntelRow[]>('device_intel', { days }),
  presence: () => invoke<PresenceRow[]>('presence'),
  people: () => invoke<PersonRow[]>('people'),
  all: () => invoke<Device[]>('all_devices'),
  scans: () => invoke<ScanInfo[]>('scan_list'),
  diff: (old: number | null, newer: number | null, hours: number | null) =>
    invoke<DiffView>('scan_diff', { old, new: newer, hours }),
  overview: (hours: number) => invoke<Overview>('overview', { hours }),
  ipv6: () => invoke<Ipv6Summary>('ipv6_summary'),
}

/** «2026-05-04T10:22:00» → «04/05 10:22». */
export function when(iso: string | null | undefined): string {
  if (!iso) return '—'
  return `${iso.slice(8, 10)}/${iso.slice(5, 7)} ${iso.slice(11, 16)}`
}

export const EVENT_NAMES: Record<string, string> = {
  nuevo: 'Nuevo aparato',
  entra: 'Se conecta',
  sale: 'Se desconecta',
  puertos: 'Cambio de puertos',
  cambio_ip: 'Cambio de IP',
  cambio_mac: 'Cambio de MAC',
  bloqueo: 'Bloqueo',
  desbloqueo: 'Desbloqueo',
  config: 'Configuración',
}
