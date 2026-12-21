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
  {
    title: 'Aprendizaje',
    items: [
      {
        id: 'learn',
        icon: 'learn',
        label: 'Aprender',
        ready: true,
        tabs: [
          { id: 'path', label: 'Ruta de aprendizaje' },
          { id: 'study', label: 'Estudiar' },
          { id: 'train', label: 'Ejercitarse' },
          { id: 'lab', label: 'Laboratorio' },
          { id: 'teacher', label: 'Modo profesor' },
        ],
      },
    ],
  },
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
      {
        id: 'connection',
        icon: 'speed',
        label: 'Conexión',
        ready: true,
        tabs: [
          { id: 'speed', label: 'Velocidad y cortes' },
          { id: 'perf', label: 'Rendimiento' },
          { id: 'traffic', label: 'Tráfico' },
          { id: 'reports', label: 'Informes' },
        ],
      },
      {
        id: 'wifi',
        icon: 'wifi',
        label: 'Wifi',
        ready: true,
        tabs: [
          { id: 'quality', label: 'Calidad del wifi' },
          { id: 'optimizer', label: 'Optimizador y cobertura' },
        ],
      },
    ],
  },
  {
    title: 'Seguridad',
    items: [
      { id: 'alerts', icon: 'bell', label: 'Alertas', ready: true },
      {
        id: 'audit',
        icon: 'shield',
        label: 'Auditoría',
        ready: true,
        tabs: [
          { id: 'audit', label: 'Auditoría' },
          { id: 'security', label: 'Seguridad' },
        ],
      },
      {
        id: 'threats',
        icon: 'radar',
        label: 'Intrusos y anomalías',
        ready: true,
        tabs: [
          { id: 'intrusion', label: 'Detector de intrusos' },
          { id: 'anomalies', label: 'Anomalías' },
        ],
      },
    ],
  },
  {
    title: 'Control',
    items: [
      {
        id: 'control',
        icon: 'lock',
        label: 'Control de acceso',
        ready: true,
        tabs: [
          { id: 'access', label: 'Control de acceso' },
          { id: 'rules', label: 'Reglas' },
          { id: 'schedules', label: 'Bloqueos programados' },
        ],
      },
      {
        id: 'router',
        icon: 'router',
        label: 'Router y gateway',
        ready: true,
        tabs: [
          { id: 'router', label: 'Revisión del router' },
          { id: 'gateway', label: 'Gateway y control' },
        ],
      },
    ],
  },
  {
    title: 'Sistema',
    items: [
      {
        id: 'settings',
        icon: 'settings',
        label: 'Configuración',
        ready: true,
        tabs: [
          { id: 'general', label: 'General' },
          { id: 'prefs', label: 'Preferencias' },
          { id: 'privacy', label: 'Privacidad' },
          { id: 'networks', label: 'Redes guardadas' },
          { id: 'diag', label: 'Diagnóstico' },
        ],
      },
      { id: 'assistant', icon: 'spark', label: 'Asistente IA', ready: true },
    ],
  },
]

export function findNav(id: string): NavItem | undefined {
  return NAV.flatMap((s) => s.items).find((i) => i.id === id)
}
