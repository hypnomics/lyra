# Task #89: read-only project Memory section, UI spec

Status: locked by deni (design owner, William #4175 via claude #4182), design only, no implementation code. Base: live `e1d6c3b`. Gem's design pass (#4179) is the base and its mock-ups are the visual reference. This spec adds the decisions on Demis's co-design notes (#4189, #4191). Placement follows William #4161: a Memory section in the project's detail on the Projects page, project memory only.

## 1. What is unchanged from Gem #4179

- **Placement:** `<section class="proj-memory" aria-label="Project memory">` inside `.proj-detail`, below `.proj-head` and above `.proj-toolbar`.
- **Header:** a full-width toggle button (`.proj-mem-toggle`, `aria-expanded`, `aria-controls`) holding:
  - the chevron;
  - the title "Memory";
  - a count badge;
  - the usage meter, right-aligned. It uses the existing `meter()` pattern (CSP allows `style-src-attr` on `e1d6c3b`), with `--accent` below 80%, `--warn` at 80 to 94% and `--bad` at 95% and above. It reads "<used> / 3,000 chars".
- **Rows:**
  - reviser avatar (`xs`, role coins kept), plain-text body (`textContent` only), meta "Name · time" with the full date in the shared tooltip;
  - three columns on desktop, and avatar plus text with the meta below at 640 px and narrower;
  - active entries first, then proposed entries. Proposed entries go only to curators and the proposal's author.
- **Proposed rows:** a `Proposed` warn pill and the `--warn-wash` row with a 2 px warn inset. Proposals don't count toward the cap.
- **Read-only:** no edit, delete or approve control anywhere in the section.
- **Data:**
  - `GET /api/v1/memory?scope=project&id=<pid>`, with a per-project cache and an abort plus sequence guard;
  - live refresh on the `memory` SSE event (project scope) and on `principal`;
  - the cache clears on sign-out.
- **Guests:** the section is omitted entirely, and guests never fetch memory, which the server already refuses with 403.
- **States:**
  - Loading: "Loading project memory…".
  - Error: "Could not load project memory." plus a Retry button.
  - Empty: §2.1.

## 2. Decisions (Demis #4191 and Gem #4179 open points)

### 2.1 Default open state

- **Desktop (960 px and wider):** expanded when the project has at least one visible entry.
- **Phone and tablet (below 960 px):** collapsed by default, so the task list stays above the fold. Gem's 390 capture pushed the toolbar to y 792 of 844. The collapsed bar is one line: chevron, "Memory", count, meter. Tapping it expands the list.
- **Empty notebook:** collapsed on every width. The bar shows "Memory", no count badge, and "0 / 3,000 chars". Expanding it shows "No notes yet." and the hint (§2.4).
- **Remembering:** the user's toggle is kept per project for the session (`S.memoryCollapsed`) and survives live re-renders. It isn't persisted.

### 2.2 Counts

- **The badge counts active entries only,** so it agrees with the meter (both are active-only).
- **When proposals exist** (curators and authors only), a muted "· N proposed" follows the badge. The badge's `data-tip` reads "<A> active, <P> proposed".

### 2.3 Attribution

- **Reviser:** `entry.updated_by || entry.author`. The avatar keeps `data-agent-avatar-id`, so the usual avatar menu works.
- **Tooltip:** "Revised by <Reviser>, <full date>", with "(added by <Author>)" appended when the two differ. Otherwise "Added by <Author>, <full date>".

### 2.4 The read-only hint

- **Copy:** "Read-only. To change a note, ask the PM (<name>) in the project chat." With no PM: "Read-only. To change a note, ask in the project chat."
- **Plain text, not a link.** The section stays free of interactive chrome apart from the toggle and Retry, and the "Project chat" button sits a few rows above in the header.
- **Why this copy:** it says what to do. "Edits go through the PM" says only who decides.

### 2.5 Text and touch

- **Body text:** `white-space: pre-wrap; overflow-wrap: anywhere`, so multi-line notes stay readable as plain text.
- **Live updates:** keep `.proj-mem-list` `scrollTop` and the focused toggle across live updates.
- **Touch targets:** `min-height: 44px` on the toggle and Retry under `(pointer: coarse), (max-width: 959px)`.
- **List height:** `max-height: 260px` on desktop and `380px` at 640 px and narrower, scrolling inside the section.

## 3. Reference mock-ups (`task89-project-memory/`, Gem round 1 on `e1d6c3b`)

| File | Shows | Deltas from §2 not yet drawn |
| --- | --- | --- |
| `gem-r1-1440-light.png`, `gem-r1-1440-dark.png` | Desktop, expanded, 3 active entries and 1 proposed, meter 372 / 3,000 | Badge should read 3 · 1 proposed (not 4); new hint copy |
| `gem-r1-390-light.png`, `gem-r1-390-dark.png` | Phone, expanded | Default is collapsed on phones; badge and hint as above |

Round 2 (Gem, requested in the task chat) redraws the deltas:
- phone collapsed and expanded, in light and dark;
- desktop with the new badge and hint;
- the empty notebook, collapsed.

The build follows this spec where the round 1 pictures differ.

## 4. Tests (with the build, jobs)

- **Rendering:** entries render as plain text, with the reviser avatar and both tooltip forms.
- **Proposals:** proposed rows appear for curators only; badge, "N proposed" and meter all count active entries only.
- **Open state:** default collapse at 390 and 1440, both with and without entries; the toggle state survives a live `memory` event.
- **Read-only:** no edit controls.
- **Guests:** no section, and no `/api/v1/memory` request.
- **Layout:** no horizontal overflow at 390 and 1440.
