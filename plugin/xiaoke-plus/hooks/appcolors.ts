// 由圖片帶的配色（studio.py derive_theme 寫進成品）推出整套介面顏色。
import { makeColors } from './make-colors.js'

export type XkTheme = { mode: 'light' | 'dark'; accent: string; anchors: Record<string, string> }

// 其他角色色沿用內建主題（午後 / 夜讀）的，只有強調色跟著圖。
const ROLES = {
  light: { danger: '#b3392f', success: '#5a7d3a', warning: '#a86f14', pro: '#7a4f8a' },
  dark: { danger: '#e06a5c', success: '#8fbf7a', warning: '#e3b25a', pro: '#b79be0' },
}

const rgb = (h: string) => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16))
const hex = (c: number[]) => '#' + c.map(v => Math.round(v).toString(16).padStart(2, '0')).join('')
const mix = (a: string, b: string, t: number) => hex(rgb(a).map((v, i) => v + (rgb(b)[i]! - v) * t))

/** 感知明度（OKLab 的 L，0 黑 1 白）。設計系統比深淺用的是這一類，不是 WCAG 亮度。 */
export function lightness(h: string): number {
  const [r, g, b] = rgb(h).map(v => {
    const x = v / 255
    return x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4
  })
  const l = Math.cbrt(0.4122214708 * r! + 0.5363325363 * g! + 0.0514459929 * b!)
  const m = Math.cbrt(0.2119034982 * r! + 0.6806995451 * g! + 0.1073969566 * b!)
  const s = Math.cbrt(0.0883024619 * r! + 0.2817188376 * g! + 0.6299787005 * b!)
  return 0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s
}

/**
 * 介面最底層（surface-0）的顏色。設計系統的規定：它是最深的一層，淺色模式裡文字還要比它深很多。
 * 所以不能直接拿圖的底色：保留底色的色相，把明度調到這個模式容許的範圍。
 */
export function groundColor(mode: 'light' | 'dark', bg: string, surface1: string): string {
  const top = lightness(surface1)
  const low = mode === 'light' ? top - 0.04 : 0
  if (lightness(bg) >= low && lightness(bg) <= top - 0.01) return bg
  const target = mode === 'light' ? top - 0.025 : top - 0.05
  const toward = lightness(bg) < target ? '#ffffff' : '#000000'
  let a = 0
  let b = 1
  for (let i = 0; i < 20; i++) {
    const m = (a + b) / 2
    const reached = toward === '#ffffff' ? lightness(mix(bg, toward, m)) >= target : lightness(mix(bg, toward, m)) <= target
    if (reached) b = m
    else a = m
  }
  return mix(bg, toward, b)
}

/** 回傳整套顏色；做不出桌面版肯畫的配色時回傳原因。 */
export function appColors(theme: XkTheme, bg: string, label: string): { colors?: unknown; problem?: string } {
  const surface1 = theme.anchors['surface-1']
  if (surface1 === undefined) return { problem: '成品裡的配色資料不完整' }
  const half = { gray: { anchors: { ...theme.anchors, 'surface-0': groundColor(theme.mode, bg, surface1) } } }
  try {
    const made = makeColors({
      label,
      only: theme.mode,
      roles: { accent: theme.accent, ...ROLES[theme.mode] },
      ...(theme.mode === 'light' ? { light: half } : { dark: half }),
    } as any)
    // 這種問題桌面版會整套不畫（其他列出的只是對比略低，照樣會畫）。
    const refused = made.problems.find((p: string) => p.startsWith("Desktop won't paint"))
    return refused === undefined ? { colors: made.theme } : { problem: refused }
  } catch (error) {
    return { problem: String(error) }
  }
}
