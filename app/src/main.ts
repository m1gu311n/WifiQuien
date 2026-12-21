import { mount } from 'svelte'
import './app.css'
import App from './App.svelte'
import { applyLang } from './lib/i18n'
import { applyTheme } from './lib/theme'

applyTheme(localStorage.getItem('theme') === 'claro' ? 'claro' : 'oscuro')
applyLang(localStorage.getItem('lang') ?? 'es')

const app = mount(App, {
  target: document.getElementById('app')!,
})

export default app
