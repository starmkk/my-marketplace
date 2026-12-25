---
name: subagent-delegation
description: >
  서브에이전트 위임·토큰 비용 정책 상세 — 위임 여부 판단, 검증 묶음(bundle) 구성, 워크플로우
  규모(단계당 4–6개), 에이전트 타입 선택, 난이도별 모델 배정(haiku·sonnet·opus·fable)과 effort,
  프롬프트·턴 길이 제한, 파일 경유 결과 전달, 보고 길이, 장시간 실행 분담을 다룬다.
  Agent 도구로 서브에이전트를 띄우기 직전, Workflow 스크립트를 작성·실행할 때, 에이전트 프롬프트를
  쓸 때, 모델·effort 를 고를 때, 서브에이전트 보고를 검증할 때, "ultracode", "use AgentTool",
  "서브에이전트", "위임", "병렬로", "워크플로우", "토큰 비용" 이 언급될 때 사용하라.
  model 필수 전달·소규모 작업 위임 금지·메인 세션 판정 원칙은 전역 CLAUDE.md 에 있으며 이 스킬은
  그 상세판이다.
---

# 서브에이전트 위임 · 토큰 비용 — 상세

- 전역 `~/.claude/CLAUDE.md` 의 해당 절 원문을 그대로 옮긴 상세판임. 전역 CLAUDE.md 에는
  매 턴 지켜야 할 핵심 규칙과 이 스킬로의 트리거만 남아 있음
- 전역 요약과 어긋나면 이 스킬이 기준임

## Work Execution — Subagents & Token Cost (IMPORTANT)

Cost comes from **agent count × fixed context** and **long agent conversations**, not from output.
Each new agent loads CLAUDE.md, the skill list, and MCP tool schemas before doing anything.
Measured first-request size (median, 2026-11-10~17): Agent-tool `general-purpose` 46.6k (N=61) ·
`workflow-subagent` 48.3k · `Explore` 26.6k · `strategic-code-reviewer` 32.7k ·
`wf-worker` 16.5k · `wf-reader` 9.9k~13.3k · `web-fetch` 3.8k.
(Measured 2026-10-13: a 17-agent review workflow used ~6.8M cache-read tokens to produce
~6k output tokens and no files; one 34-turn reviewer used half of it. Details:
`Nemotron3.dir/docs/references/2026-10-13-agent-token-cost-measurement.md`)

- **Delegate only when the work outweighs the fixed cost.** Small tasks (checking a few source lines,
  editing 1–2 files, recomputing one number) are done in the main session or bundled into another
  agent's task. Run independent large tasks in parallel in a single message
- **`ultracode`, `use AgentTool`, or an explicit workflow request** lifts only the restriction on
  *whether* to delegate. Every sizing, bundling, model, and report rule below still applies
- **Bundle verification**: never one agent per finding. Group by perspective (e.g. numeric
  reproduction / contract & boundary conditions) or by task. Standard shape: implement 1 →
  adversarial verification 2 perspectives → fix 1
- **Workflow size**: 4–6 agents per phase. Before running more than 10 agents in total, consider
  bundling or direct handling first. Re-run an interrupted workflow with `resumeFromRunId`
- **File ownership per stage**: each editing stage's prompt lists the files it owns. The stage runs
  `git diff` on them before editing; a change it did not make, or one outside its list, is reported
  rather than edited or reverted (2026-11-14~18: concurrent edits duplicated an item, rolled back)
- **Agent tool: always pass `subagent_type`** (an omitted one is denied by this plugin's
  `agent_type_guard.py` hook) and choose the cheapest type that can do the work
  - edit/execute → `workflow-policy-plugin:wf-worker`; read/review/verify/locate files or
    symbols → `workflow-policy-plugin:wf-reader` (`Explore` costs 2.0–2.7x as much); URL →
    `web-fetch`; a specialist agent where its rules are the point
  - `general-purpose` only when the task needs MCP, WebSearch, or Skill tools
  - Do not `fork` in a long session (it inherits the whole conversation). Continue an existing
    agent with `SendMessage` to the `agentId` from its spawn result for follow-up work in the
    same context — limits: core-logic implementers "One core implementer per stage" (below);
    reviewers `code-authoring-review` "One reviewer per implementation unit"
- **Agent lifecycle — omit `name` unless a live team is the point** (measured 2026-11-19 with
  agent teams on, `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS`)
  - Without `name`: the background agent ends after its report (`completed`), and `SendMessage`
    to its `agentId` resumes it with its context — this is how a reviewer is kept from design
    consult to diff review. Write the `agentId` into the step's notes file so it survives
    context compaction
  - With `name`: it becomes a teammate (with `teammateMode: "tmux"`, a separate process in a tmux
    pane) that idles after its report and never exits by itself — seen: 44 min idle at ~390 MB
    RSS, still listed as running after the milestone and the handoff; the team registries hold
    541 such named reviewers, critics and workers left since 07-30. `TaskStop` ends it, but the
    name is no longer reachable afterwards (no resume)
  - Reuse of a named one: an idle teammate makes no requests (39 min idle: 0) and continues with
    its context on `SendMessage(to: "<name>")`, so keep it while this session will reuse it.
    Stop it once it will not be reused here: save the result to a file, `TaskStop({task_id:
    "<name>"})` from the lead, then check `ListAgents`. In tmux mode a stopped teammate cannot be
    revived (the agent-teams docs say in-process mode restores it on the next message). Stop it
    before ending the session or `/clear` — a new session cannot address it. Keeping it alive
    saves no tokens: a reuse after a long idle re-reads its whole context (the docs give a 5-min
    default cache for in-process teammates), the same as resuming an unnamed subagent
  - Context: neither a teammate nor a subagent inherits the lead's conversation (measured: first
    request 12k–42k tokens vs ~600k for the lead; docs: "The lead's conversation history does not
    carry over"). They start from the agent definition, CLAUDE.md, git status and the spawn
    prompt, so the prompt carries the work basis and task-specific context. Only `fork` inherits
  - The `agent_type_guard.py` hook adds a model-only notice when a named Agent is spawned with
    agent teams on
- **Workflow stages: always pass `agentType`.** Omitted = `workflow-subagent`, which loads every tool
  definition plus the whole skill list (~48k tokens before the task; measured 2026-11-17: 468 agents,
  326M input-equivalent tokens in 30 days, ~80% fixed overhead — `claude-insights`
  `experiments/2026-11-17-workflow-tokens/report.md`). The Workflow API has no per-call tool limit,
  so a lean agent definition is the only lever
  - implement/fix stages → `workflow-policy-plugin:wf-worker` (Bash·Read·Edit·Write);
    review/investigate/verify stages → `workflow-policy-plugin:wf-reader` (Bash·Read); keep a
    specialist type (e.g. `code-quality-plugin:strategic-code-reviewer`) where its rules are the point
  - A review or verify stage that must write its own record file (findings, cross-check notes)
    → `wf-worker`: `wf-reader` cannot write, so it returns the record in its result field and
    the main session has to copy it out (seen 2026-12-08 in WeSpeaker: a plan cross-check
    agent's `revise2-verify.md`)
  - Write the plugin prefix. In a Workflow an unprefixed or unknown `agentType` fails with
    `agent type ... not found` (seen 2026-11-17; a process started before the plugin install also
    fails — restart it); in a skill's `agent:` frontmatter it silently falls back to the full
    toolset (seen with `mnn-source-inspector`)
  - A stage that needs a skill gets the SKILL.md path in its prompt and Reads it — giving the Skill
    tool brings the whole ~14k skill list. `schema` still works (the harness adds StructuredOutput)
    - Resolve that path to the installed version when writing the prompt
      (`ls -d ~/.claude/plugins/cache/vibe-coding-tools/<plugin>/*/ | sort -V | tail -1`) — not a
      version copied from an earlier prompt or handoff (2026-12-10: 1.0.47 paths after 1.0.48
      shipped) and not a bare `*/` glob: the cache keeps old versions (2026-12-12: dev-helper-plugin
      17, workflow-policy-plugin 12), so `*/` matches every one of them
- **Fewer, fuller requests** (cost grows with requests × context): 91% of workflow requests carried
  one tool call and 56% of Bash calls were single-file reads — issue independent reads in one message
  or one Bash that prints several files/ranges. Split work that would pass ~40 requests into stages
  with a short file hand-off (agents over 40 requests were 20% of agents and 46% of cost) — refute
  and judgment agents too: split their item list across stages
  - Code-path fact-finding: split the questions into 2–3 groups (by code path or module), one
    agent per group, aiming at ≤ ~30 requests each — below the ~40 split because every file read
    stays in its context. Not one agent per question (as in the bundle rule)
    - Before delegating, the main session gives every group the same list of shared files and
      locations (path · line range), so no group searches for and re-reads the same files
    - Model per group: `opus` for a group that interprets numbers or formats (dtype, precision,
      thresholds, arithmetic); `sonnet` for a group that only collects locations or lists
    - One agent holding many questions makes more requests as its context grows, so its cost
      rises as requests × context (seen 2026-12-06: three opus fact-finders, each given several
      code-path questions, ran 55–59 requests at 210k–276k context; two of them cost ~1.5M
      input-equivalent each vs 0.79M for a 32-request sonnet fact-finder in the same workflow)
    - More groups did not lower the total (seen 2026-12-06~07, WeSpeaker): with 5–6 groups
      (opus 4–5 + sonnet 1–2) each agent kept near the request cap, yet fact-finding totals went
      4.24M (L7, before this split rule) → 5.20 → 6.03 → 4.30 → 5.06 → 4.07M (L8–L11b), every
      agent starting with a fresh code search; a diff review split into 29 + 34 requests cost
      1.96M vs 1.83M for one 66-request review. Three `sonnet` groups (L12) cost 0.82M but
      misreported one value — the fp16 value of eps 1e-7 as 5.96e-8, actually 1.19e-7 (caught by
      the main session) — hence `opus` for numeric groups
- **One core implementer per stage** (the Agent-tool implementer of core logic — the model the
  active profile assigns to it: `opus` by default (`adviser`) and under `model-profile opus`,
  `fable` under `model-profile fable`): spawn a
  fresh implementer for each stage, with the previous stage's detail file as its hand-off. A
  stage is one implementation unit in the reviewer rule's sense — one plan step sized under the
  ~40-request split — and ends at its commit, or, with no commit, at the report the main session
  accepts. For work with several stages, get the user's approval once at the start to commit after
  each stage gate passes (parallel stages: once, after their merged gate), then review with
  `git diff <previous commit>`; a standing rule that every commit needs approval wins until the
  user lifts it (seen 2026-12-25: 325 uncommitted files with no rollback point). A review that
  covers several stages (e.g. a whole-diff review) is applied as its own stage. `SendMessage`
  continuation of the same implementer is limited to one round that bundles
  every finding of the stage (diff review, adversarial verification, the main session's
  build/test results); a second round goes to the main session if small (1–2 file edits), else
  to a new implementer in the same stage (the reviewer stays). If the findings took over 5
  minutes to gather after the implementer's last request, skip the continuation as well — its
  cache has expired and resuming rewrites the whole context (seen 2026-12-05 07:52: one
  review-fix continuation rewrote 857k tokens) — and a new implementer, or the main session if
  small, applies them. An implementer that stops for a
  main-session decision ends its stage — the decision goes into the next implementer's prompt.
  A Workflow stage is already a fresh agent, and an agent's wake-up on its own background command
  is not a continuation (the 5-minute rule below still applies). Non-core implementers follow
  the ~40-request split above (seen 2026-12-05: one `fable` implementer chained 5 stages — 279
  requests, mean context per stage 139k→923k, one auto-compaction, 74% of its cache reads were
  context carried over from earlier stages, 6 full-context rewrites after >5-min gaps between
  messages)
  - Under the default `adviser` profile the `fable` guide writer and answerers are not
    implementers and are never continued: one fresh `fable` per guide unit (writes
    `impl-guide.md`) and one per
    question (reads the question file, writes one answer file). An `opus` implementer that stops
    on a question ends its run, not the stage: a fresh `opus` resumes the same stage from its
    notes, the files and the answer, so the one continuation round stays for the stage's review
    findings. Question cap, file forms and agent labels: `dev-helper-plugin:model-profile`
- **No command over 5 minutes inside an agent**: the prompt cache expires after 5 idle minutes and
  the next request rewrites the whole context (128 misses, 7.3% of workflow cost). Long builds/tests
  run from the main session in the background, or are split
  - Workflow agents follow the same rule: long runs (mutation runners, bundled test suites) are
    launched by the main session in the background; agents only design and judge
  - An agent that must wait on a run repeats a blocking wait of at most 4 min 30 s per call
    (e.g. `timeout 270 tail --pid=<pid> -f /dev/null` with the Bash `timeout: 280000`) — never
    status polling every few seconds
  - The Bash tool's `timeout` is in milliseconds; without it a call moves to the background at
    120 s (the command keeps running), so a wait or run over 2 minutes needs `timeout` set above
    it (max 600000). Seen 2026-12-05 in voiceguard: 5 calls without `timeout` moved at 120 s, one
    `timeout: 180000` at 180 s (taken for a 3-minute harness limit) and `timeout: 590` at 0.59 s
  - Seen 2026-12-05, one mutation-verification workflow of 36.9M tokens: a refute agent polled a
    background pytest every few seconds ~480 times (19.2M cache reads), and three mutate agents
    repeated `timeout 570` blocking waits (37 rewrites after the 5-min cache expiry, 10.0M)
  - Generating a large file in one response also runs past 5 minutes and expires the cache: write
    a skeleton first, then fill it section by section (or function by function) with Edit,
    keeping each request's output under ~20k tokens — plan drafts and revisions, implementation
    and test files alike. The main session puts this rule in the prompt of every agent that writes
    a large file (plan, implementation, test). Seen 2026-11-28~12-07 in WeSpeaker (24 cases):
    whole-file Writes of 30–97k output tokens took over 5 minutes (up to 820 s), and the next
    request rewrote the whole 160–395k context with no cache read (≈ 7.7M in all); two in a row
    chain (one implementer: 0.39 + 0.49 = 0.88M); the largest, a revised PLAN of 97k output, took
    820 s. The plan-draft stage repeated it in five consecutive rounds (L8–L11b), and
    implementation and test files in at least 7 cases
- **Model by difficulty** (default profile = `adviser`, user decision 2026-12-10; the
  `dev-helper-plugin:model-profile` skill, invoked only on user request, switches the session to
  `opus` or to `fable` — the former default, with a `fable` core-logic implementer) —
  `haiku`: mechanical substitution, file listing, format conversion ·
  `sonnet`: porting, non-core implementation (glue/wiring, CLI I/O, build files, JNI/Java
  boilerplate), tests, peripheral scripts (build, data prep), doc drafts, source
  cross-checks, number recomputation · `opus`: **core-logic implementation** (a module's central
  algorithm/public API, with its TDD tests — a fresh one per stage), review fixes, root cause
  analysis, conflicting evidence, adversarial review and diff review (an `opus` other than the
  implementer) · `fable`: plans and design decisions, implementation guides (`impl-guide.md`, a
  fresh one per guide unit), question answers (a fresh one per question), and escalation when
  opus produced an unreliable or conflicting result or a wrong verdict is very costly
  - **Design consult before implementing** (`strategic-code-reviewer`) is a design decision, not a
    review: `fable` under `adviser` and `fable`, `opus` under `model-profile opus`. The diff review
    after implementing stays `opus` (seen 2026-12-24~26: 3 of 5 consults in `adviser` sessions ran
    on `opus`)
  - `fable` does not review implementation diffs. The procedure (design consult → guide →
    implement → question → review → fix), file forms, question cap and labels are in the adviser
    sections of `dev-helper-plugin:model-profile` — consult it with `adviser` (keeps the
    default, not a switch) before a core-logic stage
  - Work whose mistake would pass silently (e.g. archive export rules in a build file) is
    core-logic regardless of file type
  - Pass `model` on every Agent call and workflow stage (omitted = inherits the main session model)
  - `effort` omitted = `CLAUDE_CODE_SUBAGENT_EFFORT` (`medium` in `settings.json`, user decision
    2026-12-23); where it is unset, the main session's level is inherited. Pass `"low"` for mechanical
    haiku/sonnet tasks · leave `medium` for everything else, core-logic implementation included ·
    `"high"` for every `fable` agent, and for `opus` on hard root-cause analysis, a verdict whose
    mistake would pass silently, or after `medium` fell short on the same kind of stage · `"xhigh"`
    only after `high` fell short or for a long autonomous run. Keep one level across same-kind stages of a
    workflow. The same level name means a different amount of thinking on each model version, so
    re-check these starting points when the `opus`/`sonnet` alias moves to a new version
- **Keep agent prompts and turns short**
  - A prompt holds only what the agent acts on — task, input paths, done criterion; no session
    history or background
  - Subagents do only what their prompt says; a user message that surfaces mid-run is left to the
    main session
  - Never paste CLAUDE.md rules into prompts (auto-injected); name only the needed rule or skill
  - Give long-running investigators the exact files, line ranges, and questions to answer
    (e.g. "read only design §6.2 (lines 761-819) and `hf_runner.py:51-106`, answer Q1–Q3")
  - Reference large docs by section/line range, never whole
  - Subagents skip Serena `initial_instructions` and unlisted skills unless the task needs symbol
    navigation or that skill. One that does need symbols calls `initial_instructions` once for its
    Serena session id, then `activate_project` with its worktree path and that id — Serena 2.1
    requires both `project` and `session`, and the id is not in the server instructions (Serena
    failures in voiceguard were all "No active project"). If that fails, it says so once and uses
    grep/Read
    - Serena `relative_path` is from the Serena project root (where the main session started), not
      the subfolder the prompt `cd`s into, and a file whose language is not in the project's
      `language_servers` is "ignored". A prompt that sets a subfolder root names that path prefix
      and the served languages (2026-12-10 VDD `R = …/ResNet18_mnn`: 9 cwd-relative
      FileNotFoundError, then 6 "path is ignored" for `.cc`/`.h` on a python-only server)
  - In a worktree session, temp scripts and outputs go under that worktree's `experiments/` — the
    original checkout's scratchpad path is outside the isolation boundary and is refused
- **Pass results through files, not prompts**: a stage writes its details to
  `experiments/<date>-<topic>/` (`<topic>-detail.md`, `.json`, `.txt`) and returns only the
  conclusion and paths; the next stage gets the path plus a few summary lines. In workflow
  scripts, interpolate a full prior result only in the final fix stage that must judge it
  - Name the exact output directory and file name in the prompt. The harness refuses a subagent's
    `.md` Write whose name starts with report/summary/findings/analysis (case-insensitive; seen
    2026-11-16~21: 6 of 6 refused, 120 other `.md` names written), and the refused agent then
    returns the whole body, which fills the main context (2.4k-16.7k characters each) — never
    assign such a name to a subagent
  - The main session writes `report.md` itself: conclusion, verdict, links to the detail files,
    30 lines or fewer. It reads only the detail lines it must judge and never copies the body
- **Short reports**: conclusion / verified / not verified / artifact paths; details in files (a
  detail file past 500 lines is split per Document Size). Use `schema` in workflows
- **Long runs**: for GPU sweeps or long device measurements, the agent prepares a small smoke run and
  the command; the main session launches the real run in the background. Agents never poll
  - Waiting (main session and agents): launch with `run_in_background` and wait for its completion
    notification (in the REPL, where `run_in_background` is unavailable, give `$` a short
    `.timeout(3000)` — the command moves to the background) — no `sleep N; …` chains or
    `until`/`pgrep` loops in Bash. A condition with no notification goes to `Monitor`; an agent
    waiting on a run it did not launch uses the ≤4 min
    30 s blocking wait above. While waiting, report in one line what is running and its
    expected end time (seen 2026-11-20: 7 wait failures on aip1, `sleep 45` blocked on aip2, and a
    user asking at 17:30 what the session was waiting for)
  - Idle compaction (main session too): Claude Code compacts a 1-hour-cache session after about
    54 idle minutes once its context is ≥ 200k tokens (`CLAUDE_CODE_IDLE_COMPACT_MIN_TOKENS`),
    whatever the context-window % shows. Right before ending the turn to wait more than 45
    minutes (background verify, measurement, mutation workflow, a reply) with context ≥ 200k: at a
    milestone boundary write the handoff first (session-coordinator: handoff → [준비됨]); otherwise
    accept the compaction and re-read the handoff and its conditions (holds, bans, turns) after it
    (seen 2026-12-05: 80 of 81 auto-compactions came after 53.4–54.0 idle minutes, before any 70%
    notice)
- **The main session decides what is correct.** A subagent report is evidence; confirm its numbers
  and verdicts with a reproduction command or the original source (wrong comparison points have
  produced wrong conclusions before). Never assign judgment-critical work to a lower tier
- A project CLAUDE.md that restricts subagent usage further takes precedence
