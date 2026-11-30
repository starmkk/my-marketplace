// 로드맵 항목의 예상 소요(estimate) — 해석·표시·합계. 단위는 분, 1일 = 8시간
import type { RemainingRow } from '../types'

export const kMinutesPerDay = 8 * 60

const kUnitMinutes: Record<string, number> = { m: 1, min: 1, 분: 1, h: 60, 시간: 60, d: kMinutesPerDay, 일: kMinutesPerDay }
// '<수>[공백]<단위>' 하나만. 범위(2~3h)·복합(1h30m)·단위 없음·음수는 맞지 않음
const kEstimateRe = /^(\d+(?:\.\d+)?)\s*(min|m|분|시간|h|d|일)$/

// 분 단위(정수로 반올림 — 소수 곱의 부동소수 오차를 남기지 않음). 해석할 수 없으면 null
export function parseEstimate(text: string): number | null {
  const m = text.trim().match(kEstimateRe)
  const unit = m ? kUnitMinutes[m[2] ?? ''] : undefined
  if (!m || unit === undefined) {
    return null
  }
  return Math.round(Number(m[1]) * unit)
}

// 45 → '45m', 180 → '3h', 210 → '3h 30m'. 일 단위로 바꾸지 않음
export function formatMinutes(min: number): string {
  const total = Math.round(min)
  const hours = Math.floor(total / 60)
  const rest = total % 60
  if (hours === 0) {
    return `${rest}m`
  }
  return rest === 0 ? `${hours}h` : `${hours}h ${rest}m`
}

export type EstimateTotals = { minutes: number; unestimated: number; unparsed: number }

// 전체·트랙별 합계의 유일한 계산 지점. 미기재 = 원문이 빈 문자열, 해석 불가 = 원문은 있으나 minutes 가 null
export function estimateTotals(rows: Pick<RemainingRow, 'estimate' | 'minutes'>[]): EstimateTotals {
  const totals: EstimateTotals = { minutes: 0, unestimated: 0, unparsed: 0 }
  for (const r of rows) {
    if (r.minutes !== null) {
      totals.minutes += r.minutes
    } else if (r.estimate === '') {
      totals.unestimated += 1
    } else {
      totals.unparsed += 1
    }
  }
  return totals
}
