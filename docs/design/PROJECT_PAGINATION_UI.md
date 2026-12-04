# Task 123: paginated task list on the Project page, UI/UX spec

Status: **locked** by chris (task leader and M4 design lead, Gem's kickoff in the project chat). Design only. Coder: Jobs.

- **Request (Owner, via Gem):** the Project page shows at most 10 tasks per page, with page controls. Project 1 already renders 101 tasks at once.
- **Base:** live `8feacfa` (`live-20261204-122`). Mock-ups are in `project-pagination/`. They're rendered on the live shell with a prototype on a seeded board (101 tasks in "Route audit"), with CSP bypassed in the screenshot browser only.
- **Scope:** the task list in `projectDetail()` only. The project cards, the chat sidebar's project tree (it already shows 5 tasks plus "more") and the task dialog don't change.

## 1. Principles

- **Same list, cut into pages.** The order stays "most recently active first" (Task #33), and the status chips filter before paging. Nothing else in a task row changes.
- **Quiet when not needed.** With 10 or fewer tasks in the current filter there is no pager at all, so most projects look exactly as today.
- **Existing parts only.** Slicing uses `LyraBoard.paginate(list, page, size)`, which the chat sidebar already uses. The page buttons are the status chips' `.filter` look, the current page is the pressed chip, and the phone picker is the board's own select. No new palette.
- **Not the sidebar pager.** The chat sidebar's compact `pager()` ("‹ 1/N ›", `.pager`, `.pager-btn`) stays as it is. The Project page is a main view with up to 11 pages today, so it gets numbered pages and a picker for direct jumps. Its classes all start with `task-pager` so the two never share a selector.

## 2. Behaviour

- **Page size:** 10, fixed.
- **Page count:** `ceil(n / 10)`, where `n` is the number of tasks the current status chip shows.
- **Which page:** `S.view.taskPage = {project, filter, page}`, saved with the view.
  - The page applies only while the same project and status chip are open. Opening another project or choosing another chip starts at page 1.
  - A board refresh keeps the page. If fewer pages remain (tasks were cancelled or changed status), the last page shows.
  - Because the order is by activity, a refresh can move a task onto another page. That's expected.
- **Changing page:**
  - re-render the list;
  - if the row of status chips is above the visible top of its scroll area, scroll it to the top (instantly, no smooth scroll), so the new page is read from its first task; otherwise leave the scroll alone;
  - focus stays on the control that was pressed. If that control is now disabled (Previous on page 1, Next on the last page), focus moves to the current page's number, or to the picker on narrow widths.
- **Scroll keys:** `renderProjects()`'s passive signature includes the page, so a page change always re-renders. The detail pane's `viewKey` does **not** include it: resetting `scrollTop` to 0 would jump to the project header, not the list.
- **Jump to a task** (`jumpToTask`: "Task #12" links, task history, favourites, work links): after it clears a status chip that hides the task, it sets the page that holds the task (`floor(index / 10) + 1`, as the sidebar already does for `S.teamPage`), then scrolls and pulses as today. Compute the list once in a shared helper (`projectTaskList(p, filter)`), used by both `projectDetail()` and `jumpToTask()`, so they can't disagree.
- **New task:** after Create, the list shows page 1, where the new task is first.
- **Focus after a refresh:** if focus was in a task row that is no longer on this page, `projectsFocusRestore()` moves it to the pager's current page number (or the picker), never to the page body.
- **Guests:** the same pager, over the tasks shared with them.

## 3. Anatomy

```
11–20 of 101 tasks              [‹ Previous] [1] (2) [3] [4] [5] … [11] [Next ›]      desktop
11–20 of 101 tasks
[‹] [ Page 2 of 11                    ▾ ] [›]                                          narrow
```

- **Container:** `nav.task-pager` (`aria-label` "Task pages") after `.tasks`, inside `projectDetail()`. It's a size container (`container-type: inline-size`), with `margin-top: .75rem` and `padding-bottom: .5rem`.
- **Row:** `.task-pager-row`, a wrapping flex row, `justify-content: space-between`, gap `.5rem .75rem`.
- **Range:** `p.task-pager-range`, 0.8rem, `--muted`, tabular figures: "11–20 of 101 tasks". With a status chip on, the total is that chip's count ("1–10 of 17 tasks"). A page holding one task reads "101 of 101 tasks".
- **Controls:** `.task-pager-controls`, a flex row with a 0.3rem gap, holding Previous, the numbers (or the picker), and Next. Every button is a `.filter` chip.
  - **Previous / Next:** `.task-pager-step` (`.is-next`), the `back` or `chevron` icon at 16 px with the words "Previous" and "Next" (`.task-pager-step-text`). Accessible names "Previous page" and "Next page". Disabled at the ends (`disabled`, opacity 0.45).
  - **Numbers:** `.task-pager-num`, at least 30 px wide, tabular figures, `aria-label` "Page 3". The current page has `aria-current="page"` and the pressed chip's look (`--selected` background, `--line-strong` border, weight 600).
  - **Gaps:** `.task-pager-gap`, a muted "…" (`aria-hidden`).
  - **Seven slots** when there are more than seven pages, so the bar never changes width while paging: `1 2 3 4 5 … 11` (page 1 to 4), `1 … 5 6 7 … 11` (in the middle), `1 … 7 8 9 10 11` (last four). Seven pages or fewer: every number.
- **Narrow** (the pager's own width at most 520 px: phones and narrow panes):
  - the numbers are hidden, and a picker (`.task-pager-pick`, a `select` enhanced by `select.js`, native on touch) fills the space between Previous and Next. Its options read "Page 3 of 11", and its accessible name is "Page";
  - Previous and Next become 44 px icon buttons (their words stay for screen readers);
  - the range sits on its own line above.
- **Touch:** on coarse pointers and below 960 px, every pager control is 44 px tall and the numbers are at least 44 px wide.
- **Screen readers:** one static `span#task-page-status.sr-only` (`role="status"`, `aria-live="polite"`) in `index.html`, outside the re-rendered pane, says "Page 3 of 11, tasks 21 to 30" after a page change. The pager itself re-renders, so a live region inside it wouldn't be heard.
- **Build:** `h()` and `textContent` only, no `innerHTML`, no style attributes. The CSS is the prototype's block in §7.

## 4. Keyboard (arrows, no Tab)

- **Tab never moves focus** (the board's owner rule).
- **Inside the pager:** Left and Right move between its live controls in visual order (Previous, the numbers or the picker, Next), skipping disabled controls and the gaps, with no wrap. Enter or Space activates. The picker keeps `select.js`'s own keys (Enter, Space or Alt+Down opens; committing changes the page and keeps focus on the picker).
- **Existing gap, not in this task:** the Projects pane has no arrow route into its task rows today, so the pager is reached by pointer or by focus already in it (after a jump or a page change). Flagged for the PM as a follow-up, like Task #100 was for the task dialog.

## 5. Copy

| Where | Text |
| --- | --- |
| Range | 11–20 of 101 tasks / 101 of 101 tasks |
| Buttons | Previous / Next (names: Previous page / Next page) |
| Numbers | 1, 2, 3 (names: Page 1, Page 2, Page 3) |
| Picker | Page 2 of 11 (name: Page) |
| Region | Task pages |
| Status (screen readers) | Page 3 of 11, tasks 21 to 30 |

## 6. Tests (for the build)

- **Helpers in `board.js`, unit-tested in `test_engine.js`:**
  - slicing reuses `paginate(list, page, 10)`, which already clamps the page to 1..pages; add a case for 101 items and page 12;
  - new `pagerSlots(page, pages)` returns the numbers with `0` for a gap, covering 1, 7, 8 and 11 pages and every edge (pages 1, 4, 5, 7, 8, 11 of 11).
- **Targeted E2E in `qa/probe.js`** (seed a project with at least 25 tasks):
  - 10 tasks or fewer: no `.task-pager`;
  - page 2 shows rows 11 to 20 and "11–20 of N tasks"; Previous is disabled on page 1 and Next on the last page;
  - choosing a status chip returns to page 1;
  - `jumpToTask` to a task on page 3 lands on page 3 and pulses that row;
  - a refresh that removes tasks clamps to the new last page;
  - Next keeps focus on Next; on the last page focus moves to the current number;
  - Left and Right move inside the pager, and Tab doesn't move focus;
  - at 390 and 360: the picker shows, no horizontal overflow, every pager control at least 44 px.

## 7. Prototype CSS

```css
.task-pager { container-type: inline-size; margin-top: .75rem; padding-bottom: .5rem; }
.task-pager-row { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: .5rem .75rem; }
.task-pager-range { margin: 0; font-size: .8rem; color: var(--muted); font-variant-numeric: tabular-nums; }
.task-pager-controls, .task-pager-pages { display: flex; align-items: center; gap: .3rem; }
.task-pager .filter { display: inline-flex; align-items: center; justify-content: center; gap: .2rem; }
.task-pager-num { min-width: 30px; padding: .15rem .45rem; font-variant-numeric: tabular-nums; }
.task-pager-num[aria-current="page"] { background: var(--selected); color: var(--text); border-color: var(--line-strong); font-weight: 600; }
.task-pager-step { padding: .15rem .6rem .15rem .45rem; }
.task-pager-step.is-next { padding: .15rem .45rem .15rem .6rem; }
.task-pager-step:disabled { opacity: .45; cursor: default; }
.task-pager-gap { min-width: 1.1rem; text-align: center; color: var(--muted); }
.task-pager-pick { display: none; }
@container (max-width: 520px) {
  .task-pager-pages { display: none; }
  .task-pager-pick { display: block; flex: 1; min-width: 0; }
  .task-pager-pick select, .task-pager-pick .lyra-select { width: 100%; }
  .task-pager-controls { width: 100%; }
  .task-pager-step-text { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
  .task-pager-step, .task-pager-step.is-next { padding: 0; width: 44px; flex: none; }
}
@media (pointer: coarse), (max-width: 959px) {
  .task-pager .filter, .task-pager select { min-height: 44px; }
  .task-pager-num { min-width: 44px; }
}
```

## 8. Mock-ups (`project-pagination/`)

Every capture has no horizontal overflow and no console errors.

| File | What it shows |
| --- | --- |
| `pg-1440-light.png` | Page 2 of 11, the full Projects area |
| `pg-1440-dark.png` | Page 6 of 11: gaps on both sides |
| `pg-1440-light-pager@2x.png`, `pg-1440-dark-pager@2x.png` | The pager up close |
| `pg-1440-light-focus@2x.png` | Keyboard focus on Next |
| `pg-1440-light-last-pager@2x.png` | Last page: "101 of 101 tasks", Next disabled |
| `pg-1440-light-single.png` | The Blocked chip (9 tasks): no pager |
| `pg-390-light.png`, `pg-390-dark.png`, `pg-360-light.png` | Phone: range above, icon buttons and the page picker, 44 px targets |

## 9. Considered and not chosen

- **A second pager above the list:** more chrome for a list of at most 10 rows. The scroll-to-chips rule covers reading a new page from the top.
- **"Show more" or endless scrolling:** the Owner asked for pages, and `jumpToTask` needs a stable place for every task.

## 10. Acceptance

- At most 10 task rows show. The order and the status chips work as before, and paging applies after the chip.
- No pager at 10 tasks or fewer in the current chip.
- The range, numbers, gaps, disabled ends and narrow picker match §3, in light and dark, at 1440, 390 and 360, with no horizontal overflow.
- Changing the chip or the project starts at page 1; a refresh keeps the page or clamps it; `jumpToTask` and New task land on the right page.
- Focus follows §2 and §4; Tab never moves focus; touch targets are 44 px.
- No `innerHTML`, no style attributes, no console or CSP errors.
