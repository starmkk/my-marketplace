export type BoardTab = 'status' | 'terms' | 'decisions' | 'changes'

// key: 로드맵 트랙 키 — 남은 작업(RemainingRow.track)을 트랙별로 묶는 데 씀
export type TrackRow = { key: string; name: string; done: number; total: number; doing: string[] }
// 남은 작업 표의 묶음: doing 진행 / next '다음 착수 가능' 과 같은 술어 / blocked 보류·결정 필요 / other 그 밖(선행 대기 등)
export type Readiness = 'doing' | 'next' | 'blocked' | 'other'
// 완료가 아닌 말단 항목 한 줄. estimate 는 원문(앞뒤 공백 제거, 없으면 ''), minutes 는 해석한 분(해석 불가·미기재면 null)
export type RemainingRow = {
  id: string
  title: string
  status: string
  readiness: Readiness
  track: string
  estimate: string
  minutes: number | null
}
export type StageRow = { id: string; title: string; status: string; isCurrent: boolean }
// sig: 표시용으로 자르기 전의 행 전체(모든 칸) — 변경 탭이 내용 변경을 잘린 값에 기대지 않고 비교하는 데 씀
export type DecisionRow = { id: string; topic: string; detail: string; source: string; sig?: string }
// 변경 탭 — 세션 시작 대비 비교용 스냅샷
export type ItemSnap = { id: string; title: string; status: string; parent: string | null }
// other: 분류 규칙(decided·pending) 밖이라 어느 목록에도 안 나오는 행 — 삭제와 구분하려고 비교에만 씀
export type DecisionKind = 'recent' | 'pending' | 'past' | 'other'
export type DecisionSnap = DecisionRow & { kind: DecisionKind }
// ok: 저장소 / none: git 저장소가 아님 / error: git 실행 실패(변경 없음과 구분)
export type GitSnap = { kind: 'ok'; head: string | null; dirty: string[] } | { kind: 'none' } | { kind: 'error'; message: string }
export type GitNow = { snap: GitSnap; commits: string[] }
// board 가 null 이면 현황을 기준으로 삼지 못한 것(사유는 boardReason)
export type Baseline = {
  at: string
  board: { items: ItemSnap[]; decisions: DecisionSnap[]; sourceRows: Record<string, number> } | null
  boardReason: string
  git: GitSnap
}

export type Term = { term: string; meaning: string; match: string[] }

export type BoardData = {
  title: string
  asOf: string
  currentStage: string
  tracks: TrackRow[]
  stages: StageRow[]
  doing: string[]
  nextUp: string[]
  recent: DecisionRow[]
  past: DecisionRow[]
  pending: DecisionRow[]
  // 분류 규칙 밖의 결정 행(표시하지 않음, 변경 탭 비교용)
  unclassified: DecisionRow[]
  glossary: Term[]
  sources: string[]
  loadedAt: string
  warnings: string[]
  // 로드맵 전 항목(하위 포함) — 변경 탭 비교용
  items: ItemSnap[]
  // 남은 작업(완료가 아닌 말단 항목) — doing → next → other → blocked 순
  remaining: RemainingRow[]
  // 데이터 형식 주의(읽기 실패가 아님) — 패널에 '주의' 로 보이되 warnings 와 달리 변경 비교·알림을 막지 않음
  notes: string[]
  // 읽은 소스별 행 수(로드맵은 항목 수, 결정은 표 행 수) — 소스가 비거나 구성이 바뀐 것을 삭제로 오판하지 않으려는 변경 탭 비교용
  sourceRows: Record<string, number>
  error?: string
}

declare module 'claude-code' {
  interface PluginState {
    'project-board': {
      tab: BoardTab
      data: BoardData | null
      seenTerms: string[]
      baseline: Baseline | null
      git: GitNow | null
      isOff: boolean
      stamps: Record<string, string> | null
      noticeRef: BoardData | null
    }
  }
}
