// Tema claro u oscuro. Se recuerda también en el navegador para que la ventana no parpadee al abrir.
import { api } from './api'

export type Theme = 'claro' | 'oscuro'

export function applyTheme(t: Theme) {
  document.documentElement.dataset.theme = t
  localStorage.setItem('theme', t)
}

export const currentTheme = (): Theme => (document.documentElement.dataset.theme === 'claro' ? 'claro' : 'oscuro')

export async function loadTheme() {
  applyTheme((await api.getSetting('theme')) === 'claro' ? 'claro' : 'oscuro')
}

export async function saveTheme(t: Theme) {
  applyTheme(t)
  await api.setSetting('theme', t)
}
