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
  is_new: boolean
  online: boolean
  // calculados en Rust
  name: string
  type_id: string
  type_label: string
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
