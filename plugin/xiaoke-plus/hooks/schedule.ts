// Which look `/xiaoke auto` shows at a given moment: one slot per part of the
// day, filled by season, and varied by day so the same slot is not always the
// same picture. Northern-hemisphere seasons.

export type Slot = 'morning' | 'day' | 'dusk' | 'evening' | 'late'

export const SLOT_NAMES: Record<Slot, string> = {
  morning: '清晨',
  day: '白天',
  dusk: '黃昏',
  evening: '夜晚',
  late: '深夜',
}

export type Moment = {
  hour: number
  minute: number
  month: number // 1-12
  date: number // 1-31
  dayNumber: number // days since the epoch, local
}

export function localMoment(ms: number, offsetMinutes: number): Moment {
  const local = new Date(ms + offsetMinutes * 60_000)

  return {
    hour: local.getUTCHours(),
    minute: local.getUTCMinutes(),
    month: local.getUTCMonth() + 1,
    date: local.getUTCDate(),
    dayNumber: Math.floor((ms + offsetMinutes * 60_000) / 86_400_000),
  }
}

export function slotOf(hour: number): Slot {
  if (hour >= 5 && hour < 9) {
    return 'morning'
  }
  if (hour >= 9 && hour < 16) {
    return 'day'
  }
  if (hour >= 16 && hour < 19) {
    return 'dusk'
  }
  if (hour >= 19 && hour < 23) {
    return 'evening'
  }

  return 'late'
}

function isHolidays(m: Moment): boolean {
  return (m.month === 12 && m.date >= 20) || (m.month === 1 && m.date <= 6)
}

function seasonOf(month: number): 'spring' | 'summer' | 'autumn' | 'winter' {
  if (month >= 3 && month <= 5) {
    return 'spring'
  }
  if (month >= 6 && month <= 8) {
    return 'summer'
  }
  if (month >= 9 && month <= 11) {
    return 'autumn'
  }

  return 'winter'
}

const pick = <T>(list: readonly T[], day: number): T => list[((day % list.length) + list.length) % list.length]!

// Candidate looks for a moment, best first; the caller takes the first one it has.
export function candidates(m: Moment): string[] {
  const slot = slotOf(m.hour)
  const season = seasonOf(m.month)
  // The day of a late-night slot is the evening it began on.
  const day = slot === 'late' && m.hour < 5 ? m.dayNumber - 1 : m.dayNumber

  switch (slot) {
    case 'morning':
      return ['morning', 'afternoon']
    case 'day': {
      const seasonal = { spring: 'spring', summer: undefined, autumn: 'autumn', winter: 'snow' }[season]
      const everyday = pick(['afternoon', 'cafe', 'rain'], Math.floor(day / 2))
      // Every other day the season's own picture, when it has one.
      const first = seasonal !== undefined && day % 2 === 0 ? seasonal : everyday

      return [first, everyday, 'afternoon']
    }
    case 'dusk':
      return ['dusk', 'afternoon']
    case 'evening':
      if (isHolidays(m)) {
        return ['holiday', 'night']
      }
      if (season === 'summer' && day % 2 === 0) {
        return ['festival', 'night']
      }

      return ['night']
    case 'late':
      return [pick(['code', 'detective'], day), 'code']
  }
}

export function autoLookId(m: Moment, has: (id: string) => boolean): string {
  return candidates(m).find(has) ?? 'afternoon'
}

// "+8", "-5", "+5:30", "UTC+8" -> minutes east of UTC.
export function parseOffset(text: string): number | undefined {
  const match = /^(?:utc|gmt)?([+-])(\d{1,2})(?::?(\d{2}))?$/i.exec(text.trim())

  if (match === null) {
    return undefined
  }
  const minutes = Number(match[2]) * 60 + Number(match[3] ?? 0)

  if (minutes > 14 * 60) {
    return undefined
  }

  return match[1] === '-' ? -minutes : minutes
}

export function formatOffset(minutes: number): string {
  const sign = minutes < 0 ? '-' : '+'
  const abs = Math.abs(minutes)
  const mm = abs % 60

  return `UTC${sign}${Math.floor(abs / 60)}${mm === 0 ? '' : `:${String(mm).padStart(2, '0')}`}`
}

// ---------- your own pictures: slot tags and rotation ----------

const SLOT_SET = new Set<string>(['morning', 'day', 'dusk', 'evening', 'late'])

// "tea-party.dusk.svg" -> { base: "tea-party", tag: "dusk" }. No tag: tag is undefined.
export function tagOf(name: string): { base: string; tag?: Slot } {
  const stem = name.replace(/\.[^.]+$/, '')
  const dot = stem.lastIndexOf('.')
  const tag = dot > 0 ? stem.slice(dot + 1).toLowerCase() : ''

  return SLOT_SET.has(tag) ? { base: stem.slice(0, dot), tag: tag as Slot } : { base: stem }
}

export type Rot = { slot: string; phase: 'tag' | 'free'; seen: string[] }
export const newRot = (): Rot => ({ slot: '', phase: 'tag', seen: [] })

// Next picture for the current slot. First every picture tagged for this slot, once each
// (random order); then every untagged one, once each; then back to the tagged ones.
// Pictures tagged for another slot are skipped. `shown` is not repeated back to back.
// If nothing is tagged for the slot (or nothing is untagged) the other group just cycles.
export function pickRotation(
  items: ReadonlyArray<{ key: string; tag?: Slot }>,
  slot: Slot,
  rot: Rot,
  shown: string | undefined,
  rnd: () => number = Math.random,
): { key: string; rot: Rot } | undefined {
  const state: Rot = rot.slot === slot ? { ...rot, seen: [...rot.seen] } : { slot, phase: 'tag', seen: [] }
  const tagged = items.filter(i => i.tag === slot)
  const free = items.filter(i => i.tag === undefined)
  const group = (p: 'tag' | 'free') => (p === 'tag' ? tagged : free)

  if (tagged.length === 0 && free.length === 0) {
    // Everything is tagged for other slots: show something rather than nothing.
    const any = items.filter(i => i.key !== shown)
    const list = any.length > 0 ? any : items
    const one = list[Math.floor(rnd() * list.length)]

    return one === undefined ? undefined : { key: one.key, rot: state }
  }
  for (let i = 0; i < 3; i++) {
    const left = group(state.phase).filter(x => !state.seen.includes(x.key))
    const fresh = left.filter(x => x.key !== shown)
    const list = fresh.length > 0 ? fresh : left

    if (list.length > 0) {
      const one = list[Math.floor(rnd() * list.length)]!
      state.seen.push(one.key)

      return { key: one.key, rot: state }
    }
    const other = state.phase === 'tag' ? 'free' : 'tag'
    state.phase = group(other).length > 0 ? other : state.phase
    state.seen = []
  }

  return undefined
}
