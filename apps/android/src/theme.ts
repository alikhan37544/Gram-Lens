/**
 * GramLens Android design tokens.
 *
 * Mirrors apps/web/app/globals.css: deep green, saffron, cream, warm ink.
 * NitroUI maps these to native views; there is no CSS string parsing.
 */
export const colors = {
  bg: '#fbf7ef',
  surface: '#fffdf8',
  surface2: '#f4ecdd',
  surface3: '#e9dcc6',
  ink: '#1c1917',
  inkSoft: '#4a423a',
  muted: '#73675a',
  line: '#e6dac6',
  lineStrong: '#d3c3a8',
  brand: '#1f5c45',
  brandStrong: '#164634',
  brandSoft: '#e2efe7',
  brandInk: '#fffaf0',
  accent: '#d97706',
  accentSolid: '#b85f05',
  accentSoft: '#fbeed3',
  accentText: '#94500b',
  success: '#1b6547',
  successSoft: '#e2f1e8',
  amber: '#985400',
  amberSoft: '#fbeed3',
  danger: '#a8241d',
  dangerSoft: '#fae6e3',
  white: '#ffffff',
} as const

export const radius = {
  xl: 24,
  lg: 20,
  md: 16,
  sm: 12,
} as const

export const space = {
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 20,
  xxl: 28,
} as const

export const type = {
  display: 34,
  title: 27,
  section: 21,
  body: 16,
  small: 13,
  tiny: 11,
} as const

export function confidenceLabel(confidence: number | null | undefined): string {
  const value = confidence ?? 0
  if (value >= 0.82) return 'High confidence'
  if (value >= 0.65) return 'Check this'
  return 'Needs review'
}

export function confidenceTone(confidence: number | null | undefined): 'high' | 'medium' | 'low' {
  const value = confidence ?? 0
  if (value >= 0.82) return 'high'
  if (value >= 0.65) return 'medium'
  return 'low'
}

export function roundForDisplay(value: number | null | undefined): number {
  const safe = Number.isFinite(value ?? NaN) ? (value as number) : 0
  return Math.round(safe / 5) * 5
}

export function formatGrams(value: number | null | undefined): string {
  const safe = Number.isFinite(value ?? NaN) ? (value as number) : 0
  return safe >= 100 ? String(Math.round(safe)) : String(Math.round(safe * 10) / 10)
}

export function formatTime(iso: string | null | undefined): string {
  if (!iso) return ''
  const match = /T(\d{2}):(\d{2})/.exec(iso)
  if (!match) return ''
  const hour = Number(match[1])
  const minute = match[2]
  const suffix = hour >= 12 ? 'pm' : 'am'
  const display = hour % 12 === 0 ? 12 : hour % 12
  return `${display}:${minute} ${suffix}`
}

export function formatRange(range: [number, number] | null | undefined, unit = 'kcal'): string {
  if (!range) return ''
  return `${roundForDisplay(range[0])}–${roundForDisplay(range[1])} ${unit}`
}
