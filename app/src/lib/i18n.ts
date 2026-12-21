// Idioma de la interfaz. La app está escrita en español; al elegir otro idioma, un observador cambia en pantalla
// cada texto que tenga traducción en i18n.json (y la placeholder, title y aria-label), recordando el original para
// poder volver al español. Lo que no está en el catálogo se queda en español, como en la 0.9.1.
//
// Claves del catálogo: el texto exacto en español, o un patrón con {} (cualquier cosa) o {n} (un número), por
// ejemplo «{n} aparatos». En la traducción, {} se rellena en orden y {0}, {1}… por posición.
import data from './i18n.json'
import { api } from './api'

type Lang = string
type Pattern = { pieces: string[]; num: boolean[]; out: string; weight: number }

export const LANGUAGES = data.languages as [Lang, string, string][]

let exact = new Map<string, string>()
let patterns: Pattern[] = []
let lang: Lang = 'es'

const LETTER = /[A-Za-zÀ-ÿ¿¡]/
const NUMBER = /^[-+−]?[\d.,]+$/

function load(l: Lang) {
  const cat = (data.catalogs as Record<string, Record<string, string>>)[l] ?? {}
  exact = new Map()
  patterns = []
  for (const [k, v] of Object.entries(cat)) {
    if (!k.includes('{')) {
      exact.set(k, v)
      continue
    }
    const parts = k.split(/\{(n?)\}/)
    const pieces = parts.filter((_, i) => i % 2 === 0)
    const num = parts.filter((_, i) => i % 2 === 1).map((x) => x === 'n')
    patterns.push({ pieces, num, out: v, weight: pieces.join('').length })
  }
  patterns.sort((a, b) => b.weight - a.weight)
}

function matchPattern(p: Pattern, s: string): string[] | null {
  if (!s.startsWith(p.pieces[0])) return null
  let rest = s.slice(p.pieces[0].length)
  const caps: string[] = []
  for (let i = 1; i < p.pieces.length; i++) {
    const lit = p.pieces[i]
    const last = i === p.pieces.length - 1
    let at: number
    if (last) {
      if (!rest.endsWith(lit)) return null
      at = rest.length - lit.length
    } else {
      if (!lit) return null
      at = rest.indexOf(lit, 1)
    }
    if (at < 1) return null
    const cap = rest.slice(0, at)
    if (p.num[i - 1] && !NUMBER.test(cap.trim())) return null
    caps.push(cap)
    rest = rest.slice(at + lit.length)
  }
  return caps
}

function fill(out: string, caps: string[]): string {
  let i = 0
  return out.replace(/\{(\d?)\}/g, (_, d: string) => {
    const c = caps[d === '' ? i++ : Number(d)] ?? ''
    return exact.get(c.trim()) ?? c
  })
}

/** Traducción del texto (sin espacios alrededor) o null si no hay. */
function lookup(core: string): string | null {
  const hit = exact.get(core)
  if (hit !== undefined) return hit
  if (core.length > 600 || !LETTER.test(core)) return null
  for (const p of patterns) {
    if (!core.includes(p.pieces[0]) || !core.includes(p.pieces[p.pieces.length - 1])) continue
    const caps = matchPattern(p, core)
    if (caps) return fill(p.out, caps)
  }
  return null
}

function translate(s: string): string | null {
  const m = /^(\s*)([\s\S]*?)(\s*)$/.exec(s)!
  if (!m[2]) return null
  const r = lookup(m[2])
  if (r !== null) return m[1] + r + m[3]
  // «· vigilancia en pausa», «Router ·»: separadores pegados al texto
  const e = /^([\s·•—–|]*)([\s\S]*?)([\s·•—–|]*)$/.exec(s)!
  if (!e[2] || e[2] === m[2]) return null
  const r2 = lookup(e[2])
  return r2 === null ? null : e[1] + r2 + e[3]
}

/** Para textos que no pasan por la página (confirm, títulos de diálogos…). */
export const t = (s: string): string => (lang === 'es' ? s : (translate(s) ?? s))

// ---------- observador de la página ----------

const ATTRS = ['placeholder', 'title', 'aria-label']
const SKIP = new Set(['SCRIPT', 'STYLE', 'TEXTAREA', 'CODE', 'KBD', 'PRE'])
const origText = new WeakMap<Text, string>()
const shownText = new WeakMap<Text, string>()
const touchedText = new Set<WeakRef<Text>>()
const origAttr = new WeakMap<Element, Map<string, [string, string]>>()
const touchedEl = new Set<WeakRef<Element>>()
let observer: MutationObserver | null = null

const skipped = (el: Element | null) => !!el?.closest('[translate="no"], input, textarea, code, kbd, pre')

function doText(n: Text) {
  const cur = n.data
  if (shownText.get(n) === cur) return
  if (SKIP.has(n.parentElement?.tagName ?? '') || skipped(n.parentElement)) return
  const tr = translate(cur)
  if (tr === null || tr === cur) {
    origText.delete(n)
    shownText.delete(n)
    return
  }
  if (!origText.has(n)) touchedText.add(new WeakRef(n))
  origText.set(n, cur)
  shownText.set(n, tr)
  n.data = tr
}

function doAttr(el: Element, a: string) {
  const cur = el.getAttribute(a)
  if (cur === null) return
  const map = origAttr.get(el)
  const prev = map?.get(a)
  if (prev && prev[1] === cur) return
  const tr = translate(cur)
  if (tr === null || tr === cur) {
    map?.delete(a)
    return
  }
  if (!map) {
    origAttr.set(el, new Map([[a, [cur, tr]]]))
    touchedEl.add(new WeakRef(el))
  } else map.set(a, [cur, tr])
  el.setAttribute(a, tr)
}

function walk(root: Node) {
  if (root.nodeType === Node.TEXT_NODE) return doText(root as Text)
  if (root.nodeType !== Node.ELEMENT_NODE) return
  const el = root as Element
  if (SKIP.has(el.tagName)) return
  for (const a of ATTRS) if (el.hasAttribute(a)) doAttr(el, a)
  const tw = document.createTreeWalker(el, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT)
  for (let n = tw.nextNode(); n; n = tw.nextNode()) {
    if (n.nodeType === Node.TEXT_NODE) doText(n as Text)
    else for (const a of ATTRS) if ((n as Element).hasAttribute(a)) doAttr(n as Element, a)
  }
}

function start() {
  if (observer) return
  observer = new MutationObserver((records) => {
    for (const r of records) {
      if (r.type === 'characterData') doText(r.target as Text)
      else if (r.type === 'attributes') doAttr(r.target as Element, r.attributeName!)
      else r.addedNodes.forEach(walk)
    }
  })
  observer.observe(document.body, {
    subtree: true,
    childList: true,
    characterData: true,
    attributes: true,
    attributeFilter: ATTRS,
  })
  walk(document.body)
}

function restore() {
  observer?.disconnect()
  observer = null
  for (const ref of touchedText) {
    const n = ref.deref()
    if (n && shownText.get(n) === n.data) n.data = origText.get(n)!
  }
  for (const ref of touchedEl) {
    const el = ref.deref()
    for (const [a, [orig, shown]] of origAttr.get(el!) ?? []) if (el!.getAttribute(a) === shown) el!.setAttribute(a, orig)
  }
  touchedText.clear()
  touchedEl.clear()
}

export const currentLang = () => lang

/** Pone el idioma en pantalla. Se recuerda también en el navegador para que la ventana no salga en español al abrir. */
export function applyLang(l: Lang) {
  if (!LANGUAGES.some(([code]) => code === l)) l = 'es'
  localStorage.setItem('lang', l)
  document.documentElement.lang = l
  if (l === lang) return
  restore()
  lang = l
  if (l === 'es') return
  load(l)
  start()
}

export async function loadLang() {
  applyLang((await api.getSetting('language')) ?? 'es')
}

export async function saveLang(l: Lang) {
  applyLang(l)
  await api.setSetting('language', l)
}
