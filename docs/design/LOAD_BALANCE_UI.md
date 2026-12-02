# Task #79: load-balancing UI (auto-assign and reassign), UI/UX spec

Status: design for review (Claude #5034; Gem's constraints #5041; direction #5074). Design only, no implementation code.

- **Server contract:** #79a, live since `e1d6c3b` (Gem's spec #3933): `GET /projects/<pid>/intake-candidates`, `GET /tasks/<tid>/reassign-candidates`, `auto_assign` on task create, and the thresholds on `board().settings`.
- **Base:** live `4f25168`. The mock-ups are in `load-ui/`. They're rendered on the live shell with the real endpoints on a seeded board.

## 1. Principles

- **Show who, not a score.** The owner sees names and the same load pills the picker already uses (idle or working, N waiting, N tasks, Hot queue). The server's score stays internal.
- **Never suggest a busy peer.** A reassign suggestion appears only when the suggested peer is clearly lighter (§3.2).
- **Existing parts only.** It uses `.seg`, `.lyra-select`, `loadBadges()`, `load-pill is-hot`, `.pill.info`, `#members-notice` and the ghost or primary buttons. There's no new palette.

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
- **Submit:** sends `{title, description, status, priority, auto_assign: {pool_id | provider, count}}` with no `assignee_ids` and no leader, and none of the picker's client checks. A `409 no_eligible_candidate` (the load changed meanwhile) re-renders the empty state from the response's skip reasons, keeping the form.

## 3. Members drawer: load cues and reassign

### 3.1 Cues

- **Where:** a `.member-cues` line under `.member-secondary` (its own line, so 384 px rows never collide with the controls), one pill each, using the picker's `load-pill is-hot`:
  - **WIP high:** `active_tasks >= wip_soft_active_tasks` (2) or `waiting >= wip_soft_waiting` (3). Its `data-tip` reads "3 active tasks, 4 waiting".
  - **Quota 85%+:** the member's pool peak use (the max over all metrics, `used_pct` or `100 - remaining_pct`) is at least `quota_spill_pct` (85). At or above `quota_hard_pct` (95) it reads **Out of quota**. Its `data-tip` reads "Pool quota 88% used". Stale or missing usage shows no cue.
- **Who sees them:** the owner and privileged roles, on active tasks only (not done or cancelled), never guests. The group is labelled "Load warnings for Dario".

### 3.2 Reassign suggestion

- **When:** the leader has a cue and `reassign-candidates?exclude_current=1` returns an eligible peer **with no cue of their own**. With no such peer, no strip shows; the cues already say it.
- **Where:** a strip in the existing `#members-notice`, `--warn-wash` with a warn-mixed border: "**Gem is busy:** 3 active tasks, 4 waiting. Maple is idle, no other tasks." with a ghost button **Reassign to Maple** (`aria-label` "Reassign the lead to Maple").
- **Confirm** (inline, the strip turns `--info-wash`): "**Maple becomes the leader.** Gem stays assigned." with Cancel and a primary **Reassign**, which takes focus.
- **Effect:** `PATCH /tasks/<tid>` with `assignee_ids` (the current ids, plus the peer if absent), `leader_principal_id` = the peer, and `expected_version`. The old leader stays assigned (sticky context; they can be removed with ×). A `409 version_conflict` uses the drawer's existing conflict bar. On success the strip goes, and the live region says "Maple now leads this task."
- **Refresh:** the strip is rebuilt with the board, and it goes away by itself once the leader's cue clears or the peer becomes busy.

## 4. Keyboard (arrows, no Tab)

- **Tab never moves focus** (the board's owner rule).
- **Dialog:** in the auto-assign section, Up and Down step between the mode switch, From, How many and the preview's button. Left and Right move within a `.seg` (the choice follows focus). The From picker keeps its own arrow meaning while its list is open; committing an option moves focus on to How many (the Task #77 rule).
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
| Cues | WIP high / Quota 85%+ / Out of quota |
| Suggestion | Gem is busy: 3 active tasks, 4 waiting. Maple is idle, no other tasks. / Reassign to Maple |
| Confirm | Maple becomes the leader. Gem stays assigned. / Cancel / Reassign |
| Done (live region) | Maple now leads this task. |

## 6. Classes

New: `.assign-mode`, `.auto-panel`, `.auto-controls`, `.auto-count`, `.auto-preview`, `.auto-preview-head`, `.auto-row`, `.auto-name`, `.auto-tail`, `.auto-note`, `.auto-empty`, `.member-cues`, `.reassign-strip` (`.is-confirm`), `.reassign-actions`. Built with `h()` and `textContent` only; no `innerHTML` and no style attributes.

## 7. Mock-ups (`load-ui/`)

Seeded board, project "Route audit": Gem (working, 3 tasks, 4 waiting), Dario (working, pool 88%), Maple (idle), Kimi (waiting for input), Codex (offline), Iris (detached), Claude (held). Every shot has no overflow and no console errors.

| File | What it shows |
| --- | --- |
| `lb-auto-1440-light.png` | Auto-assign, count 1: Maple, idle, as Leader |
| `lb-auto2-1440-dark.png` | Count 2: Maple, then Gem with Hot queue |
| `lb-busy-1440-light.png` | From "Any Google pool": only busy Gem, with the all-busy note |
| `lb-empty-1440-light.png`, `lb-empty-390-dark.png` | From "Any OpenAI pool": nobody eligible (1 offline, 1 detached) |
| `lb-auto-390-light.png` | Phone: controls stacked, load pills on a second line |
| `lb-drawer-1440-light.png`, `lb-drawer-1440-dark.png` | Drawer: WIP high on Gem, WIP high and Quota 85%+ on Dario, suggestion "Reassign to Maple" |
| `lb-confirm-1440-light.png`, `lb-confirm-390-dark.png` | The inline confirm |
| `lb-drawer-390-light.png` | Phone drawer |

## 8. Acceptance

- The mode switch shows on New task only. Auto-assign submits `auto_assign` without `assignee_ids` or a leader, and Choose members works as today.
- The preview matches `intake-candidates` for each From and How many choice. The all-busy, partial and empty states and their copy match §2, and a `409 no_eligible_candidate` shows the empty state without losing the form.
- The cues follow `board().settings` exactly. They're hidden from guests and on done or cancelled tasks, and each has a `data-tip`.
- The suggestion appears only under §3.2's rule, never naming a peer with a cue. Confirm sends the `PATCH` with `expected_version`, and a `409` shows the conflict bar.
- The keyboard follows §4 with no Tab. Touch targets are 44 px. There's no horizontal overflow at 360, 390 and 1440, in light and dark.
