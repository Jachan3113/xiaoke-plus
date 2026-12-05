import { expect, test } from 'claude-code/testing'

import { followSvg } from '../hooks/gallery'

const rec = { side: 'right' as const, bg: ['#111111', '#222222'] as [string, string], split: 0.42, soft: 0.63, face: { x: 0.5, y: 0.2 } }

test('跟隨版面：成品自帶的底色塊拿掉，圖本身留著', () => {
  const svg =
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 735 1200"><defs><mask id="mh"><rect width="735" height="1200" fill="url(#fh)"/></mask></defs>' +
    '<rect width="735" height="1200" fill="#323a4e"/><rect x="367" width="368" height="1200" fill="#3d414c"/>' +
    '<g transform="translate(0 0)"><g mask="url(#mh)"><rect width="735" height="1200" fill="#3d404b"/></g></g></svg>'
  const out = followSvg(svg, rec as any, 0)!
  expect(out.includes('#323a4e')).toBe(false)
  expect(out.includes('#3d414c')).toBe(false)
  expect(out.includes('fill="#3d404b"')).toBe(true)
  expect(out.includes('fill="url(#fh)"')).toBe(true)
  expect(out.includes('url(#xkbg)')).toBe(true)
})
