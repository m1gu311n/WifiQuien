// Informes, configuración, mensajes y asistente: puente con el núcleo.
import { invoke } from '@tauri-apps/api/core'

export interface ReportRow { at: string; period: string; since: string; until: string; path: string | null; label: string; exists: boolean }
export interface ReportsView { rows: ReportRow[]; auto: string[]; folder: string }
export interface IspSummary {
  days: number
  tests: number
  down_avg: number | null
  down_min: number | null
  up_avg: number | null
  pct_down: number | null
  below_half: number
  below_80: number
  outages: number
  internet_outages: number
  outage_minutes: number
  latency_avg: number | null
  latency_p95: number | null
  loss_avg: number | null
  samples: number
}
export interface Hypothesis { title: string; confidence: number; evidence: string[]; how_to_check: string; against: string[] }
export interface Diagnosis {
  summary: string
  facts: { text: string; source: string }[]
  hypotheses: Hypothesis[]
  bottleneck: string | null
  bottleneck_reason: string
}
export interface PublicIp { ip: string | null; since: string | null }

export const reports = {
  view: () => invoke<ReportsView>('reports_view'),
  save: (period: string, from: string, to: string, path: string) => invoke<void>('report_save', { period, from, to, path }),
  auto: (periods: string[]) => invoke<void>('reports_auto', { periods }),
  openFolder: () => invoke<void>('open_reports_folder'),
  network: (path: string, student = '') => invoke<void>('network_report_save', { path, student }),
  ispSummary: (days: number) => invoke<IspSummary>('isp_summary', { days }),
  ispSave: (days: number, holder: string, connection: string, path: string) =>
    invoke<void>('isp_save', { days, holder, connection, path }),
  diagnosis: (hours: number) => invoke<Diagnosis>('diagnosis', { hours }),
  publicIp: () => invoke<PublicIp>('public_ip_view'),
  checkPublicIp: () => invoke<PublicIp>('public_ip_check'),
}

export interface SettingsView {
  startup: boolean
  startup_supported: boolean
  has_pin: boolean
  mqtt_password: boolean
  assistant_key: boolean
  installed: boolean
  has_vendors: boolean
  data_dir: string
}
export interface MqttForm { enabled: boolean; host: string; port: number; user: string; password: string; tls: boolean; discovery: boolean }
export interface KnownNetwork {
  network: string
  name: string | null
  backend: string | null
  devices: number
  last_scan: string | null
  scans: number
  open_alerts: number
}
export interface Release { version: string; newer: boolean; url: string; notes: string }
export interface Reply { text: string; model: string; note: string }

export const system = {
  view: () => invoke<SettingsView>('settings_view'),
  startup: (on: boolean) => invoke<void>('startup_set', { on }),
  openData: () => invoke<void>('open_data_dir'),
  updateVendors: () => invoke<number>('vendors_update'),
  changePin: (current: string, value: string) => invoke<void>('pin_change', { current, new: value }),
  mqtt: (form: MqttForm, test: boolean) => invoke<void>('mqtt_save', { form, test }),
  networks: () => invoke<{ current: string; list: KnownNetwork[] }>('networks'),
  renameNetwork: (network: string, name: string) => invoke<void>('network_rename', { network, name }),
  deleteNetwork: (network: string) => invoke<void>('network_delete', { network }),
  counts: () => invoke<Record<string, number>>('table_counts'),
  retention: (rawDays: number, days: number) => invoke<number>('retention_apply', { rawDays, days }),
  exportData: (path: string) => invoke<void>('data_export', { path }),
  diag: () => invoke<string>('install_diag'),
  checkUpdate: () => invoke<Release>('update_check'),
  downloadUpdate: () => invoke<Release>('update_download'),
  installUpdate: () => invoke<void>('update_install'),
  assistantKey: (key: string) => invoke<void>('assistant_key', { key }),
  assistantPrepare: () => invoke<string>('assistant_prepare'),
  assistantSend: () => invoke<Reply>('assistant_send'),
}

export interface AgentMessage {
  id: string
  kind: string
  title: string
  text: string
  sender_id: string
  sender_name: string
  at: string
  when: string | null
  reply: string | null
}
export interface AgentView { muted: boolean; senders: { id: string; name: string }[]; inbox: AgentMessage[]; code: [string, number] | null }
export interface AgentInfo { name: string; version: string; accepting: boolean; pairing: boolean }
export interface SentMessage {
  at: string
  msg_id: string
  kind: string
  kind_label: string
  title: string
  text: string
  due: string | null
  status: string
}
export interface MessagesView { paired: boolean; kinds: [string, string][]; history: SentMessage[] }

export const KIND_AUTH = 'autorizacion'
export const KIND_DISCONNECT = 'desconexion'

export const agent = {
  view: () => invoke<AgentView | null>('agent_view'),
  set: (on: boolean) => invoke<void>('agent_set', { on }),
  name: (name: string) => invoke<void>('agent_name', { name }),
  mute: (on: boolean) => invoke<void>('agent_mute', { on }),
  code: () => invoke<string>('agent_code'),
  revoke: (id: string) => invoke<void>('agent_revoke', { id }),
  answer: (id: string, accept: boolean) => invoke<boolean>('agent_answer', { id, accept }),
}

export const messages = {
  view: (key: string) => invoke<MessagesView>('messages_view', { key }),
  hello: (key: string) => invoke<AgentInfo>('message_hello', { key }),
  pair: (key: string, code: string) => invoke<MessagesView>('message_pair', { key, code }),
  send: (key: string, kind: string, title: string, text: string, when: string | null) =>
    invoke<MessagesView>('message_send', { key, kind, title, text, when }),
  reply: (key: string, id: string) => invoke<MessagesView>('message_reply', { key, id }),
}
