import { describe, expect, test } from 'claude-code/testing'

import { estimateTotals, formatMinutes, parseEstimate } from '../hooks/estimate'

describe('예상 소요 해석', () => {
  test('정수·소수와 단위 m|min|분 · h|시간 · d|일 을 분으로(1일 = 8시간)', () => {
    expect(parseEstimate('45m')).toBe(45)
    expect(parseEstimate('45min')).toBe(45)
    expect(parseEstimate('30분')).toBe(30)
    expect(parseEstimate('3h')).toBe(180)
    expect(parseEstimate('2시간')).toBe(120)
    expect(parseEstimate('1d')).toBe(480)
    expect(parseEstimate('2일')).toBe(960)
    expect(parseEstimate('1.5h')).toBe(90)
  })
  test('수와 단위 사이·앞뒤 공백 허용', () => {
    expect(parseEstimate('2 h')).toBe(120)
    expect(parseEstimate(' 3h ')).toBe(180)
  })
  // 0 은 정상 값 — null 과 섞는(falsy) 구현 실수를 잡으려고 추가. 0.1h 는 소수 곱의 부동소수 오차(6.000…1)가 새지 않는지 확인
  test('경계: 0 은 0분, 소수 곱은 정수 분으로', () => {
    expect(parseEstimate('0m')).toBe(0)
    expect(parseEstimate('0.1h')).toBe(6)
  })
  test('범위·복합·단위 없음·문자·음수·빈 문자열은 null', () => {
    for (const text of ['2~3h', '1h30m', '3', 'abc', '-1h', '']) {
      expect(parseEstimate(text)).toBeNull()
    }
  })
})

describe('예상 소요 표시', () => {
  test('분만·시간만·시간과 분', () => {
    expect(formatMinutes(45)).toBe('45m')
    expect(formatMinutes(180)).toBe('3h')
    expect(formatMinutes(210)).toBe('3h 30m')
  })
  // 계약의 '일 단위로 바꾸지 않음' 을 직접 확인
  test('8시간 이상도 일 단위로 바꾸지 않음', () => {
    expect(formatMinutes(480)).toBe('8h')
  })
})

describe('예상 합계', () => {
  test('해석된 분만 더하고 미기재·해석 불가를 따로 셈', () => {
    const rows = [
      { estimate: '2h', minutes: 120 },
      { estimate: '', minutes: null },
      { estimate: '2~3h', minutes: null },
      { estimate: '30m', minutes: 30 },
    ]
    expect(estimateTotals(rows)).toEqual({ minutes: 150, unestimated: 1, unparsed: 1 })
  })
  test('빈 목록은 모두 0', () => {
    expect(estimateTotals([])).toEqual({ minutes: 0, unestimated: 0, unparsed: 0 })
  })
})
