<script lang="ts">
  // Iconos de línea propios (24×24), sin dependencias.
  let { name, size = 18, class: cls = '' }: { name: string; size?: number; class?: string } = $props()

  const PATHS: Record<string, string> = {
    learn: 'M22 10 12 5 2 10l10 5 10-5Z M6 12v5c0 1.5 2.7 3 6 3s6-1.5 6-3v-5',
    home: 'M3 11 12 4l9 7 M5 10v10h14V10 M10 20v-6h4v6',
    devices: 'M3 5h13v10H3z M1 19h17 M18 9h5v11h-5z',
    speed: 'M12 14 16 9 M3.5 17a9 9 0 1 1 17 0',
    wifi: 'M2 8.5a15 15 0 0 1 20 0 M5 12a10 10 0 0 1 14 0 M8.5 15.5a5 5 0 0 1 7 0 M12 19h.01',
    bell: 'M6 16V11a6 6 0 1 1 12 0v5l2 2H4z M10 20a2 2 0 0 0 4 0',
    shield: 'M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6z M9 12l2 2 4-4',
    radar: 'M12 12 19 5 M12 3a9 9 0 1 0 9 9 M12 7a5 5 0 1 0 5 5',
    lock: 'M5 11h14v10H5z M8 11V7a4 4 0 0 1 8 0v4',
    router: 'M3 14h18v6H3z M7 17h.01 M11 17h.01 M8 10a6 6 0 0 1 8 0 M5 7a10 10 0 0 1 14 0',
    settings: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1A1.7 1.7 0 0 0 4.6 9a1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1Z',
    spark: 'M12 3v4 M12 17v4 M3 12h4 M17 12h4 M6 6l2.5 2.5 M15.5 15.5 18 18 M6 18l2.5-2.5 M15.5 8.5 18 6',
    scan: 'M3 7V4h3 M18 4h3v3 M21 17v3h-3 M6 20H3v-3 M7 12h10',
    search: 'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14Z M21 21l-5-5',
    close: 'M6 6l12 12 M18 6 6 18',
    edit: 'M4 20h4L19 9l-4-4L4 16z M14 6l4 4',
    check: 'M5 12l5 5 9-10',
    alert: 'M12 3 2 20h20z M12 10v4 M12 17h.01',
    history: 'M3 12a9 9 0 1 0 3-6.7L3 8 M3 3v5h5 M12 7v5l3 2',
    info: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z M12 11v5 M12 8h.01',
  }
</script>

<svg
  class={cls}
  width={size}
  height={size}
  viewBox="0 0 24 24"
  fill="none"
  stroke="currentColor"
  stroke-width="1.8"
  stroke-linecap="round"
  stroke-linejoin="round"
  aria-hidden="true"
>
  <path d={PATHS[name] ?? PATHS.alert} />
</svg>
