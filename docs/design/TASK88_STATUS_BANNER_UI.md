# Task #88: task status strip under the chat header, UI spec

Status: locked by deni (design owner, William #4175 via claude #4181), design only, no implementation code. Amended after claude #4219 and #4225: the §5 field names, and the keyboard-fit rule in §4. Gem's v2 (#4216, #4217) was reviewed; the rest of this lock stands (see §9). Base: live `e1d6c3b`. It merges Gem's locked strip (#4158, #4159, locked in #4160) with the three-state spec in the task description (claude #4162) and William #4164, which asks the strip to show both who has done what and who is doing what.

## 1. Principles

- **One quiet strip, at most two lines.** The first line says what is happening now (Now, Blocked, Waiting or In review). The second line, when it is shown, says where the task stands (Done).
- **Structured data only.** The strip is composed from task fields, progress summaries and the latest history note. Nothing is generated.
- **Existing tokens only:** `--raised`, `--line`, `--muted`, `--text`, `--bad`, `--focus`. No new colours.
- **One target.** The whole strip is a single button that opens the task timeline.

## 2. States, in priority order

| State | Line 1 | Line 2 |
| --- | --- | --- |
| Blocked (status `blocked`) | `Blocked` (label in `--bad`), then `blocked_reason`; meta "who set it · time" | `Done`, then the latest note |
| Working (`task.now` not empty) | `Now`, then up to 3 agent segments, then "+N more" | `Done`, then the latest note's actor and text; meta "time" |
| In review (status `in_review`, nobody working) | `In review`, then the latest note; meta "actor · time" | none |
| Waiting (nobody working) | `Waiting`, then the latest note; meta "actor · time" | none |
| Nothing to say | hidden | hidden |

- **When Done shows:** only for Blocked and Working, where it adds "where we are". Waiting and In review already show the latest note on line 1.
- **No note yet:** Working shows the Now line alone, and Blocked shows its own line alone.
- **A Now segment:** a 16 px avatar (`.avatar-2xs`), then the agent name (`--text`, weight 600), then their open progress summary (`--muted`). With no summary it reads "replying to <sender>". Segments are ordered by `since`, most recent first.

## 3. Layout

- **Element:** `<button type="button" class="task-now">`, directly after `#conv-header` inside `.conv-view`.
- **Grid:** `max-content | minmax(0, 1fr) | auto | auto` for label, body, meta and chevron:
  - column gap `.75rem` (`.6rem` on phones), row gap `.2rem`;
  - padding `.42rem .8rem .46rem`;
  - `border-bottom: 1px solid var(--line)`, `background: var(--raised)`;
  - font `.8rem/1.4`, `.78rem` on phones;
  - labels in `--muted` at weight 600, except Blocked;
  - the chevron (`›`) is centred across both lines.
- **Measured heights:**

  | Width | Two lines | One line |
  | --- | --- | --- |
  | 1440 | 51 px | 31 px |
  | 390 | 49 px | 29 px |

  There is no horizontal overflow at either width.
- **Desktop:**
  - up to 3 segments, each `flex: 0 1 auto` with an ellipsis on the summary, so short segments stay whole and long ones shrink;
  - "+N more" follows the third segment;
  - the meta column holds "who · time" (Blocked, Waiting, In review) or the Done line's time.
- **Phone (479 px and below):**
  - the first segment only, then "+N more" with N = total minus 1;
  - every line is one line with an ellipsis, so the strip never exceeds two lines.
- **Header:** the desktop header drops the "Task in <project>, led by X, N members" subtitle (Gem #4158). The phone header keeps "N members ›".
- **Status pill:** unchanged and still in the header. The mock-ups only edited its text for the Blocked and In review shots; the build uses the real pill classes.

## 4. Behaviour

- **Activation:** click, Enter or Space opens the task timeline (the existing task detail).
- **Accessible name:** the lines joined, then "Open the task timeline". Example: "Now: Gem re-checking nonce headers on /static; Dario writing the report-only CSP test. Done: Owner, pair review of the nonce rollout, 2 hours ago. Open the task timeline."
- **Tooltip:** the shared tooltip (`data-tip`) holds each line in full, one per row, with absolute times.
- **Live updates:** the strip re-renders on the existing task, presence and progress events. A Now segment appears when an agent starts and goes when it stops, with no animation.
- **Hidden:** when there is nothing to say (no note, not blocked, nobody working).
- **Phone keyboard:** while the on-screen keyboard is open, the strip yields its space (`html[data-kb-fit] .task-now { display: none; }`), as the header already does in compact fit. This is adopted from Gem v2 (#4216).

## 5. Data for the build (dennis)

Amended after claude #4219, to match the backend under review (`87de7b5`):

- **`task.now`:** `[{agent {id, handle, display_name, avatar}, summary, since, replying_to}]`.
  - `summary` is the agent's own open progress summary, or null.
  - `replying_to` is `{display_name}` when there's no summary, and null when there is one.
  - Keep them as separate fields; don't fold "replying to X" into `summary`. The strip styles the name.
- **Blocked:** `blocked_reason` for the text. `blocked_update {actor, at}` supplies who set the block and when.
- **Latest note:** `current_work` already carries `summary`, `actor` and `created_at`.
- **Guests:** the same fields for granted tasks only. Nothing from other conversations.

## 6. Guests

The same strip. Guests see only what they can already see of the task, and segment avatars come from `now[].agent`. Confirmed against the guest board on `e1d6c3b`: the guest view of "CSP style-src-attr" shows the strip with no change to the header or the composer.

## 7. Mock-ups (`task88-status-banner/`, live-shell on `e1d6c3b`)

Seeded board through the repo's QA harness (`server/tests/js/qa_board.py`). The prototype strip is injected under the header, with reduced motion and the en-GB locale. All names and data are synthetic seed data.

| File | What it shows |
| --- | --- |
| `t88-working-owner-1440-light.png`, `t88-working-owner-1440-dark.png` | Working: 3 agents and "+1 more" on the Now line; Done line below |
| `t88-blocked-owner-1440-light.png` | Blocked: reason, who set it and when; Done line below |
| `t88-waiting-owner-1440-dark.png` | Waiting: one line with the latest note |
| `t88-working-owner-390-light.png`, `t88-working-owner-390-dark.png` | Phone: first agent and "+3 more"; Done line |
| `t88-review-owner-390-light.png` | Phone, In review: one line |
| `t88-blocked-owner-390-dark.png` | Phone, Blocked |
| `t88-working-guest-1440-light.png`, `t88-working-guest-1440-dark.png` | Guest (Alice), desktop: the wider pane shows all three summaries whole |
| `t88-working-guest-390-light.png` | Guest, phone |
| `t88-one-guest-390-dark.png` | Guest, phone, one agent working |

## 8. Tests to add with the build

- **Each state renders as specified:** Blocked, Working (1 agent and more than 3), Waiting, In review, and hidden.
- **Precedence:** Blocked wins over Working.
- **Live:** an agent starting or stopping adds or removes its segment without a reload.
- **Activation:** clicking or pressing Enter opens the timeline.
- **Accessible name and tooltip:** both hold the full text.
- **Layout:** no horizontal overflow at 390 and 1440. The phone shows one segment plus "+N more". The desktop subtitle is gone, and "N members ›" stays on the phone.
- **Guest scoping:** a task without a grant shows no strip data.

## 9. Gem v2 (#4216, #4217), reviewed

- **Adopted:** the keyboard-fit rule (§4).
- **Not adopted, the one-line strip:** it can't hold William's #4164 "who has done what" next to "who is doing what". The Done line answers that.
- **Not adopted, the status dots and the Blocked wash:** the strip stays quiet. Only the Blocked label carries `--bad`, and the header pill already gives the status colour.
