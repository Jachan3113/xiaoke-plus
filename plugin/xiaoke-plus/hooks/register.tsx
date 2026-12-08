import type { EngineInterface, Register } from 'claude-code'

import { DEFAULT_VEIL, LOOKS, boxColor, findLook, shiftStyle } from './looks'
import { localMoment, parseOffset, slotOf } from './schedule'
import {
  AUTO, BUILTIN, CHECK_MS, KEY, LIST_PANE, MINE, MIX, MOVE_STEP, MY, S, asNumber, busy, chosen,
  clockLine, getter, isRotation, moveOf, offsetOf, settings, settle, show, shownTitle, stem, veilOf,
} from './core'
import { CUSTOM_PREFIX, customNames, nudge, redraw, rotateNow, showCustom, showKey } from './gallery'
import { convertWaiting, makeThumbs } from './convert'
import { AUTO_RULES, helpText, homeText, statusLine } from './help'
import { launchStudio, pollInbox, writeState } from './bridge'
import { renderPane } from './pane'

// xiaoke-plus：xiaoke-look（bananaeat，MIT）的 13 套內建主題，加上你自己的圖（code/done 裡的 SVG）。
// 模組分工：core 設定與狀態、gallery 圖庫與畫圖、convert 轉換、
// help 說明文字、bridge 和小克工作室互通、pane 背景視窗。這個檔案只接事件和分派指令。

// 指令字。英文為主，另收幾個繁體中文別名；veil 是 text 的舊名。
const W = {
  demo: ['demo', '演示'],
  list: ['list', 'ls', '列表', '全部', '所有'],
  help: ['help', '?', '說明'],
  studio: ['studio', 'editor', '工作室', '編輯器'],
  move: ['move', '移動'],
  text: ['text', 'veil', '底色', '透明度'],
  tz: ['timezone', 'tz', '時區'],
  auto: ['auto', '自動'],
  mine: ['mine', 'folder', 'my', '我的'],
  mix: ['mix', '混合'],
  builtin: ['builtin', 'themes', '內建'],
  next: ['next', '下一張'],
  interval: ['interval', '間隔'],
  fit: ['fit'],
  align: ['align'],
  convert: ['convert'],
} as const
const is = (words: readonly string[], key: string) => words.includes(key)

// 舊圖鋪法和位置：中文選項對到儲存值。
const FIT: Record<string, string> = { 鋪滿: 'cover', 整張: 'contain', cover: 'cover', contain: 'contain' }
const ALIGN: Record<string, string> = { 靠左: 'left', 置中: 'center', 靠右: 'right', left: 'left', center: 'center', right: 'right' }

const DEMO_SECONDS = 6

async function openPane($: EngineInterface): Promise<string> {
  try {
    const o = await $.ui.open({ id: LIST_PANE, title: '小克 · 背景' })
    // 手動放進 code/done 的圖不會有縮圖，開視窗時補。
    void makeThumbs($)
    return o.isPlaced ? '背景視窗已開。' : `（視窗沒開成：${o.reason}）`
  } catch (err) {
    return `（視窗沒開成：${String(err).slice(0, 80)}）`
  }
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({
      name: 'xiaoke',
      description: '背景：/xiaoke（首頁）、/xiaoke <名字>、studio（工作室）、help（全部指令）',
    })
    const get = getter($)
    const { look } = await chosen(get, await $.clock.now())
    const storedLook = await get(KEY.look)
    const isFolder = typeof storedLook === 'string' && (storedLook.startsWith(MY) || isRotation(storedLook))
    let folderProblem: string | undefined

    if (isFolder) {
      try {
        folderProblem = storedLook.startsWith(MY) ? await showCustom($, storedLook.slice(MY.length)) : await rotateNow($, storedLook)
      } catch (err) {
        folderProblem = String(err).slice(0, 120)
      }
    }
    if (!isFolder || folderProblem !== undefined) {
      if (folderProblem !== undefined) $.ui.toast(`xiaoke：${folderProblem}`)
      if (look.unpainted !== undefined) $.ui.toast(look.unpainted)
      const set = await show($, look)
      // 開機時桌面版常還沒接上：主題照樣立著、接上就畫，不必在狀態列留一行英文。
      if (!set.isDrawn && !/attach/i.test(String(set.reason))) $.ui.status(set.reason)
    }

    // 每分鐘：輪播時間到就換一張。新圖不自動轉換（工作室或 /xiaoke convert 才轉）。
    $.clock.every(60_000, async () => {
      if (S.demo !== undefined) return
      const mode = await get(KEY.look)
      if (busy() || !isRotation(mode)) return
      const minutes = asNumber(await get(KEY.interval)) ?? 10
      if ((await $.clock.now()) - S.lastChange >= minutes * 60_000) {
        await rotateNow($, mode)
        $.ui.invalidate('ui.render')
      }
    })
    // 每 10 分鐘：自動模式看時鐘。
    $.clock.every(CHECK_MS, async () => {
      if (busy()) return
      // 進了新時段就馬上換（不等輪播間隔）
      const mode = await get(KEY.look)
      const now = await $.clock.now()
      if (isRotation(mode) && S.rot.slot !== '' && S.rot.slot !== slotOf(localMoment(now, await offsetOf(get, now)).hour)) {
        await rotateNow($, mode)
        $.ui.invalidate('ui.render')
      }
    })
    // 每 2 秒：工作室有沒有送指令過來；順便更新給工作室看的狀態。
    $.clock.every(2000, async () => {
      await pollInbox($)
    })
    // 每秒：預覽到期還原、demo 換下一套。
    $.clock.every(1000, async () => {
      if (S.preview !== undefined && (await $.clock.now()) >= S.preview.until) {
        const back = S.preview.before
        S.preview = undefined
        if (back !== undefined) await showKey($, back)
        else await show($, (await chosen(get, await $.clock.now())).look)
        $.ui.invalidate('ui.render')
        await writeState($)
      }
      const demo = S.demo
      if (demo === undefined) return
      const now = await $.clock.now()
      if (now < demo.nextAt) return
      demo.index += 1
      const id = demo.ids[demo.index]
      if (id === undefined) {
        S.demo = undefined
        await show($, (await chosen(get, now)).look)
        return
      }
      demo.nextAt = now + demo.stepMs
      await show($, LOOKS[id]!)
    })

    return next(e)
  })

  on('command.run', { command: 'xiaoke' }, async ($, e) => {
    const get = getter($)
    const now = await $.clock.now()
    const current = await chosen(get, now)
    const s = await settings(get)
    const parts = e.args.trim().split(/\s+/).filter(p => p !== '')
    const word = parts[0] ?? ''
    const amount = parts[1]
    const key = word.toLowerCase()
    const done = async (text: string) => {
      $.ui.invalidate('ui.render')
      await writeState($)
      return { text }
    }

    if (word === '' || is(W.list, key)) return { text: await homeText($, get, await openPane($)) }
    if (is(W.help, key)) return { text: helpText(amount) }
    if (is(W.studio, key)) return { text: await launchStudio($, amount) }

    if (is(W.demo, key)) {
      if (S.demo !== undefined) {
        S.demo = undefined
        await redraw($, current.look)
        return { text: `巡覽停了。${await statusLine(get)}` }
      }
      const seconds = amount === undefined ? DEMO_SECONDS : Number(amount)
      if (!Number.isFinite(seconds) || seconds < 2 || seconds > 60) return { text: `「${amount}」不是 2 到 60 之間的秒數。` }
      const ids = Object.keys(LOOKS)
      S.demo = { ids, index: 0, nextAt: now + seconds * 1000, stepMs: seconds * 1000 }
      await show($, LOOKS[ids[0]!]!)
      return { text: `開始巡覽 ${ids.length} 套內建主題，每套 ${seconds} 秒，播完回到原來的。再打一次 /xiaoke demo 停止。` }
    }
    if (is(W.mine, key) || is(W.mix, key) || is(W.builtin, key)) {
      const mode = is(W.mine, key) ? MINE : is(W.mix, key) ? MIX : BUILTIN
      settle()
      await $.store.set(KEY.look, mode)
      const problem = await rotateNow($, mode)
      const what = mode === MINE ? '輪播你的圖' : mode === MIX ? '輪播你的圖和內建主題' : '只輪播內建主題'
      return done(problem ?? `開始${what}，每 ${s.interval} 分鐘換一張。現在：${S.shown?.replace(MY, '')}。`)
    }
    if (is(W.next, key)) {
      const stored = await get(KEY.look)
      settle()
      if (!isRotation(stored)) return { text: '先開輪播：/xiaoke mine、mix、builtin 或 auto。' }
      return done((await rotateNow($, stored)) ?? `現在：${S.shown?.replace(MY, '')}`)
    }
    if (is(W.interval, key)) {
      const minutes = Number(amount)
      if (!Number.isFinite(minutes) || minutes < 1 || minutes > 1440) return { text: '請給 1 到 1440 之間的分鐘數，例如 /xiaoke interval 5。' }
      await $.store.set(KEY.interval, Math.round(minutes))
      return done(`輪播間隔改成 ${Math.round(minutes)} 分鐘。`)
    }
    if (is(W.fit, key) || is(W.align, key)) {
      const isFit = is(W.fit, key)
      const value = (isFit ? FIT : ALIGN)[(amount ?? '').toLowerCase()]
      const name = isFit ? '舊圖鋪法' : '舊圖位置'
      if (value === undefined) return { text: isFit ? '/xiaoke fit 鋪滿 或 fit 整張。' : '/xiaoke align 靠左、置中 或 靠右。' }
      await $.store.set(isFit ? KEY.fit : KEY.align, value)
      await redraw($, current.look)
      return done(`${name}改成「${amount}」（只對沒有版面記錄的舊圖有效）。`)
    }
    if (is(W.move, key)) {
      if (amount === 'reset') return done(await nudge($, undefined))
      const px = Number(amount)
      if (amount === undefined || !Number.isFinite(px) || Math.abs(px) > 2000) return { text: '/xiaoke move -60 往左、move 60 往右、move reset 歸位。也可以按輸入框上方的按鈕。' }
      return done(await nudge($, Math.round(px)))
    }
    if (is(W.text, key)) {
      let veil = s.veil > 0 ? 0 : DEFAULT_VEIL
      if (amount !== undefined) {
        const percent = Number(amount.replace(/%$/, ''))
        if (!Number.isFinite(percent) || percent < 0 || percent > 100) return { text: `「${amount}」不是 0 到 100 之間的百分比。` }
        veil = Math.round(percent) / 100
      }
      await $.store.set(KEY.veil, veil)
      await redraw($, current.look)
      return done(veil === 0 ? '文字不加底。字看不清的話：/xiaoke text 85' : `文字底色 ${Math.round(veil * 100)}%。`)
    }
    if (is(W.tz, key)) {
      if (amount === undefined) return { text: `${await clockLine(get, now)}。\n/xiaoke timezone +8 固定時區，auto 跟系統。` }
      if (amount.toLowerCase() === 'auto' || amount === '自動') {
        await $.store.set(KEY.tz, null)
      } else {
        const offset = parseOffset(amount)
        if (offset === undefined) return { text: `「${amount}」不是時區，請寫成 +0、-5 或 +5:30。` }
        await $.store.set(KEY.tz, offset)
      }
      const mode = await get(KEY.look)
      if (mode === AUTO) await rotateNow($, AUTO)
      return done(`${await clockLine(get, now)}。`)
    }
    if (is(W.auto, key)) {
      settle()
      await $.store.set(KEY.look, AUTO)
      const problem = await rotateNow($, AUTO)
      const head = `${await clockLine(get, now)}，換成「${shownTitle()}」。`
      if (problem !== undefined) return done(`${head}\n已記住依時段模式，但：${problem}`)
      return done(`${head}\n${AUTO_RULES}`)
    }
    if (is(W.convert, key)) {
      const lines = await convertWaiting($, true)
      return done(lines.length > 0 ? lines.join('\n') : '沒有要轉換的：每張圖都已經有成品了。')
    }

    const look = findLook(word)
    if (look === undefined) {
      // 你自己的圖：檔名，可加或不加 .svg 或 `my:` 前綴。
      const wanted = word.replace(/^my:/i, '').toLowerCase()
      const names = await customNames($)
      const found = names.find(n => n.toLowerCase() === wanted || stem(n).toLowerCase() === wanted)
      if (found !== undefined) {
        settle()
        await $.store.set(KEY.look, MY + found)
        const problem = await showCustom($, found)
        return done(problem ?? `已固定「${stem(found)}」。`)
      }
      return {
        text: `沒有叫「${word}」的主題或圖。\n內建：${Object.keys(LOOKS).join('、')}\n你的圖：${names.map(stem).join('、') || '（還沒有）'}`,
      }
    }
    settle()
    await $.store.set(KEY.look, look.id)
    const set = await show($, look)
    if (!set.isDrawn) return done(`已記住「${look.title}」，但這個視窗不畫背景：${set.reason}`)
    return done(`已換成「${look.title}」，之後新開的工作階段也會用它。`)
  })

  // 自己指令印出來的那幾行也墊底色（theme 的 style 管不到指令輸出）；首頁下面放開視窗的按鈕。
  on('ui.render', { component: 'CommandOutput' }, async ($, e, next) => {
    const row = await next(e)
    const props = e.props as { command?: string; args?: string }
    if (props.command !== 'xiaoke') return row
    const color = boxColor(await veilOf(getter($)), S.panel)
    const args = (props.args ?? '').trim().toLowerCase()
    const { Box, Button } = $.ui.resolve(e) as any
    return (
      <Box flexDirection="column" backgroundColor={color} paddingX={1}>
        {row}
        {args === '' || is(W.list, args) ? (
          <Box flexDirection="row" gap={1}>
            <Button key="home:open" onPress={async () => { await openPane($) }}>開背景視窗</Button>
            <Button key="home:studio" onPress={async () => { $.ui.toast(await launchStudio($)) }}>開工作室</Button>
            <Button key="home:help" onPress={async () => { S.tab = 'help'; await openPane($); $.ui.invalidate('ui.render') }}>help</Button>
          </Box>
        ) : null}
      </Box>
    )
  })

  // 輸入框上方那一列：背景視窗關掉了也能再開；移動放這裡才不會被右邊的視窗擋住。
  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    if ((e.props as { hasSurvey?: boolean }).hasSurvey === true || (await $.store.get(KEY.bar)) !== true) return next(e)
    const { Box, Button } = $.ui.resolve(e) as any
    return (
      <Box flexDirection="row" gap={1}>
        <Button key="bar:open" onPress={async () => { await openPane($) }}>背景視窗</Button>
        <Button key="bar:left" onPress={async () => { await nudge($, -MOVE_STEP) }}>◀ 左移</Button>
        <Button key="bar:right" onPress={async () => { await nudge($, MOVE_STEP) }}>右移 ▶</Button>
        <Button key="bar:reset" onPress={async () => { await nudge($, undefined) }}>歸位</Button>
      </Box>
    )
  })

  // 過程中的摘要文字（isSummary）：style 的底色套不到，包一層。其他回覆文字不動，免得疊兩層。
  on('ui.render', { component: 'AssistantMessage' }, async ($, e, next) => {
    const row = await next(e)
    if ((e.props as { isSummary?: boolean }).isSummary !== true) return row
    const color = boxColor(await veilOf(getter($)), S.panel)
    if (color === undefined) return row
    const { Box } = $.ui.resolve(e) as any
    return <Box flexDirection="column" backgroundColor={color} paddingX={1}>{row}</Box>
  })

  // 提問的選項框：theme 的 style 管不到，包一層底色。
  on('ui.render', { component: 'AskUserQuestion' }, async ($, e, next) => {
    const dialog = await next(e)
    const color = boxColor(await veilOf(getter($)), S.panel)
    if (color === undefined) return dialog
    const { Box } = $.ui.resolve(e) as any
    return <Box flexDirection="column" backgroundColor={color}>{dialog}</Box>
  })

  // 背景視窗。
  on('ui.render', { component: 'Pane', requestId: 'xk-list' }, async ($, e) => renderPane($, e)) // = LIST_PANE

  on('ui.render', { component: 'Backdrop' }, async ($, e, next) => {
    const sceneId = (e.props as { scene?: unknown }).scene
    const drawable = e.surface === 'desktop' || e.surface === 'mobile'

    if (typeof sceneId === 'string' && drawable) {
      if (sceneId.startsWith(CUSTOM_PREFIX) && S.customSvg !== '') {
        const { Svg } = $.ui.resolve(e) as any
        return S.customFx
          ? <Svg source={e.surface === 'mobile' ? S.customSvgMobile : S.customSvg} alt="background" isInteractive />
          : <Svg source={e.surface === 'mobile' ? S.customSvgMobile : S.customSvg} alt="background" />
      }
    }
    const look = LOOKS[e.props.scene]
    if (look === undefined || !drawable) return next(e)
    const { Svg } = $.ui.resolve(e)
    // 手機畫面窄：不套用移動。
    const source =
      e.surface === 'desktop'
        ? look.scene.replace('<g class="mv">', `<g class="mv" style="${shiftStyle(await moveOf(getter($), look.id, look.side))}">`)
        : look.scene
    return <Svg source={source} alt={look.alt} isInteractive />
  })
}
