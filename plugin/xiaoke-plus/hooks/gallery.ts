// 你自己的圖：圖庫、版面記錄、畫成背景、輪播、左右移動。
import type { EngineInterface } from 'claude-code'

import { CLEAR_GLASS, DEFAULT_LOOK, LOOKS, textBoxes, shiftStyle, type Look } from './looks'
import { appColors } from './appcolors'
import type { XkTheme } from './appcolors'
import { candidates, localMoment, pickRotation, slotOf, tagOf } from './schedule'
import { AUTO, BUILTIN, KEY, MAX_SVG, MIX, MY, S, folderDir, getter, offsetOf, setTheme, show, stem, veilOf, MOVE_PREFIX, moveOf } from './core'

export const CUSTOM_PREFIX = 'xkc-'
export const IMAGE_EXT = /\.(png|jpe?g|webp)$/i
const FX_BLOCK = /<!--xkfx-->[^]*?<!--\/xkfx-->/
// 別處做的動態 SVG（CSS 或 SMIL 動畫）
const ANIMATED = /@keyframes|<animate|<set\b/i

type Entry = { name: string; kind: string; mtimeMs?: number; size?: number }

async function listDir($: EngineInterface, path: string): Promise<Entry[]> {
  try {
    return (await $.fs.list(path)) as Entry[]
  } catch {
    return []
  }
}

export async function codeEntries($: EngineInterface): Promise<Entry[]> {
  const dir = await folderDir($)
  return dir === undefined ? [] : listDir($, `${dir}/code`)
}

async function doneEntries($: EngineInterface): Promise<Entry[]> {
  const dir = await folderDir($)
  if (dir === undefined) return []
  return (await listDir($, `${dir}/code/done`)).filter(x => x.kind === 'file' && /\.svg$/i.test(x.name))
}

/** code/done 裡的成品（檔名，含 .svg）。 */
export async function customNames($: EngineInterface): Promise<string[]> {
  return (await doneEntries($)).map(x => x.name).sort((a, b) => a.localeCompare(b))
}

// ---------- 版面記錄 <!--xk:{...}--> ----------
// 編輯器（tools/studio.py add_record）寫在 <svg> 開頭後：臉在圖的哪裡、圖釘在哪一邊、圖兩側的底色、
// 左右底色的分界和漸變、介面配色、原圖檔名（src）。有記錄的圖會像內建主題一樣跟著側欄移動。

export type XkRecord = {
  face: { x: number; y: number }
  side: 'left' | 'right'
  bg: [string, string]
  split?: number
  soft?: number
  theme?: XkTheme
  src?: string
}

const ANCHOR_KEYS = ['surface-1', 'surface-2', 'surface-3', 'text-primary', 'text-secondary', 'text-muted']
const HEX = /^#[0-9a-f]{6}$/i

function themeOf(raw: any): XkTheme | undefined {
  if (raw === null || typeof raw !== 'object' || !HEX.test(String(raw.accent))) return undefined
  const anchors: Record<string, string> = {}
  for (const k of ANCHOR_KEYS) if (HEX.test(String(raw.anchors?.[k]))) anchors[k] = String(raw.anchors[k])
  if (anchors['text-primary'] === undefined || anchors['surface-1'] === undefined) return undefined
  return { mode: raw.mode === 'dark' ? 'dark' : 'light', accent: String(raw.accent), anchors }
}

export function recordOf(text: string): XkRecord | undefined {
  const m = /<!--xk:(\{[^]*?\})-->/.exec(text.slice(0, 3000))
  if (m === null) return undefined
  try {
    const r = JSON.parse(m[1]!) as Partial<XkRecord> & Record<string, unknown>
    const x = Number(r.face?.x)
    const y = Number(r.face?.y)
    const hex = (v: unknown, d: string) => (typeof v === 'string' && /^#[0-9a-f]{3,8}$/i.test(v) ? v : d)
    if (!Number.isFinite(x) || !Number.isFinite(y)) return undefined
    return {
      face: { x: Math.min(Math.max(x, 0), 1), y: Math.min(Math.max(y, 0), 1) },
      side: r.side === 'right' ? 'right' : 'left',
      bg: [hex(r.bg?.[0], '#ffffff'), hex(r.bg?.[1], '#ffffff')],
      split: Number.isFinite(Number(r.split)) && Number(r.split) >= 0 && Number(r.split) <= 1 ? Number(r.split) : undefined,
      soft: Number.isFinite(Number(r.soft)) && Number(r.soft) > 0 && Number(r.soft) <= 1 ? Number(r.soft) : undefined,
      theme: themeOf(r.theme),
      src: typeof r.src === 'string' && r.src !== '' ? r.src : undefined,
    }
  } catch {
    return undefined
  }
}

// 只讀每張成品的開頭，依修改時間快取。
const heads = new Map<string, { mtime: number; rec: XkRecord | undefined }>()

export async function recordFor($: EngineInterface, name: string, mtime = 0): Promise<XkRecord | undefined> {
  const hit = heads.get(name)
  if (hit !== undefined && hit.mtime === mtime && mtime > 0) return hit.rec
  const dir = await folderDir($)
  if (dir === undefined) return undefined
  try {
    const text = String(await $.fs.read(`${dir}/code/done/${name}`, { length: 3000 } as any))
    const rec = recordOf(text)
    heads.set(name, { mtime, rec })
    return rec
  } catch {
    return undefined
  }
}

/** 還沒轉成 SVG 的原圖：成品檔名（去掉時段標籤）或成品記錄的 src 都對不上的。 */
export async function waitingImages($: EngineInterface): Promise<string[]> {
  const done = await doneEntries($)
  const converted = new Set(done.map(n => tagOf(n.name).base.toLowerCase()))
  for (const d of done) {
    const src = (await recordFor($, d.name, d.mtimeMs ?? 0))?.src
    if (src !== undefined) converted.add(stem(src).toLowerCase())
  }
  return (await codeEntries($))
    .filter(x => x.kind === 'file' && IMAGE_EXT.test(x.name) && !converted.has(stem(x.name).toLowerCase()))
    .map(x => x.name)
}

// ---------- 縮圖（tools/thumbs.py 產生，約 8k 字元） ----------

const thumbCache = new Map<string, { mtime: number; svg: string | undefined }>()

async function readThumb($: EngineInterface, path: string): Promise<string | undefined> {
  let mtime = 0
  try {
    const st = await $.fs.stat(path)
    if (st.kind !== 'file') return undefined
    mtime = st.mtimeMs
  } catch {
    return undefined
  }
  const hit = thumbCache.get(path)
  if (hit !== undefined && hit.mtime === mtime) return hit.svg
  let svg: string | undefined
  try {
    const text = String(await $.fs.read(path))
    svg = /<svg\b/i.test(text) && text.length < 40_000 ? text : undefined
  } catch {
    svg = undefined
  }
  thumbCache.set(path, { mtime, svg })
  return svg
}

export async function thumbOf($: EngineInterface, key: string): Promise<string | undefined> {
  if (key.startsWith(MY)) {
    const dir = await folderDir($)
    return dir === undefined ? undefined : readThumb($, `${dir}/code/done/.thumbs/${key.slice(MY.length)}`)
  }
  return readThumb($, `${$.plugin.root}/thumbs/${key}.svg`)
}

export async function missingThumbs($: EngineInterface): Promise<boolean> {
  const dir = await folderDir($)
  if (dir === undefined) return false
  const have = new Set((await listDir($, `${dir}/code/done/.thumbs`)).map(x => x.name))
  return (await customNames($)).some(n => !have.has(n))
}

// ---------- 畫成背景 ----------

// 像內建主題那樣：整張圖釘在原本那一側（offset 是使用者移的距離）；圖外的空白用左右兩個底色補。
// offset 為 undefined（手機）時不移動。
export function followSvg(text: string, rec: XkRecord, offset: number | undefined): string | undefined {
  const open = /<svg\b([^>]*)>/i.exec(text)
  const close = text.lastIndexOf('</svg>')
  if (open === null || close < 0) return undefined
  const vb = /viewBox\s*=\s*"\s*([-\d.]+)[\s,]+([-\d.]+)[\s,]+([\d.]+)[\s,]+([\d.]+)\s*"/i.exec(open[1]!)
  if (vb === null || Number(vb[3]) <= 0 || Number(vb[4]) <= 0) return undefined
  let inner = text.slice(open.index + open[0].length, close)
  // 動態粒子（tools/fx.py）：從圖裡拿出來，鋪在整個視窗上，不跟著圖移動
  const fxm = FX_BLOCK.exec(inner)
  const fx = fxm === null ? '' : fxm[0]
  if (fxm !== null) inner = inner.replace(fx, '')
  // 成品自帶的底（tools/trace.py：圖正中間硬切兩色）拿掉，只用下面照分界和柔化鋪的底，圖的邊緣才不會多一條線
  inner = inner.replace(/(<\/defs>)(?:<rect [^>]*\/>){1,2}(?=<g transform="translate\()/, '$1')
  const style = offset === undefined ? '' : ` style="${shiftStyle(offset)}"`
  const pin = rec.side === 'right' ? 'xMax' : 'xMin'
  const sp = rec.split ?? 0.5
  const soft = rec.soft ?? 0
  const bg =
    soft > 0
      ? `<defs><linearGradient id="xkbg" x1="${sp - soft / 2}" x2="${sp + soft / 2}" y1="0" y2="0"><stop offset="0" stop-color="${rec.bg[0]}"/><stop offset="1" stop-color="${rec.bg[1]}"/></linearGradient></defs><rect width="100%" height="100%" fill="url(#xkbg)"/>`
      : `<rect width="100%" height="100%" fill="${rec.bg[0]}"/><rect x="${sp * 100}%" width="${(1 - sp) * 100}%" height="100%" fill="${rec.bg[1]}"/>`
  return (
    `<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%">${bg}<g class="mv"${style}>` +
    `<svg class="pic" x="0" y="0" width="100%" height="100%" viewBox="${vb[1]} ${vb[2]} ${vb[3]} ${vb[4]}" preserveAspectRatio="${pin}YMin meet" overflow="visible">${inner}</svg></g>${fx}</svg>`
  )
}

export function fitSvg(text: string, fit: string, align: string): string {
  const slice = fit === 'contain' ? 'meet' : 'slice'
  const x = align === 'left' ? 'xMin' : align === 'right' ? 'xMax' : 'xMid'
  return text.replace(/<svg\b([^>]*)>/i, (_m, attrs: string) => {
    let a = attrs.replace(/\s(width|height|preserveAspectRatio)\s*=\s*("[^"]*"|'[^']*')/gi, '')
    if (!/xmlns\s*=/.test(a)) a += ' xmlns="http://www.w3.org/2000/svg"'
    return `<svg${a} width="100%" height="100%" preserveAspectRatio="${x}YMid ${slice}">`
  })
}

/** 沒有版面記錄的圖要移動：整張包一層再平移。 */
function moveSvg(svg: string, px: number): string {
  if (px === 0) return svg
  const inner = svg.slice(Math.max(0, svg.search(/<svg\b/i)))
  return `<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%"><g style="${shiftStyle(px)}">${inner}</g></svg>`
}

/** 把你的一張圖畫成背景。回傳問題，或 undefined 代表畫好了。 */
export async function showCustom($: EngineInterface, name: string): Promise<string | undefined> {
  if (/[\\/]/.test(name) || name.startsWith('.')) return `${name} 不是 code/done 裡的檔名`
  const dir = await folderDir($)
  if (dir === undefined) return '外掛裡找不到 folder.txt'
  let text: string
  try {
    text = String(await $.fs.read(`${dir}/code/done/${name}`))
  } catch {
    return `找不到 ${name}（code/done 裡沒有這張了？）`
  }
  if (!/<svg\b/i.test(text)) return `${name} 不是 SVG`
  // 別處做的 SVG（官方範例、社群、自己畫的）也收；引擎會拒絕的先講清楚
  if (/<image\b|data:image\//i.test(text)) return `${name} 裡面嵌了點陣圖，背景只收純向量：把原圖放進工作室轉成向量`
  if (/<script\b|<foreignObject\b/i.test(text)) return `${name} 含 script 或 foreignObject，背景不收`
  const get = getter($)
  const fit = String((await get(KEY.fit)) ?? 'cover')
  const align = String((await get(KEY.align)) ?? 'center')
  const rec = recordOf(text)
  const offset = await moveOf(get, MY + name, rec?.side)
  const followed = rec === undefined ? undefined : followSvg(text, rec, offset)
  const svg = followed ?? moveSvg(fitSvg(text, fit, align), offset)
  if (svg.length > MAX_SVG) return `${name} 有 ${svg.length} 字元，上限是 ${MAX_SVG}`
  // 手機畫面窄：不套用移動。
  S.customSvgMobile = rec === undefined ? svg : (followSvg(text, rec, undefined) ?? svg)
  const veil = await veilOf(get)
  S.customSvg = svg
  // 有動態（工作室的粒子，或別處做的 CSS／SMIL 動畫）：要用 isInteractive 畫，動畫才會跑
  S.customFx = svg.includes('<!--xkfx-->') || ANIMATED.test(svg)
  S.customName = name
  S.customSide = rec?.side
  S.customCounter += 1
  S.shown = MY + name
  S.lastChange = await $.clock.now()
  // 圖帶了配色就連 Code 介面一起變色（和內建主題用同一個 makeColors）；沒有就維持原本的顏色。
  let colors: unknown
  let tint: string | undefined
  if (rec?.theme !== undefined) {
    const made = appColors(rec.theme, rec.bg[0], `小克 · ${stem(name)}`)
    colors = made.colors
    if (made.problem === undefined) tint = rec.theme.anchors['surface-1']
    // 套不上時要說出來，不然看起來只是「沒變色」。
    else await $.ui.toast(`這張圖的介面配色沒套上：${made.problem}`)
  }
  S.panel = tint
  const set = await setTheme($, {
    ...(colors === undefined ? {} : { colors }),
    backdrop: { scene: `${CUSTOM_PREFIX}${S.customCounter}`, glass: CLEAR_GLASS },
    ...textBoxes(veil, tint),
  } as any)
  return set.isDrawn ? undefined : set.reason
}

/** key 是內建 id，或 `my:<檔名>`。 */
export async function showKey($: EngineInterface, key: string): Promise<string | undefined> {
  if (key.startsWith(MY)) return showCustom($, key.slice(MY.length))
  const look = LOOKS[key]
  if (look === undefined) return `沒有「${key}」`
  const set = await show($, look)
  return set.isDrawn ? undefined : set.reason
}

export async function rotateNow($: EngineInterface, mode: string): Promise<string | undefined> {
  const now = await $.clock.now()
  const moment = localMoment(now, await offsetOf(getter($), now))
  const slot = slotOf(moment.hour)
  const names = mode === BUILTIN ? [] : await customNames($)
  const pool: Array<{ key: string; custom?: string; id?: string; tag?: ReturnType<typeof tagOf>['tag'] }> = names.map(n => ({
    key: MY + n,
    custom: n,
    tag: tagOf(n).tag,
  }))
  if (mode === AUTO) {
    // 依時段：只放這個時段的圖（標了這個時段的你的圖＋這個時段的內建主題），照間隔輪。
    const mine = pool.filter(p => p.tag === slot)
    pool.length = 0
    pool.push(...mine)
    for (const id of new Set(candidates(moment))) if (LOOKS[id] !== undefined) pool.push({ key: id, id, tag: slot })
  }
  if (mode === MIX || mode === BUILTIN) {
    for (const id of Object.keys(LOOKS)) pool.push({ key: id, id })
  }
  if (pool.length === 0) return '還沒有圖。用 /xiaoke studio 開工作室加圖，或把 png、jpg、webp 丟進 code 資料夾後打 /xiaoke convert。'
  // 先輪完標了這個時段的圖，再輪沒標的，再回來（見 schedule.ts pickRotation）。
  const next = pickRotation(pool, slot, S.rot, S.shown)
  if (next === undefined) return '沒有可以輪播的圖。'
  S.rot = next.rot
  const pick = pool.find(p => p.key === next.key)!
  if (pick.custom !== undefined) return showCustom($, pick.custom)
  const set = await show($, LOOKS[pick.id!]!)
  return set.isDrawn ? undefined : set.reason
}

/** 重畫現在畫面上的東西（移動、改了文字底、fit、align 之後）。 */
export async function redraw($: EngineInterface, fallback: Look) {
  if (S.shown !== undefined && S.shown.startsWith(MY) && S.customName !== '') {
    const problem = await showCustom($, S.customName)
    return problem === undefined ? { isDrawn: true as const } : { isDrawn: false as const, reason: problem }
  }
  return show($, (S.shown !== undefined ? LOOKS[S.shown] : undefined) ?? fallback)
}

/** 左右移動現在這張（負的往左），delta 沒給就歸位。每張各自記住。 */
export async function nudge($: EngineInterface, delta: number | undefined): Promise<string> {
  const key = S.shown
  if (key === undefined) return '還沒有顯示任何圖。'
  const look = LOOKS[key]
  const side = key.startsWith(MY) ? S.customSide : look?.side
  const next = delta === undefined ? null : Math.min(2000, Math.max(-2000, (await moveOf(getter($), key, side)) + delta))
  await $.store.set(MOVE_PREFIX + key, next)
  const set = await redraw($, look ?? LOOKS[DEFAULT_LOOK]!)
  $.ui.invalidate('ui.render')
  if (!set.isDrawn) return set.reason
  return next === null ? '移回起點了。' : `現在移了 ${next}px（正的往右）。`
}
