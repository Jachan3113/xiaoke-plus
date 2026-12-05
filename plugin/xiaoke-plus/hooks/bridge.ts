// 背景視窗按鈕和小克工作室共用的動作，以及 mod 和工作室之間的連線。
//
// 工作室（tools/studio_app.pyw）是另一個程式，不能直接呼叫 mod，所以兩邊透過 code/.studio/ 裡的兩個檔案交換：
//   inbox.json  工作室寫：{ "id": "…", "action": "preview" | "all" | "refresh", "key": "my:<檔名>" }
//   state.json  mod 寫：畫面上是什麼、模式、側欄寬度、遮罩、最後處理的 inbox id（工作室拿來顯示和當預覽預設值）
// mod 每 2 秒看一次 inbox 的修改時間；有新的才讀。每個開著的 Claude 工作階段都會照做。
import type { EngineInterface } from 'claude-code'

import { KEY, MY, PREVIEW_SECONDS, S, folderDir, getter, pythonOf, settings, shownTitle } from './core'
import { showKey } from './gallery'

export type How = 'preview' | 'here' | 'all'

/** 預覽（8 秒後還原）、本對話（不寫儲存，輪播暫停）、全部（寫進 look）。 */
export async function listAction($: EngineInterface, key: string, how: How, quiet = false) {
  S.demo = undefined
  const name = key.startsWith(MY) ? key.slice(MY.length).replace(/\.svg$/i, '') : key
  let problem: string | undefined
  if (how === 'preview') {
    const before = S.preview !== undefined ? S.preview.before : S.shown
    problem = await showKey($, key)
    S.preview = { before, until: (await $.clock.now()) + PREVIEW_SECONDS * 1000 }
    if (!quiet) $.ui.toast(problem ?? `預覽「${name}」${PREVIEW_SECONDS} 秒，之後自動還原。`)
  } else {
    S.preview = undefined
    S.hold = how === 'here'
    if (how === 'all') await $.store.set(KEY.look, key)
    problem = await showKey($, key)
    if (!quiet) {
      $.ui.toast(problem ?? (how === 'all' ? `已套用「${name}」，之後的對話都用它。` : `只有這個對話換成「${name}」。`))
    }
  }
  $.ui.invalidate('ui.render')
  await writeState($)
  return problem
}

// ---------- 和工作室互通 ----------

let inboxSeen = -1 // inbox.json 上次看到的修改時間；-1 = 還沒看過（第一次只記下來，不重播舊指令）
let lastHandled = ''
let lastState = ''
let lastWrite = 0

async function studioDir($: EngineInterface): Promise<string | undefined> {
  const dir = await folderDir($)
  return dir === undefined ? undefined : `${dir}/code/.studio`
}

export async function writeState($: EngineInterface) {
  const sd = await studioDir($)
  if (sd === undefined) return
  const get = getter($)
  const s = await settings(get)
  const stored = await get(KEY.look)
  const state = {
    shown: S.shown ?? null,
    title: shownTitle(),
    mode: typeof stored === 'string' ? stored : null,
    hold: S.hold,
    preview: S.preview !== undefined,
    bubble: s.veil,
    interval: s.interval,
    handled: lastHandled,
  }
  const text = JSON.stringify(state)
  const now = await $.clock.now()
  // 沒變也每 20 秒寫一次：工作室看 `at` 判斷 Claude 還連著
  if (text === lastState && now - lastWrite < 20_000) return
  lastState = text
  lastWrite = now
  try {
    await $.fs.write(`${sd}/state.json`, JSON.stringify({ ...state, at: now }, null, 1))
  } catch {
    // 寫不進去就算了，工作室會顯示「沒連上」
  }
}

export async function pollInbox($: EngineInterface) {
  const sd = await studioDir($)
  if (sd === undefined) return
  let mtime: number
  try {
    const st = await $.fs.stat(`${sd}/inbox.json`)
    mtime = st.mtimeMs
  } catch {
    if (inboxSeen < 0) inboxSeen = 0
    await writeState($)
    return
  }
  if (inboxSeen < 0) {
    inboxSeen = mtime
    await writeState($)
    return
  }
  if (mtime === inboxSeen) {
    await writeState($)
    return
  }
  inboxSeen = mtime
  let msg: { id?: unknown; action?: unknown; key?: unknown }
  try {
    msg = JSON.parse(String(await $.fs.read(`${sd}/inbox.json`)))
  } catch {
    return
  }
  const id = String(msg.id ?? '')
  if (id === '' || id === lastHandled) return
  lastHandled = id
  const key = typeof msg.key === 'string' ? msg.key : ''
  if (msg.action === 'refresh') {
    $.ui.invalidate('ui.render') // 圖庫變了（存了新圖、刪了圖）：重畫視窗
    if (key !== '' && S.shown === key) await showKey($, key) // 正在顯示的那張被重存：重畫背景
  } else if ((msg.action === 'preview' || msg.action === 'all') && key !== '') {
    await listAction($, key, msg.action, false)
  }
  await writeState($)
}

/** 開小克工作室。工作室自己會留在背景（伺服器 + Edge app 視窗）；已經開著就只把視窗叫出來。 */
export async function launchStudio($: EngineInterface, image?: string): Promise<string> {
  const dir = await folderDir($)
  if (dir === undefined) return '外掛裡找不到 folder.txt，不知道工作室在哪。'
  try {
    // 啟動器很快就結束：它把伺服器交給一個脫離的 pythonw 行程，再開視窗
    const res = await $.process.run([await pythonOf($), `${dir}/tools/studio_app.pyw`, '--from-mod', ...(image ? ['--image', image] : [])], { timeoutMs: 20_000 })
    const out = String(res.stdout || res.stderr).trim().split(/\r?\n/).slice(-1)[0] ?? ''
    if (res.exitCode !== 0) return `工作室沒開成：${out || `結束碼 ${res.exitCode}`}`
    return out || '已開啟小克工作室。'
  } catch (err) {
    return `工作室沒開成：${String(err).slice(0, 120)}`
  }
}
