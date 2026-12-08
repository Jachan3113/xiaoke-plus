import { expect, test } from 'claude-code/testing'

// 一個假的資料夾：code 裡兩張原圖（一張已轉、一張是「雨夜回眸」的來源），code/done 兩張成品和一張縮圖。
const DIR = 'C:/fake'
const REC = '<!--xk:{"face":{"x":0.6,"y":0.2},"side":"left","bg":["#223344","#556677"],"src":"rain.png"}-->'
const FILES: Record<string, string> = {
  'folder.txt': DIR,
  'python.txt': 'C:/py/python.exe',
  [`${DIR}/code/done/p7.svg`]: '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 80"><rect width="100" height="80"/></svg>',
  [`${DIR}/code/done/雨夜回眸.evening.svg`]: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 100">${REC}<rect width="80" height="100"/></svg>`,
  [`${DIR}/code/done/.thumbs/p7.svg`]: '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 8"><rect width="10" height="8" fill="red"/></svg>',
}
const LISTS: Record<string, Array<{ name: string; kind: string; size: number; mtimeMs: number; isLink: boolean }>> = {
  [`${DIR}/code`]: [
    { name: 'p7.jpg', kind: 'file', size: 1, mtimeMs: 1, isLink: false },
    { name: 'rain.png', kind: 'file', size: 1, mtimeMs: 1, isLink: false },
    { name: 'new.webp', kind: 'file', size: 1, mtimeMs: 1, isLink: false },
    { name: 'done', kind: 'dir', size: 0, mtimeMs: 1, isLink: false },
  ],
  [`${DIR}/code/done`]: [
    { name: 'p7.svg', kind: 'file', size: 1, mtimeMs: 5, isLink: false },
    { name: '雨夜回眸.evening.svg', kind: 'file', size: 1, mtimeMs: 6, isLink: false },
  ],
  [`${DIR}/code/done/.thumbs`]: [{ name: 'p7.svg', kind: 'file', size: 1, mtimeMs: 7, isLink: false }],
}

const norm = (p: string) => p.replace(/\\/g, '/')

function engine(on: any, store: Map<string, unknown>, written: Map<string, string>, ran: string[][], themes: any[] = []) {
  const find = (raw: string) => {
    const path = raw.replace(/\\/g, '/')
    const hit = Object.keys(FILES).find(k => path === k || path.endsWith('/' + k))
    return hit === undefined ? undefined : FILES[hit]
  }
  on('command.register', () => ({ value: { command: 'xiaoke' } }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('ui.toast', () => ({ value: undefined }))
  on('ui.status', () => ({ value: undefined }))
  on('session.start', (_: unknown, e: any) => ({ cwd: e.cwd }))
  on('theme.set', (_: unknown, e: any) => {
    themes.push(e)
    return { value: { isDrawn: true } }
  })
  on('clock.now', () => ({ value: 1_000_000 }))
  on('clock.every', () => ({ value: undefined }))
  on('store.get', (_: unknown, e: any) => ({ value: store.get(e.key) }))
  on('store.set', (_: unknown, e: any) => {
    store.set(e.key, e.value)
    return { value: undefined }
  })
  on('fs.read', (_: unknown, e: any) => {
    const text = written.get(norm(e.path)) ?? find(e.path)
    if (text === undefined) throw new Error(`ENOENT ${e.path}`)
    return { value: e.length !== undefined ? text.slice(0, e.length) : text }
  })
  on('fs.write', (_: unknown, e: any) => {
    written.set(norm(e.path), e.text)
    return { value: undefined }
  })
  on('fs.list', (_: unknown, e: any) => {
    const l = LISTS[norm(e.path)]
    if (l === undefined) throw new Error(`ENOENT ${e.path}`)
    return { value: l }
  })
  on('fs.stat', (_: unknown, e: any) => {
    if (find(e.path) === undefined && !written.has(norm(e.path))) throw new Error(`ENOENT ${e.path}`)
    return { value: { kind: 'file', size: 1, mtimeMs: 9, isLink: false } }
  })
  on('process.run', (_: unknown, e: any) => {
    ran.push([...e.argv])
    return { value: { exitCode: 0, stdout: 'ok', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
  })
}

const PANE = {
  plugin: 'xiaoke-plus',
  component: 'Pane',
  requestId: 'xk-list',
  props: { title: '小克 · 背景', isFocused: false, bodyColumns: 80, placement: 'dock', scroll: { offset: 0, bodyRows: 40 }, view: {} },
} as const

test('the pane lists my pictures and its buttons work, on every surface', async ($, on) => {
  const store = new Map<string, unknown>()
  const written = new Map<string, string>()
  const ran: string[][] = []
  engine(on, store, written, ran)
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })

  for (const surface of ['terminal', 'desktop'] as const) {
    const ui = await $.ui.mount({ ...PANE, surface })
    expect((await ui.find({ type: 'Text', text: /雨夜回眸/ }))?.text).toContain('雨夜回眸')
    // new.webp 還沒轉；rain.png 是雨夜回眸的 src，不算等著轉換
    expect((await ui.find({ type: 'Text', text: /(還沒轉換|轉換中)/ }))?.text).toContain('1 張')
    await ui.press({ key: `a:my:p7.svg` })
    expect(store.get('look')).toBe('my:p7.svg')
    await ui.press({ key: 'm:mine' })
    expect(store.get('look')).toBe('mine')
    await ui.press({ key: 't:builtin' })
    expect((await ui.find({ type: 'Text', text: /午後/ }))?.text).toContain('午後')
    await ui.press({ key: 't:settings' })
    await ui.press({ key: 't:mine' })
    await ui.unmount()
  }
  // 工作室看的狀態檔
  const state = written.get(`${DIR}/code/.studio/state.json`)
  expect(state === undefined ? '' : state).toContain('"mode"')
})

test('commands answer', async ($, on) => {
  const store = new Map<string, unknown>()
  const written = new Map<string, string>()
  const ran: string[][] = []
  const themes: any[] = []
  engine(on, store, written, ran, themes)
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })
  const run = async (args: string) => (await $.command.run({ command: 'xiaoke', args } as any)) as any

  expect((await run('')).text).toContain('背景視窗已開')
  expect((await run('help')).text).toContain('studio')
  expect((await run('night')).text).toContain('夜')
  expect(store.get('look')).toBe('night')
  expect((await run('雨夜回眸.evening')).text).toContain('已固定')
  expect((await run('studio')).text).toBe('ok')
  expect(ran.some(a => a.join(' ').includes('studio_app.pyw'))).toBe(true)
  await run('night') // 內建主題有面板色，底色才帶透明度
  expect((await run('veil 85')).text).toContain('85%') // 舊名仍可用
  expect((await run('text 85')).text).toContain('85%')
  expect((await run('help veil')).text).toContain('/xiaoke text')
  expect((await run('fit 整張')).text).toContain('整張')
  expect(store.get('fit')).toBe('contain')
  expect((await run('align 靠左')).text).toContain('靠左')
  expect(store.get('align')).toBe('left')
  expect((await run('')).text.split('\n').length).toBeLessThanOrEqual(3)
  // 圖上不蓋東西，只有訊息後面有底色
  expect(themes.at(-1).backdrop.glass).toMatchObject({ blur: 0, opacity: 0 })
  expect(themes.at(-1).style.AssistantMessage.backgroundColor).toContain('0.85')
  await run('text 0')
  expect(themes.at(-1).style).toBeUndefined()
  // 左右移動：每張各自記住；左側圖起點讓出 216px
  const scene = async (name: string) => {
    const ui = await $.ui.mount({ component: 'Backdrop', plugin: 'xiaoke-plus', requestId: 'b', surface: 'desktop', props: { scene: name, plugin: 'xiaoke-plus' } } as any)
    const found = await ui.find({ type: 'Svg' })
    await ui.unmount()
    return String((found as any)?.props?.source)
  }
  expect(await scene('night')).toContain('translateX(0px)')
  expect(await scene('morning')).toContain('translateX(216px)')
  await run('night')
  await run('move -40')
  expect(store.get('move:night')).toBe(-40)
  // 輸入框上方的按鈕：預設不顯示，設定裡打開後才有
  const off = await $.ui.mount({ component: 'AbovePrompt', plugin: 'xiaoke-plus', requestId: 'above', surface: 'desktop', props: { hasSurvey: false, isCollapsed: false, isWorking: false, maxRows: 10, bodyColumns: 80, scroll: { offset: 0, bodyRows: 10 } } } as any).catch(() => undefined)
  expect(off === undefined ? undefined : await off.find({ key: 'bar:left' })).toBeUndefined()
  if (off !== undefined) await off.unmount()
  store.set('bar', true)
  const bar =await $.ui.mount({ component: 'AbovePrompt', plugin: 'xiaoke-plus', requestId: 'above', surface: 'desktop', props: { hasSurvey: false, isCollapsed: false, isWorking: false, maxRows: 10, bodyColumns: 80, scroll: { offset: 0, bodyRows: 10 } } } as any)
  await bar.press({ key: 'bar:right' })
  expect(store.get('move:night')).toBe(20)
  await bar.press({ key: 'bar:reset' })
  expect(store.get('move:night')).toBe(null)
  await bar.press({ key: 'bar:open' })
  await bar.unmount()
  // 設定裡可以隱藏按鈕列；說明分頁看得到指令
  const settingsPane = await $.ui.mount({ ...PANE, surface: 'desktop' })
  await settingsPane.press({ key: 't:settings' })
  expect(await settingsPane.find({ key: 'fit' })).toBeUndefined()
  expect(await settingsPane.find({ key: 'bar' })).toBeDefined()
  await settingsPane.press({ key: 't:help' })
  expect((await settingsPane.find({ type: 'Text', text: /\/xiaoke studio/ }))?.text).toContain('studio')
  await settingsPane.unmount()
  store.set('bar', false)
  const hidden = await $.ui.mount({ component: 'AbovePrompt', plugin: 'xiaoke-plus', requestId: 'above', surface: 'desktop', props: { hasSurvey: false, isCollapsed: false, isWorking: false, maxRows: 10, bodyColumns: 80, scroll: { offset: 0, bodyRows: 10 } } } as any).catch(() => undefined)
  expect(hidden === undefined ? undefined : await hidden.find({ key: 'bar:left' })).toBeUndefined()
  expect((await run('nope')).text).toContain('沒有叫')
})

test('by time slot: only pictures of this slot, and it keeps changing', async ($, on) => {
  const store = new Map<string, unknown>()
  engine(on, store, new Map(), [], [])
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })
  const run = async (args: string) => (await $.command.run({ command: 'xiaoke', args } as any)) as any
  await run('timezone -5') // clock 1_000_000 ms = 19:16 the evening before: the evening slot
  expect((await run('auto')).text).toContain('夜晚')
  const seen = new Set<string>()
  for (let i = 0; i < 8; i++) seen.add(String((await run('next')).text).replace('現在：', ''))
  // 雨夜回眸 is tagged evening; p7 has no tag and must not come up; built-ins are the evening ones
  expect([...seen].every(k => ['雨夜回眸.evening.svg', 'holiday', 'night'].includes(k))).toBe(true)
  expect(seen.has('雨夜回眸.evening.svg')).toBe(true)
  expect(seen.size).toBeGreaterThan(1)
})

test('summary text gets a box, ordinary reply text does not', async ($, on) => {
  engine(on, new Map(), new Map(), [])
  on('ui.render', { component: 'AssistantMessage' }, ($, e) => {
    const { Text } = $.ui.resolve(e) as any
    return <Text>{(e.props as any).text}</Text>
  })
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })
  for (const isSummary of [true, false]) {
    const ui = await $.ui.mount({
      plugin: 'xiaoke-plus',
      component: 'AssistantMessage',
      surface: 'desktop',
      props: { text: '過程摘要', isFirstOfReply: false, ...(isSummary ? { isSummary: true } : {}) },
    } as any)
    expect((await ui.find({ type: 'Box' })) !== undefined).toBe(isSummary)
    await ui.unmount()
  }
})
