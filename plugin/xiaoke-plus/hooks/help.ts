// 說明文字和首頁。指令是英文，說明是中文。
import type { EngineInterface } from 'claude-code'

import { AUTO, BUILTIN, KEY, MINE, MIX, MY, S, settings, shownTitle, stem, type Get } from './core'
import { waitingImages } from './gallery'

export const AUTO_RULES = [
  '依時段模式只輪這個時段的圖：你標了這個時段的圖（檔名 <名字>.<時段>.svg），加上這個時段的內建主題，照輪播間隔換；進新時段馬上換。',
  '時段：清晨 5–9、白天 9–16、黃昏 16–19、夜晚 19–23、深夜 23–5。內建：清晨睡衣早餐；白天窗邊讀書、咖啡店、雨天，隔天換成當季的櫻花、紅葉或初雪；',
  '黃昏放學；夜晚檯燈夜讀（夏天隔天煙火祭，12/20–1/6 聖誕）；深夜敲程式和偵探。',
].join('')

// 分級：常用、換圖方式、版面微調列在 help 和「說明」分頁；其餘只在 help <項目> 查得到。
export const HELP_TIERS: Array<{ title: string; rows: Array<[string, string]> }> = [
  {
    title: '常用',
    rows: [
      ['/xiaoke', '首頁，並開背景視窗'],
      ['/xiaoke <名字>', '換成你的某張圖或某套內建主題'],
      ['/xiaoke studio', '開小克工作室：加圖、裁圖、轉換'],
      ['/xiaoke help <項目>', '看某一項的詳細說明'],
    ],
  },
  {
    title: '換圖方式',
    rows: [
      ['/xiaoke mine', '輪播你的圖'],
      ['/xiaoke builtin', '輪播內建主題'],
      ['/xiaoke mix', '兩者一起輪播'],
      ['/xiaoke auto', '內建主題依時段和季節換'],
      ['/xiaoke next', '輪播中換下一張'],
      ['/xiaoke interval 5', '每 5 分鐘換一張'],
    ],
  },
  {
    title: '版面微調',
    rows: [
      ['/xiaoke move -60', '往左移（正數往右，reset 歸位）'],
      ['/xiaoke text 85', '文字底色濃度，0 是不加底'],
      ['/xiaoke fit 整張', '舊圖鋪法：鋪滿、整張'],
      ['/xiaoke align 靠左', '舊圖位置：靠左、置中、靠右'],
    ],
  },
]

const HELP: Record<string, string> = {
  studio: '/xiaoke studio [圖名]：開「小克工作室」（獨立視窗），加圖、裁圖、調線稿和配色、轉換、存檔，存好的圖可以直接套用到 Claude。操作方法看工作室右上角的「使用指南」。',
  switch: '/xiaoke <名字>：固定一套內建主題（afternoon、night、code、rain、snow、morning、cafe、dusk、detective、spring、festival、autumn、holiday），或你的某張圖（檔名，不用 .svg）。會記住，新對話也用。',
  auto: '/xiaoke auto：依時段輪播。' + AUTO_RULES,
  mine: '/xiaoke mine：輪播你的圖。先播標了現在時段的圖（檔名 <名字>.<時段>.svg），再播沒標的。多久換一次：/xiaoke interval。',
  builtin: '/xiaoke builtin：只輪播 13 套內建主題。',
  mix: '/xiaoke mix：你的圖和內建主題一起輪播。',
  list: '/xiaoke list（或只打 /xiaoke）：開背景視窗。分頁「我的圖／內建／設定／說明」；每張圖有「預覽」（8 秒後還原）、「本對話」（只換這個對話，輪播暫停）、「套用」（記住，之後都用）。',
  next: '/xiaoke next：輪播中立刻換下一張。',
  interval: '/xiaoke interval <分鐘>：輪播間隔，1–1440，預設 10。',
  text: '/xiaoke text <0-100>：每段訊息後面的底色有多濃。0 是不加底；不帶數字是在 0 和預設之間切換。',
  move: '/xiaoke move <像素>：左右移動現在這張（負的往左），move reset 歸位。每張各自記住。輸入框上方也有按鈕。',
  fit: '/xiaoke fit 鋪滿|整張（或 cover|contain）、/xiaoke align 靠左|置中|靠右（或 left|center|right）：只給沒有版面記錄的舊圖用。',
  timezone: '/xiaoke timezone +8（或 -5、+5:30、auto）：auto 模式和時段輪播看的時區。',
  demo: '/xiaoke demo [秒]：13 套內建主題快速巡覽，播完回原來那張；再打一次停止。',
  add: '加圖：/xiaoke studio 開工作室，把圖拖進視窗（或按「加入圖片」）。直接把 png、jpg、webp 丟進 code 資料夾後打 /xiaoke convert，會用預設值轉好。',
  remove: '減圖：在工作室的圖庫分別刪「成品」和「原圖」；或手動刪 code/done 裡的 .svg 和 code 裡的原圖。',
  convert: '/xiaoke convert：現在就把還沒轉的圖用預設值轉掉，也會重試之前失敗的。',
}

const HELP_ALIAS: Record<string, string> = { veil: 'text', align: 'fit' }

export function helpText(topic: string | undefined): string {
  if (topic !== undefined) {
    const asked = topic.toLowerCase()
    const key = HELP_ALIAS[asked] ?? asked
    const hit = Object.keys(HELP).find(k => k === key || k.startsWith(key))
    if (hit !== undefined) return HELP[hit]!
    return `沒有「${topic}」這個說明。項目有：${Object.keys(HELP).join('、')}。`
  }
  const tiers = HELP_TIERS.map(t => [`【${t.title}】`, ...t.rows.map(([cmd, what]) => `${cmd}　${what}`)].join('\n'))
  return `${tiers.join('\n\n')}\n\n其他項目：${Object.keys(HELP).join('、')}`
}

export function modeText(stored: unknown, minutes: number): string {
  if (S.hold) return '只有這個對話固定這張'
  if (stored === MINE) return `輪播你的圖，每 ${minutes} 分鐘`
  if (stored === MIX) return `輪播你的圖和內建，每 ${minutes} 分鐘`
  if (stored === BUILTIN) return `輪播內建主題，每 ${minutes} 分鐘`
  if (stored === AUTO) return `依時段輪播（這個時段的圖），每 ${minutes} 分鐘`
  return '固定'
}

export async function statusLine(get: Get): Promise<string> {
  const s = await settings(get)
  const kind = S.shown?.startsWith(MY) ? '你的圖' : '內建'
  return `現在：${kind}「${shownTitle()}」· ${modeText(await get(KEY.look), s.interval)}`
}

/** 打 /xiaoke 時在對話裡留下的文字（視窗另外開）。 */
export async function homeText($: EngineInterface, get: Get, opened: string): Promise<string> {
  const waiting = await waitingImages($)
  return [
    await statusLine(get),
    ...(waiting.length > 0 ? [`等著轉換：${waiting.map(stem).join('、')}`] : []),
    opened,
  ].join('\n')
}
