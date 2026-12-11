// Menú compacto de la 0.9.1: secciones, entradas y sus pestañas.
export interface NavItem {
  id: string
  icon: string
  label: string
  tabs?: { id: string; label: string }[]
  ready?: boolean // ya portada a la versión en Rust
}

export interface NavSection {
  title: string
  items: NavItem[]
}

export const NAV: NavSection[] = [
  { title: 'Aprendizaje', items: [{ id: 'learn', icon: 'learn', label: 'Aprender' }] },
  {
    title: 'Mi red',
    items: [
      { id: 'home', icon: 'home', label: 'Inicio', ready: true, tabs: [{ id: 'home', label: 'Panel' }, { id: 'overview', label: 'Resumen del periodo' }] },
      {
        id: 'devices',
        icon: 'devices',
        label: 'Dispositivos',
        ready: true,
        tabs: [
          { id: 'list', label: 'Lista' },
          { id: 'map', label: 'Mapa' },
          { id: 'intel', label: 'Identificación' },
          { id: 'people', label: 'Personas' },
          { id: 'presence', label: 'Presencia' },
          { id: 'history', label: 'Historial' },
        ],
      },
    ],
  },
  {
    title: 'Rendimiento',
    items: [
      { id: 'connection', icon: 'speed', label: 'Conexión' },
      { id: 'wifi', icon: 'wifi', label: 'Wifi' },
    ],
  },
  {
    title: 'Seguridad',
    items: [
      { id: 'alerts', icon: 'bell', label: 'Alertas' },
      { id: 'audit', icon: 'shield', label: 'Auditoría' },
      { id: 'threats', icon: 'radar', label: 'Intrusos y anomalías' },
    ],
  },
  {
    title: 'Control',
    items: [
      { id: 'control', icon: 'lock', label: 'Control de acceso' },
      { id: 'router', icon: 'router', label: 'Router y gateway' },
    ],
  },
  {
    title: 'Sistema',
    items: [
      { id: 'settings', icon: 'settings', label: 'Configuración' },
      { id: 'assistant', icon: 'spark', label: 'Asistente IA' },
    ],
  },
]

export function findNav(id: string): NavItem | undefined {
  return NAV.flatMap((s) => s.items).find((i) => i.id === id)
}
