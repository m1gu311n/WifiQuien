// Estado global de la interfaz: red, aparatos y escaneo en curso.
import { api, errorText, onScanProgress, type Device, type NetworkInfo } from './api'

class AppState {
  network = $state<NetworkInfo | null>(null)
  devices = $state<Device[]>([])
  scanning = $state(false)
  progress = $state({ done: 0, total: 0 })
  lastNew = $state(0)
  error = $state<string | null>(null)
  page = $state('home')
  tab = $state<string | null>(null)

  online = $derived(this.devices.filter((d) => d.online))
  unknown = $derived(this.devices.filter((d) => d.online && !d.known && !d.is_self && !d.is_gateway))

  async init() {
    await onScanProgress((done, total) => (this.progress = { done, total }))
    try {
      this.network = await api.networkInfo()
      this.devices = await api.devices()
    } catch (e) {
      this.error = errorText(e)
    }
  }

  async scan() {
    if (this.scanning) return
    this.scanning = true
    this.error = null
    this.progress = { done: 0, total: 0 }
    try {
      const r = await api.scan()
      this.lastNew = r.new_count
      this.network = await api.networkInfo()
      this.devices = await api.devices()
      // marcar los nuevos de este escaneo
      const fresh = new Set(r.devices.filter((d) => d.is_new).map((d) => d.key))
      this.devices = this.devices.map((d) => ({ ...d, is_new: fresh.has(d.key) }))
    } catch (e) {
      this.error = errorText(e)
    } finally {
      this.scanning = false
    }
  }

  async refresh() {
    try {
      const fresh = new Set(this.devices.filter((d) => d.is_new).map((d) => d.key))
      this.devices = (await api.devices()).map((d) => ({ ...d, is_new: fresh.has(d.key) }))
    } catch (e) {
      this.error = errorText(e)
    }
  }

  go(page: string, tab: string | null = null) {
    this.page = page
    this.tab = tab
  }
}

export const app = new AppState()
