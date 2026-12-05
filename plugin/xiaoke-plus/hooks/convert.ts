// 把圖轉成 SVG（tools/trace.py）、產生縮圖（tools/thumbs.py）。
import type { EngineInterface } from 'claude-code'

import { S, folderDir, pythonOf, stem } from './core'
import { missingThumbs, waitingImages } from './gallery'

type Traced = { ok: boolean; text: string }

export async function runTrace($: EngineInterface, image: string, out: string, flags: string[] = []): Promise<Traced> {
  const dir = await folderDir($)
  if (dir === undefined) return { ok: false, text: '找不到 folder.txt' }
  try {
    const res = await $.process.run([await pythonOf($), `${dir}/tools/trace.py`, `${dir}/code/${image}`, out, ...flags], { timeoutMs: 280_000 })
    if (res.exitCode !== 0) {
      const tail = String(res.stderr || res.stdout).trim().split(/\r?\n/).slice(-2).join(' ')
      return { ok: false, text: tail || `結束碼 ${res.exitCode}` }
    }
    return { ok: true, text: String(res.stdout).trim().split(/\r?\n/).slice(-1)[0] ?? '完成' }
  } catch (err) {
    return { ok: false, text: `無法執行 Python（${String(err).slice(0, 100)}）` }
  }
}

let thumbing = false

/** 缺縮圖就補（每張幾秒）。不出聲。 */
export async function makeThumbs($: EngineInterface): Promise<void> {
  if (thumbing) return
  thumbing = true
  try {
    if (!(await missingThumbs($))) return
    const dir = await folderDir($)
    if (dir === undefined) return
    await $.process.run([await pythonOf($), `${dir}/tools/thumbs.py`], { timeoutMs: 240_000 })
    $.ui.invalidate('ui.render')
  } catch {
    // 縮圖只是好看，失敗就算了
  } finally {
    thumbing = false
  }
}

/** 把還沒有成品的原圖都轉掉，再補縮圖。沒事做的時候不出聲。 */
export async function convertWaiting($: EngineInterface, retry = false): Promise<string[]> {
  if (S.converting) return []
  const dir = await folderDir($)
  if (dir === undefined) return []
  if (retry) S.failed.clear()
  const todo = (await waitingImages($)).filter(n => !S.failed.has(n))
  const lines: string[] = []
  S.converting = true
  try {
    for (const image of todo) {
      $.ui.toast(`正在轉換 ${image}…（細節多的圖最多要一分鐘）`)
      const res = await runTrace($, image, `${dir}/code/done/${stem(image)}.svg`)
      if (res.ok) {
        lines.push(`已轉換 ${image}：${res.text}`)
      } else {
        S.failed.add(image)
        lines.push(`轉換失敗 ${image}：${res.text}。可以用 /xiaoke studio 在工作室裡手動轉，或排除問題後打 /xiaoke convert 重試。`)
      }
    }
    await makeThumbs($)
  } finally {
    S.converting = false
  }
  for (const line of lines) $.ui.toast(line.slice(0, 200))
  if (lines.length > 0) $.ui.invalidate('ui.render')
  return lines
}
