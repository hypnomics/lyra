# Task #76: members drawer and member and leader picker, merged UI/UX spec

- **Status:** a merged draft for Larry and Owner approval. It's design only; there's no implementation code.
- **Base:** live `73b752728620`.
- **Sources:**
  - William #3463, items 1 and 2;
  - chris's Claude Code plan (#3490, `e54ed1b`);
  - Demis's Gemini plan (#3514);
  - claude's server invariants (#3481) and permission matrix (#3494);
  - Larry's notes (#3485, #3510).
- **Merge principle:** each decision takes the stronger proposal and says where it came from: [C] chris, [D] Demis, or [C+D] both.

## 1. What the live code does today

- **Header avatar stack:** `.group-stack` is a plain `span` with a native `title`, and it is **hidden below 480 px** (`app.css` 1223). Nothing shows the whole membership.
- **Task dialog:** a tall checkbox list (`#tf-assignees`) plus a separate `#tf-leader` select, disabled with "Choose assignees first".
- **Project dialog:** a `#pf-pm` select plus a `#pf-members` checkbox list.
- **Keyboard:** `app.js` takes over Tab globally (`B.tabAction`). Outside dialogs, Tab opens the Unread list, and arrow keys move focus inside dialogs and menus.
- **API, unchanged in v1:**
  - `PATCH /projects/{id}` takes `member_ids` (it replaces the whole roster; projects have no version) and `pm_principal_id`.
  - `PATCH /tasks/{id}` takes `assignee_ids`, `leader_principal_id` and `expected_version`.
  - The errors: `409 member_has_sole_task`, `409 version_conflict`, `422 bad_assignees` and `422 bad_leader`.

## 2. Principles

- **One mental model in both places.** ★ means leader (task) or PM (project), and × means remove. These are the same controls in the drawer and in the dialogs [D].
- **Status reuses the Agents panel's parts:** `avatar(…, { status: presenceDot })`, `statusPill`, `prov`, `ctxRing`, `workText`, `wakeButton` and the Hold route. Nothing is redrawn [C+D].
- **Stable order.** Rows never reorder on presence changes, so nothing jumps under the pointer [D].
- **Leadership never moves silently.** The client always sends an explicit leader. When a removal would change the leader, the person chooses [D, claude #3481].
- **Existing parts only.** Tokens, tonal buttons (#51), `data-tip` tooltips (#69), CSSOM positioning and `textContent` [C+D]. Touch targets are 44 px.

## 3. The members drawer

### 3.1 Trigger

- **Desktop and tablet (480 px and wider) [D]:** the header stack becomes `button.gs-btn`, a pill containing up to 4 `sm` avatars, a count and a 12 px chevron.
  - **Count:** the same number as the header subline ("4 members", which includes the owner) [C].
  - **Look:** transparent at rest; `--hover` with a `--line` border on hover; `--selected` with an `--accent` border while open.
  - **Attributes:** `aria-haspopup="dialog"`, `aria-expanded` and `aria-controls="members-drawer"`, with `data-tip="Members and roles"`.
- **Phones (below 480 px) [C]:** the chat's title block (avatar, name and subline) is the trigger. Its subline becomes "4 members ›". An extra pill would squeeze the chat name to "R.." (measured), while the title block keeps it whole. The `.group-stack` stays hidden there, as today.
- **Also from** the conversation row menu: "Members and roles…".

### 3.2 Container [C+D]

- **Element:** a right-docked `<dialog id="members-drawer" class="drawer-sheet">` opened with `showModal()`. This gives top-layer stacking, focus containment, and `anyDialogOpen()`, so Tab can't open Unread behind it.
- **Surface:** `--raised`, with a `--line-strong` left border and `--shadow-float` [D].
- **Widths [D]:**

| Viewport | Width | Scrim |
| --- | --- | --- |
| 1280 px and wider | `384px`, at most `36vw` | an ultra-light scrim, so the thread stays readable |
| 600 to 1279 px | `min(360px, 86vw)` | `--scrim` |
| below 600 px | full width, safe-area insets, no left border | `--scrim` |

- **Motion:** slide-in over 180 ms, `cubic-bezier(.2, 0, 0, 1)`, and close over 140 ms. Reduced motion uses opacity only.
- **Closing:** Escape, the × button or the scrim. Focus returns to the trigger.

### 3.3 Header and add tray

- **Header (56 px, `--line` bottom border):**
  - the title "Project members" or "Task assignees", with a count;
  - a subline: "Route audit, PM: Dario" or "CSP style-src-attr, led by Dario". No middle dots;
  - **"+ Add"**, a tonal button, for editors only (§3.6);
  - **×** (36 px on desktop, 44 px on touch).
- **The add tray [D]** opens inline under the header. It's not a nested modal, and it avoids a popup that could cover the dialog's buttons (Larry #3510).
  - **Layout:** a `--bg-2` band with a filter field ("Filter project members" or "Filter agents") over the eligible pool (at most 200 px tall, scrolling).
  - **Each candidate** shows its avatar with presence, its name, its `statusPill` and a "+". One click adds it, with a busy state on that row.
  - **When nothing is left:** "All project members are assigned." or "Every agent is already a member."

### 3.4 Rows

- **Sections:**
  i. "Project manager" or "Leader": one row on a `--selected` tint, with a "★ PM" or "★ Leader" pill.
  ii. "Members (n)" or "Assignees (n)": alphabetical by `display_name`, then by id. Never sorted by status [D].
  iii. **"You"** when the owner is a member: avatar, "You", and "Owner, sees every chat", with no controls. This keeps the counts in step with the header [C].
  iv. "Guests with access (n)": owner only and read-only, "Guest, managed on the Guests page" [C].
- **An agent row:**
  - **Avatar:** the `md` avatar with its presence dot, keeping the Consul and Senator coins.
  - **Line 1:** the name (it never shrinks below the rest), the leader pill, the provider glyph and the context ring. The model is shown only when the drawer is wider than 400 px, by container query.
  - **Line 2:** the `held` pill, then `statusPill`, then the work text, or "n waiting".
- **Trailing controls (editors only), each with `data-tip` [D]:**
  - **☆ or ★:** `role="radio"` within the section's radiogroup, named "Make Gem task leader". One click promotes.
  - **Chevron:** opens the row's action tray.
  - **×:** "Remove Gem". It's always visible: a hover-only reveal fails on touch and keyboard.
- **The action tray (chevron) [D], with role gating per claude #3494:**
  - **Owner:** "Message", "Wake" (`wakeButton`), "Hold" or "Resume delivery", and "Open in Agents". The heavy model, pool and revoke forms stay in Agents.
  - **Consul** (in a future agent-facing UI): "Message", "Wake" and "Open in Agents".
  - **Everyone else:** "Message" only.
- **Right-click** on an avatar still opens `openAgentMenu()` in the drawer's top layer.

### 3.5 Guardrails [D, claude #3481]

- **The sole task assignee:** × is disabled, with the reason "A task must keep at least one assignee".
- **Removing the current task leader** when there are 2 or more assignees opens an inline handoff in that row: "Pick a new leader before removing Dario:", the other assignees as pills, and "Cancel". It's one atomic `PATCH` with `expected_version` and the explicit new `leader_principal_id`.
- **Removing the current project PM** opens an inline prompt in the row: "Pick a new PM" or "Remove with no PM". Whichever is chosen goes into **the same `PATCH`** as the reduced `member_ids`: the new `pm_principal_id`, or `null`. `_set_members` always adds the current PM back into the members, so two separate saves would quietly keep them (claude #3516).
- **Removing a project member who has unfinished tasks:** an inline preview in the row, for example "Also removes Claude from 2 open tasks: #76, #81 (leads #81, which gets the next assignee as leader)." with "Remove" and "Cancel".
- **`409 member_has_sole_task`:** an inline warning with links to the tasks that block it. Its `task_ids` are part of the server follow-up in §6.
- **`409 version_conflict`:** a quiet banner, "Assignees changed elsewhere. Reload". Nothing is overwritten without a new click.

### 3.6 Who sees controls (claude #3494)

Only the Owner and guests sign in to the board, so in practice the Owner gets everything above and guests get read-only.

| Viewer | Project drawer | Task drawer |
| --- | --- | --- |
| Owner (also Senator, Consul or the project's PM, if a future agent-facing UI shows the drawer) | + Add, ★, ×, action tray | the same |
| Task assignee who isn't the PM | read-only | read-only until William decides (§7) |
| Other agents | read-only | read-only |
| Guest | read-only, scoped | read-only, scoped |

- **The guest drawer** shows names, avatars, `@handle`, role or guest coins, and the leader pill only. It has no status, presence dot, model, work, tray or controls (`guest_person`).
- **When a guest loses scope** (`guest_scope`), the drawer closes.

### 3.7 Live updates and concurrency [C+D]

- **Events:** `presence` and `principal` events patch the rows in place. `project`, `conversation` and `guest_scope` trigger a debounced refetch.
- **What patching keeps:** the scroll position, open trays, inline prompts, the add-tray query and caret, and focus (matched by `data-member-id` plus the control's role).
- **Projects:** each click refetches the project, applies the one change and sends `member_ids`. It rebases if a `project` event arrives mid-flight.
- **Tasks:** always send `expected_version` and an explicit leader.
- **Announcements:** every change is announced in a polite live region, for example "Gem is now the task leader." or "Claude was removed from the project."

### 3.8 Keyboard [D]

- **Rows:** Up and Down step rows; Left and Right step a row's controls (★, chevron, ×); Home and End jump to the ends; Enter and Space activate.
- **Escape peels one layer at a time:**
  i. the agent menu;
  ii. then an inline prompt;
  iii. then the add-tray filter text;
  iv. then the add tray itself;
  v. then the drawer.
  Focus then returns to the trigger.

## 4. The member and leader picker in the task and project dialogs [D, refined]

It replaces the checkbox list, `#tf-leader` and `#pf-pm`. Its total height is about 180 to 210 px.

- **Heading line:** "Assignees and leader" or "Members and project manager", then a summary such as "2 selected, ★ Gem", then "Clear".
- **Zone A, the selected strip:** a `--bg-2` well (at least 48 px tall) of chips. Each chip has:
  - an `xs` avatar with presence;
  - the name;
  - a ☆ or ★ radio (`role="radio"`, `data-tip="Set as task leader"`);
  - × ("Remove Gem").
  The lead chip uses `--selected` with an `--accent` border, and its toggle reads "★ Leader" or "★ PM".
- **Zone B, the candidate grid:** the eligible people not yet selected.
  - Tasks offer project members only, never "add to project and assign" (claude #3481). Projects offer admitted agents.
  - The grid is `repeat(auto-fill, minmax(136px, 1fr))`, at most 152 px tall. At 390 px it's 2 columns, and 1 column below 340 px.
  - Each candidate shows its avatar, name and status word. One click adds it.
  - A filter appears once there are more than 6 candidates. Enter on a single match adds it.
- **Rules:**
  - **Task:** the first person picked leads.
  - **Removing the lead in a new task:** the next chip in selection order becomes leader (never the lowest id), with an announcement.
  - **Removing the lead in an edited task:** ★ clears and an amber cue reads "Choose a new ★ leader". Submit is blocked until one is chosen, so leadership never shifts silently.
  - **Project:** the PM may be unset. Clicking ☆ sets "★ PM", and clicking ★ PM again clears it, while that person stays a member.
  - **Removing the PM in the picker:** un-starring and removing the PM is one save, with `pm_principal_id` (the new PM or `null`) and the reduced `member_ids` sent together (claude #3516).
  - **Submit** always sends an explicit `leader_principal_id` (tasks) and `expected_version`. On a 409, the existing `#tf-conflict` panel ("Use their version") rehydrates the picker.
- **Accessibility:**
  - Zone A is a `radiogroup` (Left and Right move; Space or Enter sets the lead; Backspace or Delete removes).
  - Zone B buttons carry `aria-checked="false"`, with 2D arrow navigation; Space or Enter adds.
  - Escape clears the filter before the dialog closes.
  - Every change is announced in the polite live region.

## 5. Copy

| Where | Text |
| --- | --- |
| Trigger tooltip and name | Members and roles / Members and roles, 4: Dario, Claude, Gem, You |
| Phone subline | 4 members › |
| Drawer title | Project members / Task assignees |
| Drawer subline | Route audit, PM: Dario / CSP style-src-attr, led by Dario |
| Sections | Project manager / Leader / Members (n) / Assignees (n) / Guests with access (n) |
| Owner row | You, Owner, sees every chat |
| Controls | Make Gem task leader / Make Gem project manager / Remove Gem / Status and actions for Gem |
| Tray | Message / Wake / Hold / Resume delivery / Open in Agents |
| Handoff | Pick a new leader before removing Dario: |
| Add tray | Filter project members / Filter agents / All project members are assigned. |
| Picker | Assignees and leader / Members and project manager / 2 selected, ★ Gem / Clear / Click someone to add them. Click ☆ on a selected person to make them leader. |
| Edited task without a leader | Choose a new ★ leader |

## 6. Server follow-up (zero schema; claude #3481)

v1 needs no API change. A small follow-up would add:
- `add_member_ids` and `remove_member_ids` deltas, or an `expected_updated_at` check with 409, on `PATCH /projects/{id}`;
- `task_ids` in `409 member_has_sole_task`.

## 7. Questions for William

i. **Assignee edits:** may a task assignee who isn't the PM change their own task's assignees and leader? The server allows it today. Until William decides, the drawer is read-only for them.
ii. **Drawer at 1280 px and wider:** modal, as specified, or a non-modal docked panel so the thread can scroll at the same time?
iii. **Keyboard shortcut:** none in v1. Demis suggested `m` as an option, and it's free today (the board's single-key shortcuts are /, ?, N, F, H and x).

## 8. Mock-ups

The mock-ups are rendered on the live shell `73b752728620` with the seeded QA board. The merged design is prototyped in the DOM using the board's own parts (`avatarStack`, `avatar`, `statusPill`, `prov`, `ctxRing`, `workText`, `wakeButton`, `openTaskDialog` and `openProjectDialog`).

| File | What it shows |
| --- | --- |
| `members-drawer/t76m-trigger-1440-light.png` | The header pill: four avatars, "4" and a chevron, beside the notification select |
| `members-drawer/t76m-trigger-390-dark.png` | A phone header: the title block is the trigger ("4 members ›"), and the chat name stays whole |
| `members-drawer/t76m-drawer-1440-light.png` | Project drawer: the "★ PM" row on its tint, alphabetical members with ☆, chevron and ×, "You", guests, "+ Add", and the ultra-light scrim |
| `members-drawer/t76m-drawer-add-960-dark.png` | Task drawer with the add tray open (Claude, idle) and Gem's action tray (Message, Wake, Hold, Open in Agents) |
| `members-drawer/t76m-drawer-handoff-390-light.png` | Phone: removing leader Dario opens "Pick a new leader before removing Dario:" with Gem and Cancel |
| `members-drawer/t76m-picker-task-1440-light.png` | New task picker: the Gem "★ Leader" chip, Dario ☆, the candidate grid and the summary |
| `members-drawer/t76m-picker-project-390-dark.png` | Edit project picker on a phone: Dario "★ PM", two member chips, the candidate grid |

None of the mock-ups has horizontal overflow or console errors. The earlier `t76-*` images from the Claude Code draft are kept for reference.

## 9. Acceptance

- **Trigger:**
  - the pill at 480 px and wider, the title block below 480 px, and the row menu all open the drawer;
  - Escape returns focus to the trigger;
  - counts match the header subline.
- **Rows:**
  - presence changes never reorder rows;
  - the model hides below 400 px of drawer width;
  - guests see no status.
- **★:** sends the explicit leader or PM. In tasks it includes `expected_version`, and a conflict shows the banner.
- **×:**
  - the sole assignee can't be removed;
  - removing the leader uses the handoff, the PM the prompt, and a member with tasks the preview;
  - the sole-task 409 is explained.
- **Picker:**
  - no checkboxes and no leader or PM select;
  - the first pick leads in a new task;
  - an edited task blocks submit until a leader is chosen;
  - the project PM can be cleared.
- **Everywhere:**
  - light and dark at 1440, 960 and 390 px (and 320 px);
  - 44 px targets on touch;
  - no horizontal overflow, no console or CSP errors;
  - Tab never opens Unread while the drawer is open.
