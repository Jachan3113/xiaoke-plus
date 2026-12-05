// 背景視窗（/xiaoke 或 /xiaoke list 開的 Pane）：上面是現況和模式，中間是圖庫（縮圖卡片），另有設定分頁。
// 縮小成 widget 時只顯示現在這張和「下一張」。
import type { EngineInterface } from 'claude-code'

import { LOOKS } from './looks'
import { SLOT_NAMES, tagOf } from './schedule'
import {
  AUTO, BUILTIN, KEY, MINE, MIX, MY, S, chosen, getter, isRotation, settings, settle, shownTitle, stem,
} from './core'
import { customNames, redraw, rotateNow, showKey, thumbOf, waitingImages } from './gallery'
import { convertWaiting } from './convert'
import { launchStudio, listAction, writeState } from './bridge'
import { HELP_TIERS, modeText } from './help'

const THUMB_W = 168
const THUMB_H = 132
const NO_THUMB = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 168 132"><text x="84" y="71" text-anchor="middle" font-size="13" fill="#888">（沒有縮圖）</text></svg>'

// 內建分頁的分組；沒列到的歸「其他」。
const GROUPS: Array<[string, string[]]> = [
  ['白天', ['morning', 'afternoon', 'cafe', 'rain', 'dusk']],
  ['夜晚', ['night', 'code', 'detective']],
  ['季節', ['spring', 'festival', 'autumn', 'snow', 'holiday']],
]

async function setMode($: EngineInterface, mode: string) {
  settle()
  if (mode === 'fixed') {
    if (S.shown !== undefined) await $.store.set(KEY.look, S.shown)
    $.ui.toast(`固定「${shownTitle()}」。`)
  } else {
    await $.store.set(KEY.look, mode)
    if (mode === AUTO) {
      await showKey($, (await chosen(getter($), await $.clock.now())).look.id)
    } else {
      const problem = await rotateNow($, mode)
      if (problem !== undefined) $.ui.toast(problem)
    }
  }
  $.ui.invalidate('ui.render')
  await writeState($)
}

async function setSetting($: EngineInterface, key: string, value: unknown) {
  await $.store.set(key, value)
  await redraw($, (await chosen(getter($), await $.clock.now())).look)
  $.ui.invalidate('ui.render')
  await writeState($)
}

function options(values: Array<[string, string]>, current: string): Array<{ value: string; label: string }> {
  const list = values.map(([value, label]) => ({ value, label }))
  if (!list.some(o => o.value === current)) list.unshift({ value: current, label: current })
  return list
}

export async function renderPane($: EngineInterface, e: any) {
  const { Box, Text, Button, Select, Svg } = $.ui.resolve(e) as any
  const rich = (e.surface === 'desktop' || e.surface === 'mobile') && Svg !== undefined
  const get = getter($)
  const s = await settings(get)
  const stored = await get(KEY.look)
  const names = await customNames($)
  const current = S.shown

  // 注意：JSX 會編成全域的 h(...)，這裡任何變數都不能叫 h。
  const thumb = async (key: string, tw = THUMB_W, th = THUMB_H) => {
    if (!rich) return null
    const svg = await thumbOf($, key)
    // 佔位也用 Svg：Box 的寬高是字元格不是像素，給 168×132 會變成比視窗還大的空框。
    return <Svg source={svg ?? NO_THUMB} alt={svg === undefined ? '（沒有縮圖）' : key.replace(MY, '')} width={tw} height={th} />
  }

  // ---- 縮小成 widget：一張縮圖、名字、下一張 ----
  if (e.props?.placement === 'widget') {
    return (
      <Box flexDirection="column" gap={1}>
        {current !== undefined ? await thumb(current, 120, 96) : null}
        <Text wrap="truncate">{shownTitle()}</Text>
        {isRotation(stored) ? <Button key="w:next" onPress={async () => { settle(); await rotateNow($, stored); $.ui.invalidate('ui.render') }}>下一張</Button> : null}
      </Box>
    )
  }

  const modes: Array<[string, string]> = [
    ['fixed', '固定'],
    [MINE, '我的圖'],
    [BUILTIN, '內建'],
    [MIX, '混合'],
    [AUTO, '依時段'],
  ]
  const activeMode = isRotation(stored) || stored === AUTO ? String(stored) : 'fixed'

  const head = S.preview !== undefined ? '預覽中，幾秒後自動還原' : modeText(stored, s.interval)
  const waiting = await waitingImages($)

  const tabs: Array<[typeof S.tab, string]> = [
    ['mine', `我的圖 ${names.length}`],
    ['builtin', `內建 ${Object.keys(LOOKS).length}`],
    ['settings', '設定'],
    ['help', '說明'],
  ]

  const card = async (key: string, title: string, sub: string) => {
    const on = current === key
    return (
      <Box key={`c:${key}`} flexDirection="column" padding={1} gap={1} borderStyle="round" borderColor={on ? 'claude' : undefined} borderDimColor={!on}>
        {await thumb(key)}
        <Text weight="medium" wrap="truncate">{on ? '● ' : ''}{title}</Text>
        {sub !== '' ? <Text dimColor size="caption" wrap="truncate">{sub}</Text> : null}
        <Box flexDirection="row" gap={1}>
          <Button key={`p:${key}`} onPress={() => listAction($, key, 'preview')}>預覽</Button>
          <Button key={`h:${key}`} onPress={() => listAction($, key, 'here')}>本對話</Button>
          <Button key={`a:${key}`} variant="primary" onPress={() => listAction($, key, 'all')}>套用</Button>
        </Box>
      </Box>
    )
  }

  let body: unknown
  if (S.tab === 'mine') {
    const cards = []
    for (const n of names) {
      const t = tagOf(n)
      cards.push(await card(MY + n, stem(t.base), t.tag !== undefined ? `${SLOT_NAMES[t.tag]}時段` : ''))
    }
    body = (
      <Box flexDirection="column" gap={1}>
        {waiting.length > 0 ? (
          <Box flexDirection="row" gap={1} alignItems="center">
            <Text dimColor>{S.converting ? `轉換中：${waiting.length} 張…` : `${waiting.length} 張新圖還沒轉換`}</Text>
            {S.converting ? null : <Button key="convert" onPress={async () => { void convertWaiting($, true); $.ui.invalidate('ui.render') }}>用預設值轉換</Button>}
          </Box>
        ) : null}
        {names.length === 0 ? <Text dimColor>還沒有圖。按「開工作室」加圖。</Text> : null}
        <Box flexDirection="row" flexWrap="wrap" gap={1}>{cards}</Box>
      </Box>
    )
  } else if (S.tab === 'builtin') {
    const listed = GROUPS.flatMap(([, ids]) => ids)
    const rest = Object.keys(LOOKS).filter(id => !listed.includes(id))
    const sections = []
    for (const [label, ids] of [...GROUPS, ['其他', rest] as [string, string[]]]) {
      const cards = []
      for (const id of ids) {
        const look = LOOKS[id]
        if (look !== undefined) cards.push(await card(look.id, look.title, `${look.id} · ${look.mode === 'dark' ? '深色' : '淺色'}`))
      }
      if (cards.length === 0) continue
      sections.push(
        <Box key={`g:${label}`} flexDirection="column" gap={1}>
          <Text weight="semibold">{label}</Text>
          <Box flexDirection="row" flexWrap="wrap" gap={1}>{cards}</Box>
        </Box>,
      )
    }
    body = <Box flexDirection="column" gap={2}>{sections}</Box>
  } else if (S.tab === 'help') {
    body = (
      <Box flexDirection="column" gap={2}>
        {HELP_TIERS.map(tier => (
          <Box key={`h:${tier.title}`} flexDirection="column" gap={1}>
            <Text weight="semibold">{tier.title}</Text>
            {tier.rows.map(([cmd, what]) => (
              <Box key={cmd} flexDirection="column">
                <Text weight="medium">{cmd}</Text>
                <Text dimColor size="caption">{what}</Text>
              </Box>
            ))}
          </Box>
        ))}
        <Text dimColor size="caption">單項詳細說明：/xiaoke help move。工作室怎麼用：開工作室後按右上角「使用指南」。</Text>
      </Box>
    )
  } else {
    const tz = await get(KEY.tz)
    const barValue = (await get(KEY.bar)) === false ? 'off' : 'on'
    const tzValue = typeof tz === 'number' ? String(tz) : 'auto'
    const tzOpts: Array<[string, string]> = [['auto', '跟系統'], ...[-480, -300, 0, 60, 330, 480, 540, 600].map(m => [String(m), `UTC${m >= 0 ? '+' : '-'}${Math.abs(m) / 60}`] as [string, string])]
    body = (
      <Box flexDirection="column" gap={2}>
        <Box flexDirection="column" gap={1}>
          <Text weight="semibold">顯示</Text>
          <Select key="veil" label="文字底色" value={String(Math.round(s.veil * 100))}
            options={options([0, 40, 60, 70, 80, 85, 90, 100].map(v => [String(v), v === 0 ? '0%（不加底）' : `${v}%`] as [string, string]), String(Math.round(s.veil * 100)))}
            onSelect={(v: string) => setSetting($, KEY.veil, Number(v) / 100)} />
          <Select key="bar" label="輸入框上方按鈕列" value={barValue}
            options={[{ value: 'on', label: '顯示' }, { value: 'off', label: '隱藏' }]}
            onSelect={(v: string) => setSetting($, KEY.bar, v === 'on')} />
        </Box>
        <Box flexDirection="column" gap={1}>
          <Text weight="semibold">版面</Text>
          <Text dimColor size="caption">圖要左右移動：按輸入框上方的「左移／右移」；按鈕列隱藏時用 /xiaoke move。</Text>
        </Box>
        <Box flexDirection="column" gap={1}>
          <Text weight="semibold">輪播</Text>
          <Select key="interval" label="輪播間隔" value={String(s.interval)}
            options={options([['1', '1 分鐘'], ['5', '5 分鐘'], ['10', '10 分鐘'], ['15', '15 分鐘'], ['30', '30 分鐘'], ['60', '1 小時'], ['120', '2 小時'], ['240', '4 小時']], String(s.interval))}
            onSelect={(v: string) => setSetting($, KEY.interval, Number(v))} />
          <Select key="tz" label="時區" value={tzValue} options={options(tzOpts, tzValue)}
            onSelect={(v: string) => setSetting($, KEY.tz, v === 'auto' ? null : Number(v))} />
        </Box>
      </Box>
    )
  }

  return (
    <Box flexDirection="column" gap={1}>
      <Box flexDirection="row" gap={1} alignItems="center" justifyContent="space-between">
        <Box flexDirection="column">
          <Text weight="semibold">{shownTitle()}</Text>
          <Text dimColor size="caption">{head}</Text>
        </Box>
        <Button key="studio" variant="primary" onPress={async () => { $.ui.toast(await launchStudio($)) }}>開工作室</Button>
      </Box>
      <Box flexDirection="row" gap={1} flexWrap="wrap" alignItems="center">
        <Text dimColor>模式</Text>
        {modes.map(([m, label]) => (
          <Button key={`m:${m}`} variant={activeMode === m && !S.hold ? 'primary' : 'secondary'} onPress={() => setMode($, m)}>{label}</Button>
        ))}
        {isRotation(stored) ? <Button key="next" onPress={async () => { settle(); const p = await rotateNow($, stored); if (p) $.ui.toast(p); $.ui.invalidate('ui.render'); await writeState($) }}>下一張</Button> : null}
      </Box>
      <Box flexDirection="row" gap={1}>
        {tabs.map(([t, label]) => (
          <Button key={`t:${t}`} plain={S.tab !== t ? true : undefined} variant={S.tab === t ? 'primary' : undefined} onPress={() => { S.tab = t; $.ui.invalidate('ui.render') }}>{label}</Button>
        ))}
      </Box>
      {body}
    </Box>
  )
}
