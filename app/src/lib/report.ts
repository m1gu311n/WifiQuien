import { askSave } from './learn'
import { reports } from './system'

/** Pregunta dónde y guarda el informe de la red. Devuelve la ruta, o `null` si se cancela. */
export async function saveNetworkReport(ext: 'pdf' | 'html'): Promise<string | null> {
  const path = await askSave(`informe-wifiquien.${ext}`, ext.toUpperCase(), [ext])
  if (!path) return null
  await reports.network(path)
  return path
}
