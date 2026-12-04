const cardClearance = 3

export function bezierPoint(a, b, c, d, t) {
  const u = 1 - t
  return {
    x: u ** 3 * a.x + 3 * u ** 2 * t * b.x + 3 * u * t ** 2 * c.x + t ** 3 * d.x,
    y: u ** 3 * a.y + 3 * u ** 2 * t * b.y + 3 * u * t ** 2 * c.y + t ** 3 * d.y,
  }
}

function segmentHitsCard(a, b, node, width, height) {
  const box = {
    left: node.x - cardClearance,
    right: node.x + width + cardClearance,
    top: node.y - cardClearance,
    bottom: node.y + height + cardClearance,
  }
  let low = 0
  let high = 1
  for (const [origin, delta, minimum, maximum] of [[a.x, b.x - a.x, box.left, box.right], [a.y, b.y - a.y, box.top, box.bottom]]) {
    if (Math.abs(delta) < 0.000001) {
      if (origin <= minimum || origin >= maximum) return false
      continue
    }
    const first = (minimum - origin) / delta
    const last = (maximum - origin) / delta
    low = Math.max(low, Math.min(first, last))
    high = Math.min(high, Math.max(first, last))
    if (low >= high) return false
  }
  return low < high
}

export function clearCurve(a, b, c, d, nodes, width, height) {
  // A cubic curve stays within the bounds of its control points.
  const left = Math.min(a.x, b.x, c.x, d.x) - cardClearance
  const right = Math.max(a.x, b.x, c.x, d.x) + cardClearance
  const top = Math.min(a.y, b.y, c.y, d.y) - cardClearance
  const bottom = Math.max(a.y, b.y, c.y, d.y) + cardClearance
  const nearby = nodes.filter((node) => (
    node.x <= right && node.x + width >= left && node.y <= bottom && node.y + height >= top
  ))
  if (!nearby.length) return true

  let previous = a
  for (let index = 1; index <= 64; index++) {
    const next = bezierPoint(a, b, c, d, index / 64)
    if (nearby.some((node) => segmentHitsCard(previous, next, node, width, height))) return false
    previous = next
  }
  return true
}
