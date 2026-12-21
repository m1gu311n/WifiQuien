// Estado global de la interfaz: red, aparatos y escaneo en curso.
import { api, errorText, onEvent, onScanProgress, type Device, type NetworkInfo } from './api'
import { learn } from './learn'

class AppState {
  network = $state<NetworkInfo | null>(null)
  devices = $state<Device[]>([])
  scanning = $state(false)
  progress = $state({ done: 0, total: 0 })
  lastNew = $state(0)
  error = $state<string | null>(null)
  page = $state('home')
  tab = $state<string | null>(null)
  /** Modo laboratorio: red simulada en una base de datos aparte. */
  lab = $state(false)
  /** Ficha de aparato abierta (se puede abrir desde cualquier página). */
  deviceKey = $state<string | null>(null)
  deviceTab = $state<string | null>(null)
  /** Aparato que se quiere bloquear al llegar a Control de acceso. */
  pendingBlock = $state<string | null>(null)
  /** Petición de PIN en curso: se resuelve con `true` si se ha acertado. */
  pinRequest = $state.raw<((ok: boolean) => void) | null>(null)

  online = $derived(this.devices.filter((d) => d.online))
  unknown = $derived(this.devices.filter((d) => d.online && !d.known && !d.is_self && !d.is_gateway))

  async init() {
    await onScanProgress((done, total) => (this.progress = { done, total }))
    // escaneos hechos en segundo plano o desde el icono junto al reloj
    await onEvent<number>('scan-done', (n) => {
      if (this.scanning) return
      this.lastNew = n
      api.networkInfo().then((i) => (this.network = i), () => {})
      this.refresh()
    })
    this.lab = (await learn.labState()).on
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

  /** Cambia entre la red real y la del laboratorio y escanea la que toque. */
  private async switchLab(action: () => Promise<void>, on: boolean) {
    if (this.scanning) return
    await action()
    this.lab = on
    this.devices = []
    this.network = null
    await this.scan()
  }
  enterLab() {
    return this.switchLab(learn.labEnter, true)
  }
  exitLab() {
    return this.switchLab(learn.labExit, false)
  }
  resetLab() {
    return this.switchLab(learn.labReset, true)
  }

  /** Ejecuta una acción que afecta a otros aparatos; si hace falta el PIN, lo pide y la repite.
   *  Devuelve `undefined` si se cancela. */
  async admin<T>(action: () => Promise<T>): Promise<T | undefined> {
    try {
      return await action()
    } catch (e) {
      if (errorText(e) !== 'PIN_REQUIRED') throw e
    }
    const ok = await new Promise<boolean>((resolve) => (this.pinRequest = resolve))
    this.pinRequest = null
    return ok ? action() : undefined
  }

  openDevice(key: string, tab: string | null = null) {
    this.deviceTab = tab
    this.deviceKey = key
  }
  closeDevice() {
    this.deviceKey = null
  }

  go(page: string, tab: string | null = null) {
    this.page = page
    this.tab = tab
  }
}

export const app = new AppState()
