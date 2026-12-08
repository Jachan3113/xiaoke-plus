// 共用：儲存鍵、設定讀取、執行中的狀態、資料夾位置、畫內建主題。
import type { EngineInterface, ThemeSetArgs } from 'claude-code'

import { DEFAULT_LOOK, DEFAULT_VEIL, LOOKS, findLook, lookArgs, type Look } from './looks'
import { SLOT_NAMES, autoLookId, formatOffset, localMoment, newRot, slotOf, type Rot } from './schedule'

// ---------- $.store 的鍵 ----------
export const KEY = {
  look: 'look', // 內建 id、`auto`、`my:<檔名>`、`mine`、`mix`、`builtin`
  tz: 'tz',
  veil: 'bubble', // 文字底色濃度（舊鍵 'veil' 是整欄遮罩，不再讀）
  interval: 'interval',
  fit: 'fit',
  align: 'align',
  bar: 'bar', // true = 顯示輸入框上方的按鈕列（預設不顯示）
} as const

export const AUTO = 'auto'
export const MY = 'my:'
export const MINE = 'mine'
export const MIX = 'mix'
export const BUILTIN = 'builtin'
// 會照間隔換圖的模式。AUTO（依時段）也算：輪的是這個時段的圖。
export const isRotation = (mode: unknown): mode is string => mode === MINE || mode === MIX || mode === BUILTIN || mode === AUTO

export const MOVE_PREFIX = 'move:' // move:<內建 id 或 my:檔名>：往右移幾 px
export const MOVE_STEP = 60
export const LEFT_START = 216 // 左側圖的起點：先讓出預設寬度的左側欄
export const DEFAULT_INTERVAL = 10
export const MAX_SVG = 131072
export const CHECK_MS = 10 * 60_000
export const PREVIEW_SECONDS = 8
export const LIST_PANE = 'xk-list'

export type Get = (key: string) => Promise<unknown>
export function getter($: EngineInterface): Get {
  return key => $.store.get(key)
}

export const asNumber = (value: unknown): number | undefined =>
  typeof value === 'number' && Number.isFinite(value) ? value : undefined

export const stem = (name: string) => name.replace(/\.[^.]+$/, '')

// ---------- 執行中的狀態（模組變數；重新載入 mod 會歸零，$.store 的設定會留著） ----------

export const S = {
  /** 畫面上現在是什麼：內建 id，或 `my:<檔名>`。 */
  shown: undefined as string | undefined,
  lastChange: 0,
  /** 只在這個對話釘住（不寫進儲存）；輪播和自動排程暫停，直到下一個換背景指令。 */
  hold: false,
  preview: undefined as { before: string | undefined; until: number } | undefined,
  customSvg: '',
  customSvgMobile: '',
  customFx: false,
  customName: '',
  customSide: undefined as 'left' | 'right' | undefined,
  /** 現在這張的面板色（#rrggbb），指令輸出的底色用。 */
  panel: undefined as string | undefined,
  customCounter: 0,
  rot: newRot() as Rot,
  converting: false,
  failed: new Set<string>(),
  demo: undefined as { ids: string[]; index: number; nextAt: number; stepMs: number } | undefined,
  /** list 視窗現在開的分頁。 */
  tab: 'mine' as 'mine' | 'builtin' | 'settings' | 'help',
}

/** 這些狀態期間不輪播、不自動換。 */
export function busy(): boolean {
  return S.demo !== undefined || S.hold || S.preview !== undefined
}

/** 下了換背景的指令：結束預覽、本對話固定。 */
export function settle() {
  S.hold = false
  S.preview = undefined
}

// ---------- 設定 ----------

/** 使用者把這張移到哪裡；沒移過就是起點。 */
export async function moveOf(get: Get, key: string, side: 'left' | 'right' | undefined): Promise<number> {
  return asNumber(await get(MOVE_PREFIX + key)) ?? (side === 'left' ? LEFT_START : 0)
}
export async function veilOf(get: Get): Promise<number> {
  return asNumber(await get(KEY.veil)) ?? DEFAULT_VEIL
}
export async function intervalOf(get: Get): Promise<number> {
  return asNumber(await get(KEY.interval)) ?? DEFAULT_INTERVAL
}
export async function offsetOf(get: Get, now: number): Promise<number> {
  return asNumber(await get(KEY.tz)) ?? -new Date(now).getTimezoneOffset()
}

export type Settings = { veil: number; interval: number }

export async function settings(get: Get): Promise<Settings> {
  return {
    veil: await veilOf(get),
    interval: await intervalOf(get),
  }
}

// ---------- 內建主題 ----------

export type Choice = { look: Look; isAuto: boolean }

export async function chosen(get: Get, now: number): Promise<Choice> {
  const stored = await get(KEY.look)
  if (stored === AUTO) {
    const moment = localMoment(now, await offsetOf(get, now))
    const id = autoLookId(moment, id => LOOKS[id] !== undefined)
    return { look: LOOKS[id] ?? LOOKS[DEFAULT_LOOK]!, isAuto: true }
  }
  const look = findLook(typeof stored === 'string' ? stored : DEFAULT_LOOK) ?? LOOKS[DEFAULT_LOOK]!
  return { look, isAuto: false }
}

export async function clockLine(get: Get, now: number): Promise<string> {
  const offset = await offsetOf(get, now)
  const m = localMoment(now, offset)
  const hhmm = `${String(m.hour).padStart(2, '0')}:${String(m.minute).padStart(2, '0')}`
  const set = asNumber(await get(KEY.tz)) === undefined ? '' : '，手動設的'
  return `現在 ${m.month}/${m.date} ${hhmm}（${formatOffset(offset)}${set}），算${SLOT_NAMES[slotOf(m.hour)]}`
}

/** 設主題。舊版引擎不認得 `style` 會整個拒絕，就拿掉文字底再設一次。 */
export async function setTheme($: EngineInterface, args: ThemeSetArgs) {
  try {
    return await $.theme.set(args)
  } catch (err) {
    if (args.style === undefined) throw err
    const { style: _, ...rest } = args
    return await $.theme.set(rest)
  }
}

export async function show($: EngineInterface, look: Look) {
  const veil = await veilOf(getter($))
  const set = await setTheme($, lookArgs(look, veil))
  S.shown = look.id
  const backdrop = look.args.backdrop
  S.panel = backdrop !== undefined && 'scene' in backdrop && backdrop.glass !== false ? backdrop.glass?.tint : undefined
  S.lastChange = await $.clock.now()
  return set
}

// ---------- 資料夾 ----------

export async function folderDir($: EngineInterface): Promise<string | undefined> {
  try {
    return String(await $.fs.read(`${$.plugin.root}/folder.txt`)).trim().replace(/[\\/]+$/, '').replace(/\\/g, '/')
  } catch {
    return undefined
  }
}

export async function pythonOf($: EngineInterface): Promise<string> {
  try {
    const text = String(await $.fs.read(`${$.plugin.root}/python.txt`)).trim()
    if (text !== '') return text.replace(/\\/g, '/')
  } catch {
    // 沒有 python.txt：用 PATH 上的 python
  }
  return 'python'
}

/** 畫面上那張的名字，給人看的。 */
export function shownTitle(): string {
  const s = S.shown
  if (s === undefined) return '（還沒顯示）'
  if (s.startsWith(MY)) return stem(s.slice(MY.length))
  return LOOKS[s]?.title ?? s
}
