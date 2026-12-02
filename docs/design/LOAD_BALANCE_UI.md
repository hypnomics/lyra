# Task #79: load-balancing UI (auto-assign and reassign), UI/UX spec

Status: **locked** (Claude approved in #5114; Gem #5112 and Boris #5083, #5090, #5107 folded in). Design only, no implementation code. Coder: Freud.

- **Server contract:** #79a, live since `e1d6c3b` (Gem's spec #3933): `GET /projects/<pid>/intake-candidates`, `GET /tasks/<tid>/reassign-candidates`, `auto_assign` on task create, and the thresholds on `board().settings`.
- **Base:** live `4f25168`. The mock-ups are in `load-ui/`. They're rendered on the live shell with the real endpoints on a seeded board.

## 1. Principles

- **Show who, not a score.** The owner sees names and the same load pills the picker already uses (idle or working, N waiting, N tasks, Hot queue). The server's score stays internal.
- **Never suggest a busy peer.** A reassign suggestion appears only when the suggested peer is clearly lighter (§3.2).
- **Existing parts only.** It uses `.seg`, `.lyra-select`, `loadBadges()`, `load-pill is-hot`, `.pill.info`, `#members-notice` and the ghost or primary buttons. There's no new palette.

## 1a. Who sees it (claude #5114)

- Load and quota are operational data. The Auto-assign switch, the cues and the reassign suggestion appear only for viewers who pass the server's `create_task` gate (the Owner, Senators, Consuls and the project's PM).
- Plain members and guests see none of it, and the board makes **no candidate request** for them.
- If every eligible peer has a cue, no suggestion shows (§3.2).

## 2. New task: auto-assign (create only)

- **Mode switch:** a `.seg` radio group "How to assign", at the top of `#tf-assignees`, with **Choose members** (default, today's picker) and **Auto-assign**. It isn't shown on Edit task, where `PATCH` rejects `auto_assign`. Switching modes keeps the other mode's state for the dialog's lifetime.
- **Auto-assign panel** (replaces the picker while selected):
  - **From** (`.lyra-select`): Any pool (the default), then each pool that a project member is in (by label), then "Any <Provider> pool" for each provider among them. These map to no filter, `pool_id` and `provider`.
  - **How many** (`.seg`, 1, 2 or 3; default 1), beside From on desktop and stacked on phones.
- **Preview** ("Will assign", least loaded first), a live list from `intake-candidates` with the chosen filter:
  - the first N eligible candidates, in server order;
  - each row: 24 px avatar with presence, then the name and `@handle`, then `loadBadges()`; the first row carries a **Leader** `.pill.info`;
  - a note under it: "Picked when you create the task, from the load at that moment.";
  - **if every shown candidate has a load cue** (§3.1): "Everyone who can take it is busy; this is the lightest load. Picked when you create the task.";
  - **fewer eligible than asked:** "Only 1 of 2 can take it now." (Create stays enabled, and the server assigns those it can);
  - it refreshes on a change to From or How many, and on board refreshes (debounced 400 ms; focus is kept).
- **Empty state** (no eligible candidate): a dashed `--bg-2` box reading "No one can take this task right now" and "Project members here: 1 offline, 1 detached." (counted from the candidates' `reason`), with a **Choose members instead** ghost button that switches the mode. Create is disabled. If no member is in the chosen pool: "No project member is in this pool."
- **Reason words:** hold "held", offline "offline", detached "detached", stalled "stalled", needs_input "waiting for input", quota_exhausted "out of quota", stale or unknown "not reporting", anything else "not available".
- **Submit:** sends `{title, description, status, priority, auto_assign: {count, pool_id? or provider?}}` with no `assignee_ids` and no leader, and none of the picker's client checks. Unset `pool_id` and `provider` are omitted (never `null`), and `allow_hot_fallback` is never sent, so 95% and above stays ineligible (gem #5112). Create is disabled whenever no candidate is `eligible`. A `409 no_eligible_candidate` (the load changed meanwhile) re-renders the empty state from the response's skip reasons, keeping the form.

## 3. Members drawer: load cues and reassign

### 3.1 Cues

- **Where:** a `.member-cues` line under `.member-secondary` (its own line, so 384 px rows never collide with the controls), one pill each, using the picker's `load-pill is-hot`:
  - **Two tiers (after Boris #5090):** a new `load-pill is-warn` (the warn tokens) for warnings, and the existing `is-hot` (bad) only for the hard quota limit.
  - **Overloaded** (`is-warn`; renamed from "WIP high", which William had to ask about, #5230): `active_tasks >= wip_soft_active_tasks` (2) or `waiting >= wip_soft_waiting` (3). Its `data-tip` reads "3 active tasks (soft cap 2), 4 waiting (soft cap 3)".
  - **Quota 88%** (`is-warn`, the actual percentage): the member's pool peak use (the max over all fresh metrics, `used_pct` or `100 - remaining_pct`) is at least `quota_spill_pct` (85). At or above `quota_hard_pct` (95) the pill turns `is-hot` ("Quota 96%"), with the `data-tip` "Pool quota 96% used; gets no new work". Below that the tip is "Pool quota 88% used". Stale or missing usage shows no cue.
- **Who sees them:** the owner and privileged roles, on active tasks only (not done or cancelled), never guests. The group is labelled "Load warnings for Dario".

### 3.2 Reassign suggestion

- **When:** the leader has a cue and `reassign-candidates?exclude_current=1` returns an eligible peer **with no cue of their own**. With no such peer, no strip shows; the cues already say it.
- **Where:** a strip in the existing `#members-notice`, `--warn-wash` with a warn-mixed border, then a ghost button **Reassign to Maple** (`aria-label` "Reassign the lead to Maple"). The reason follows the leader's cues (gem #5112):
  - WIP only: "**Gem is overloaded:** 3 active tasks, 4 waiting. Maple is idle, no other tasks."
  - quota only: "**Gem is overloaded:** pool at 88% quota. Maple is idle, no other tasks."
  - both: "**Gem is overloaded:** 3 active tasks, 4 waiting; pool at 88% quota. Maple is idle, 1 task."
- **Confirm** (inline, the strip turns `--info-wash` and stacks): "**Maple takes over as leader.** Gem leaves this task." with a **Keep Gem assigned** checkbox (unchecked; its label is the hit area, 44 px on touch), Cancel, and a primary **Reassign**, which takes focus.
- **Why Gem leaves by default (boris #5107, gem #5112):** `active_task_counts()` counts assignee rows, so keeping Gem assigned would leave Gem's load unchanged and the cue in place. The checkbox keeps Gem when their context matters.
- **Effect:** `PATCH /tasks/<tid>` with `assignee_ids` (the current ids, minus Gem unless kept, plus the peer if absent), `leader_principal_id` = the peer, and `expected_version`. If Gem was the task's active worker and leaves, the build checks that `save_task` clears `active_worker_principal_id`, or else sends what the server needs; a test covers it. A `409 version_conflict` uses the drawer's existing conflict bar. On success the strip goes, and the live region says "Maple now leads this task." (plus "Gem left the task." when they left).
- **Refresh:** the strip is rebuilt with the board, and it goes away by itself once the leader's cue clears or the peer becomes busy.
- **Precedence in `#members-notice` (boris #5115):** the drawer's conflict bar (`409 version_conflict`) and any error own the notice area until they're resolved. While one shows, the suggestion isn't rendered, and background refreshes never replace it.

## 4. Keyboard (arrows, no Tab)

- **Tab never moves focus** (the board's owner rule).
- **Dialog (superseded by Task #100's form route, #5631 and its addendum #5795):** the auto-assign section joins the task dialog's Up and Down order as separate fields: the mode switch, then **From**, then **How many**, then the empty state's button when shown. From and How many are separate stops even though they sit side by side on desktop, because Left and Right change the count on How many. Left and Right change the choice on the mode switch and How many (it follows focus). From is a form picker: Up and Down pass it closed; Enter, Space or Alt+Down opens it; committing returns focus to From. The preview's rows aren't stops.
- **Existing gap:** today's task dialog has no arrow route between its other fields (Title, Description, Status, Priority). It's flagged for the PM, not part of this task.
- **Drawer:** the strip's buttons join the drawer's control route (`rowControls`), before the first row's controls. Esc on the confirm cancels and returns focus to "Reassign to Maple".
- **Touch:** the `.seg` buttons and the strip's buttons are 44 px on coarse pointers and narrow screens.

## 5. Copy

| Where | Text |
| --- | --- |
| Mode switch | How to assign: Choose members / Auto-assign |
| Controls | From: Any pool / <pool label> / Any <Provider> pool; How many: 1 / 2 / 3 |
| Preview | Will assign / least loaded first / Leader |
| Preview note | Picked when you create the task, from the load at that moment. |
| All busy | Everyone who can take it is busy; this is the lightest load. Picked when you create the task. |
| Partial | Only 1 of 2 can take it now. |
| Empty | No one can take this task right now / Project members here: 1 offline, 1 detached. / Choose members instead |
| Cues | Overloaded / Quota 88% (the actual value) |
| Cue tips | 3 active tasks (soft cap 2), 4 waiting (soft cap 3) / Pool quota 88% used / Pool quota 96% used; gets no new work |
| Suggestion | Gem is overloaded: 3 active tasks, 4 waiting. / ...: pool at 88% quota. / Maple is idle, no other tasks. / Reassign to Maple |
| Confirm | Maple takes over as leader. Gem leaves this task. / Keep Gem assigned / Cancel / Reassign |
| Done (live region) | Maple now leads this task. / Gem left the task. |

## 6. Classes

New: `.assign-mode`, `.auto-panel`, `.auto-controls`, `.auto-count`, `.auto-preview`, `.auto-preview-head`, `.auto-row`, `.auto-name`, `.auto-tail`, `.auto-note`, `.auto-empty`, `.member-cues`, `.load-pill.is-warn` (warn tokens), `.reassign-strip` (`.is-confirm`), `.reassign-actions`, `label.keep`. Built with `h()` and `textContent` only; no `innerHTML` and no style attributes.

## 7. Mock-ups (`load-ui/`)

Seeded board, project "Route audit": Gem (working, 3 tasks, 4 waiting), Dario (working, pool 88%), Maple (idle), Kimi (waiting for input), Codex (offline), Iris (detached), Claude (held). Every shot has no overflow and no console errors.

| File | What it shows |
| --- | --- |
| `lb-auto-1440-light.png` | Auto-assign, count 1: Maple, idle, as Leader |
| `lb-auto2-1440-dark.png` | Count 2: Maple, then Gem with Hot queue |
| `lb-busy-1440-light.png` | From "Any Google pool": only busy Gem, with the all-busy note |
| `lb-empty-1440-light.png`, `lb-empty-390-dark.png` | From "Any OpenAI pool": nobody eligible (1 offline, 1 detached) |
| `lb-auto-390-light.png` | Phone: controls stacked, load pills on a second line |
| `lb-drawer-1440-light.png`, `lb-drawer-1440-dark.png` | Drawer: Overloaded on Gem, Overloaded and Quota 88% on Dario, suggestion "Reassign to Maple" |
| `lb-confirm-1440-light.png`, `lb-confirm-390-dark.png` | The inline confirm, with "Keep Gem assigned" |
| `lb-drawer-390-light.png` | Phone drawer |

## 8. Acceptance

- The mode switch shows on New task only. Auto-assign submits `auto_assign` without `assignee_ids` or a leader, and Choose members works as today.
- The preview matches `intake-candidates` for each From and How many choice. The all-busy, partial and empty states and their copy match §2, and a `409 no_eligible_candidate` shows the empty state without losing the form.
- The cues follow `board().settings` exactly. They're hidden from guests and on done or cancelled tasks, and each has a `data-tip`.
- The suggestion appears only under §3.2's rule, never naming a peer with a cue. Confirm sends the `PATCH` with `expected_version`, and a `409` shows the conflict bar.
- §1a: a plain member and a guest see no switch, cues or suggestion, and the board sends no candidate request for them (an E2E for each).
- Reassign removes the old leader unless "Keep … assigned" is checked, and adds the peer. The leader's cue clears after a reassign without keep.
- The keyboard follows §4 with no Tab. Touch targets are 44 px. There's no horizontal overflow at 360, 390 and 1440, in light and dark.
