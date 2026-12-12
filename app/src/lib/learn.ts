// Aprender: tipos y llamadas a los comandos de Rust.
import { invoke } from '@tauri-apps/api/core'
import { open as openDialog, save as saveDialog } from '@tauri-apps/plugin-dialog'
import { openPath } from '@tauri-apps/plugin-opener'

export interface Module { code: string; name: string; level: string }
export interface Topic { id: string; icon: string; name: string; summary: string; lessons: string[]; modules: string[]; needs_lab: boolean }
export interface ExerciseSet { name: string; kinds: string[] }
export interface Overview {
  levels: [string, string][]
  modules: Module[]
  topics: Topic[]
  kinds: Record<string, string>
  exercise_sets: Record<string, ExerciseSet[]>
  bank_size: number
  lab_script: string[]
}
export interface LessonCard { title: string; module: string; body: string; command: string; hint: string }
export interface Question { module: string; text: string; options: string[]; correct: number; why: string }
export interface Case { id: string; module: string; title: string; situation: string; options: string[]; correct: number; explanation: string; fix: string }
export interface Term { term: string; text: string; level: string }
export interface Progress { done: string[]; lab_done: boolean; topics_done: number; topics_total: number; percent: number; complete: boolean }
export interface Exercise { id: string; kind: string; question: string; expected: string; how: string }
export interface ResultRow { id: string; question: string; command: string; answer: string; expected: string | null; ok: boolean | null }
export interface Step { id: string; question: string; command: string; hint: string }
export interface PracticeResult { rows: ResultRow[]; good: number; total: number; network: string }
export interface Submission {
  file: string; student: string; group: string; date: string; ok: number; total: number
  answers: Record<string, { answer: string; ok: boolean | null }>
  intact: boolean; grade10: number | null
}
export interface QuestionStat { id: string; question: string; right: number; answered: number }
export interface TeacherImport { subs: Submission[]; errors: string[]; stats: QuestionStat[] }
export interface Ipv4Info {
  ip: string; prefix: number; network: string; netmask: string; wildcard: string; broadcast: string; first: string
  last: string; hosts: number; total: number; kind: string; klass: string; ip_bits: string; mask_bits: string
  net_bits: string; host_bits: string
}
export interface SubnetRow { network: string; broadcast: string }
export interface VlsmRow { name: string; needed: number; prefix: number; network: string; first: string; last: string; broadcast: string; capacity: number; waste: number }
export interface VlsmPlan { base: string; rows: VlsmRow[]; used: number; free: string[] }
export interface Ipv6Info { address: string; compressed: string; exploded: string; prefix: number | null; network: string | null; kind: string; subnets_64: string | null }
export interface LearnContext { network: string | null; local_ip: string | null; local_mac: string | null }
export interface Layer { name: string; lines: string[] }
export interface Packet { number: number; time: number; length: number; src: string; dst: string; protocol: string; summary: string; layers: Layer[] }
export interface Capture {
  packets: Packet[]; truncated: boolean
  stats: { packets: number; protocols: [string, number][]; talkers: [string, number][]; duration: number; bytes: number }
}
export interface LabState { on: boolean; step: number; script: string[] }

export const learn = {
  overview: () => invoke<Overview>('learn_overview'),
  cards: (level: string | null, module: string | null) => invoke<LessonCard[]>('learn_cards', { level, module }),
  lessons: (topic: string) => invoke<LessonCard[]>('learn_lessons', { topic }),
  progress: () => invoke<Progress>('learn_progress'),
  topicQuiz: (topic: string) => invoke<Question[]>('learn_topic_quiz', { topic }),
  topicResult: (topic: string, score: number, total: number) => invoke<Progress>('learn_topic_result', { topic, score, total }),
  resetProgress: () => invoke<Progress>('learn_reset_progress'),
  certName: () => invoke<string>('learn_cert_name'),
  saveCertificate: (name: string, path: string) => invoke<string>('learn_save_certificate', { name, path }),
  quiz: (level: string | null, module: string | null, count: number) => invoke<Question[]>('learn_quiz', { level, module, count }),
  cases: (level: string | null, module: string | null) => invoke<Case[]>('learn_cases', { level, module }),
  glossary: (query: string) => invoke<Term[]>('learn_glossary', { query }),
  commands: (query: string) => invoke<[string, string, string, string][]>('learn_commands', { query }),
  exam: (seed: number, kinds: string[], count: number) => invoke<Exercise[]>('learn_exam', { seed, kinds, count }),
  gradeExam: (exercises: Exercise[], answers: Record<string, string>) => invoke<ResultRow[]>('learn_grade_exam', { exercises, answers }),
  practiceSteps: (level: string) => invoke<Step[]>('practice_steps', { level }),
  practiceGrade: (level: string, answers: Record<string, string>) => invoke<PracticeResult>('practice_grade', { level, answers }),
  saveWorksheet: (rows: ResultRow[], student: string, network: string, path: string) =>
    invoke<void>('save_worksheet', { rows, student, network, path }),
  exportForTeacher: (rows: ResultRow[], student: string, network: string, path: string) =>
    invoke<void>('export_for_teacher', { rows, student, network, path }),
  teacherImport: (paths: string[]) => invoke<TeacherImport>('teacher_import', { paths }),
  teacherCsv: (paths: string[], path: string) => invoke<void>('teacher_export_csv', { paths, path }),
  ipv4: (text: string) => invoke<Ipv4Info>('calc_ipv4', { text }),
  split: (network: string, prefix: number) => invoke<SubnetRow[]>('calc_split', { network, prefix }),
  vlsm: (base: string, needs: { name: string; hosts: number }[]) => invoke<VlsmPlan>('calc_vlsm', { base, needs }),
  ipv6: (text: string) => invoke<{ eui64: string | null; info: Ipv6Info }>('calc_ipv6', { text }),
  facts: () => invoke<LearnContext>('my_network_facts'),
  pcap: (path: string) => invoke<Capture>('pcap_open', { path }),
  labState: () => invoke<LabState>('lab_state'),
  labEnter: () => invoke<void>('lab_enter'),
  labExit: () => invoke<void>('lab_exit'),
  labReset: () => invoke<void>('lab_reset'),
}

/** Diálogo «Guardar como». Devuelve null si se cancela. */
export async function askSave(name: string, label: string, ext: string[]): Promise<string | null> {
  return await saveDialog({ defaultPath: name, filters: [{ name: label, extensions: ext }] })
}

/** Diálogo «Abrir» de uno o varios archivos. */
export async function askOpen(label: string, ext: string[], multiple = false): Promise<string[]> {
  const r = await openDialog({ multiple, filters: [{ name: label, extensions: ext }] })
  if (!r) return []
  return Array.isArray(r) ? r : [r]
}

export async function openFile(path: string) {
  await openPath(path)
}

/** Nombre seguro para un archivo («Ana Pérez» → «Ana Pérez», sin símbolos raros). */
export function fileSafe(s: string): string {
  return [...s.trim()].filter((c) => /[\p{L}\p{N} _-]/u.test(c)).join('').slice(0, 40) || 'alumno'
}

export const LEVEL_NAME: Record<string, string> = { SMR: 'Básico', ASIR: 'Avanzado' }
