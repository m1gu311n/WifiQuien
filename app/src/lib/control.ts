// Control de acceso, horarios, router y gateway.
import { invoke } from '@tauri-apps/api/core'
import type { Device } from './api'

export interface Labeled {
  id: string
  label: string
  ok: boolean
}
export interface Adapter {
  name: string
  tested: boolean
  automatic: boolean
  is_gateway: boolean
  panel_url: string | null
  default_scope: string
  caps: Labeled[]
  scopes: Labeled[]
}
export interface Rule {
  mac: string
  device_key: string | null
  name: string | null
  reason: string | null
  status: string
  updated_at: string
  scope: string | null
  backend: string | null
  expires_at: string | null
  status_label: string
  scope_label: string
}
export interface LogRow {
  at: string
  mac: string
  name: string | null
  operation: string
  result: string
  detail: string | null
}
export interface ScheduleRow {
  id: number
  mac: string
  name: string
  kind: string
  enabled: boolean
  last_action: string | null
  scope_label: string
  text: string
  action_label: string
}
export interface ControlView {
  adapter: Adapter
  model: string | null
  rules: Rule[]
  log: LogRow[]
  schedules: ScheduleRow[]
  where_enforced: string
}
export interface Guide {
  title: string
  steps: string[]
  notes: string[]
}
export interface Precheck {
  device: Device | null
  name: string
  problems: string[]
  warnings: string[]
  automatic: boolean
  adapter: Adapter
  guide: Guide
}
export interface Operation {
  id: string
  name: string
  what: string
  state: 'disponible' | 'guiado' | 'no_disponible'
  how: string
  scope: string | null
}
export interface DeviceControl {
  adapter: Adapter
  operations: Operation[]
  protected: boolean
}
export interface RouterClient {
  mac: string
  ip: string | null
  name: string | null
  band: string | null
}
export interface NewSchedule {
  key: string
  name: string
  kind: string
  start: string
  end: string
  days: string
  date_from: string | null
  date_to: string | null
}
export interface UsageRow {
  key: string | null
  name: string
  mac: string
  down: number
  up: number
  live_down: number | null
  live_up: number | null
}
export interface ApiOptions {
  url: string
  site: string
  https: boolean
  insecure_tls: boolean
  unifi_os: boolean
}
export interface GatewayView {
  backend: string
  backends: Labeled[]
  adapter: Adapter
  url: string
  has_token: boolean
  status: { version?: string; backend?: string; rules?: number; schedules?: number; problems?: string[]; accounting_problem?: string | null } | null
  error: string | null
  user: string
  has_password: boolean
  options: ApiOptions
  notes: string[]
  dns: string[]
  lab: boolean
}
export interface RouterCheck {
  id: string
  title: string
  status: string
  detail: string
  fix: string
}
export interface RouterView {
  reviewed_at: string | null
  model: string | null
  advice: string
  serial: string | null
  serial_source: string
  checks: RouterCheck[]
  done: string[]
  panel_url: string | null
}

export const control = {
  view: () => invoke<ControlView>('control_view'),
  precheck: (key: string) => invoke<Precheck>('control_precheck', { key }),
  block: (key: string, reason: string, scope: string | null, minutes: number | null) =>
    invoke<string>('control_block', { key, reason, scope, minutes }),
  unblock: (mac: string) => invoke<boolean>('control_unblock', { mac }),
  applied: (mac: string) => invoke<void>('control_applied', { mac }),
  removed: (mac: string) => invoke<void>('control_removed', { mac }),
  guide: (unblock: boolean) => invoke<Guide>('control_guide', { unblock }),
  lists: () => invoke<{ black: string; white: string }>('control_lists'),
  verify: () => invoke<number>('control_verify'),
  limit: (key: string, kbit: number | null) => invoke<void>('control_limit', { key, kbit }),
  device: (key: string) => invoke<DeviceControl>('device_control', { key }),
  disconnect: (key: string) => invoke<void>('device_disconnect', { key }),
  clients: () => invoke<RouterClient[]>('router_clients'),
  addSchedule: (schedule: NewSchedule) => invoke<void>('schedule_add', { schedule }),
  enableSchedule: (id: number, on: boolean) => invoke<void>('schedule_enable', { id, on }),
  deleteSchedule: (id: number) => invoke<void>('schedule_delete', { id }),
  usage: (hours: number) => invoke<UsageRow[]>('device_usage', { hours }),
  gateway: (force = false) => invoke<GatewayView>('gateway_view', { force }),
  setBackend: (backend: string) => invoke<GatewayView>('control_set_backend', { backend }),
  saveGateway: (url: string, token: string) => invoke<GatewayView>('gateway_save', { url, token }),
  saveApi: (backend: string, user: string, password: string, options: ApiOptions) =>
    invoke<{ view: GatewayView; rules: number | null; error: string | null }>('router_api_save', { backend, user, password, options }),
  dns: (domains: string[]) => invoke<number>('gateway_dns', { domains }),
  router: () => invoke<RouterView>('router_view'),
  review: () => invoke<RouterView>('router_review'),
  setSerial: (value: string) => invoke<RouterView>('router_set_serial', { value }),
  unlock: (pin: string) => invoke<boolean>('admin_unlock', { pin }),
}

/** Aparatos sobre los que se puede actuar: con MAC, y que no sean este equipo ni el router. */
export const actionable = (devices: Device[]) => devices.filter((d) => d.mac && !d.is_self && !d.is_gateway)

export const RULE_TONE: Record<string, string> = {
  pendiente: 'text-warn',
  aplicado: 'text-info',
  verificado: 'text-accent',
  sigue_conectado: 'text-danger',
  retirando: 'text-warn',
  fallido: 'text-danger',
}

export const OPERATION_NAMES: Record<string, string> = {
  bloquear: 'Bloquear',
  desbloquear: 'Desbloquear',
  confirmar: 'Confirmar',
  verificar: 'Comprobar',
  cancelar: 'Cancelar',
  limite: 'Limitar velocidad',
  desconexion: 'Desconectar',
  horario_inicio: 'Empieza horario',
  horario_fin: 'Termina horario',
}
