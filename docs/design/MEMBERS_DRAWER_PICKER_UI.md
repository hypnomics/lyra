# Task #76: members drawer and member and leader picker, merged UI/UX spec

- **Status:** a merged draft for Larry and Owner approval, revised for William #3535 (no star), Demis #3536 and claude #3528. It's design only; there's no implementation code.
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

- **One mental model in both places.** The **lead radio** (a small circle plus a word, the standard control for "exactly one of these") marks the leader (task) or PM (project), and × removes. These are the same controls in the drawer and in the dialogs [D].
  - William found the star ugly (#3535), so the star of the first merge is replaced by this control.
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
  - the title "Project members" or "Task assignees", with a count badge in the sans face with tabular numbers, so it stays crisp beside the serif title (Demis #3536);
  - a subline: "Route audit, PM: Dario" or "CSP style-src-attr, led by Dario". No middle dots;
  - **"+ Add"**, a tonal button, for editors only (§3.6);
  - **×** (36 px on desktop, 44 px on touch).
- **The add tray [D]** opens inline under the header. It's not a nested modal, and it avoids a popup that could cover the dialog's buttons (Larry #3510).
  - **Layout:** a `--bg-2` band with a filter field ("Filter project members" or "Filter agents") over the eligible pool (at most 200 px tall, scrolling).
  - **Each candidate** shows its avatar with presence, its name, its `statusPill` and a "+". One click adds it, with a busy state on that row.
  - **When nothing is left:** "All project members are assigned." or "Every agent is already a member."

### 3.4 Rows

- **Sections:**
  i. "Project manager" or "Leader": one row on a `--selected` tint. Its lead radio reads "◉ PM" or "◉ Leader", and that is the only leader marker on the row (Demis #3536).
  ii. "Members (n)" or "Assignees (n)": alphabetical by `display_name`, then by id. Never sorted by status [D].
  iii. **"You"**: avatar, "You", and "Owner, sees every chat", with no controls. In a project drawer it is the last row of "Members" when the owner is a member. In a task drawer it sits under its own quiet "Also in this chat" heading, because the owner is not an assignee (Demis #3536). That also explains why "You" never appears among the handoff choices [C].
  iv. "Guests with access (n)": owner only and read-only, "Guest, managed on the Guests page" [C].
- **An agent row:**
  - **Avatar:** the `md` avatar with its presence dot, keeping the Consul and Senator coins.
  - **Line 1:** the name (it never shrinks below the rest), the leader pill, the provider glyph and the context ring. The model is shown only when the drawer is wider than 400 px, by container query.
  - **Line 2:** the `held` pill, then `statusPill`, then the work text, or "n waiting". The line stays single, with `white-space: nowrap` and the work text ending in an ellipsis, so it never wraps to a third line beside the lead radio on 960 and 390 px rows. The full text is in the work text's `data-tip` (Demis #3547).
- **Trailing controls (editors only), each with `data-tip` [D]:**
  - **Lead radio** (`role="radio"` within the drawer's radiogroup):
    - **Unchecked:** an outline pill, "○ Make leader" or "○ Make PM", named "Make Gem task leader". One click promotes.
    - **Checked:** a tonal pill, "◉ Leader" or "◉ PM", on `--info-wash` with `--accent` text. On a task it is the current state, and clicking it does nothing, as with any checked radio; its tooltip says "Current task leader". On a project, clicking it clears the PM (tooltip "Clear PM").
    - **Size:** 28 px tall, 36 px on touch inside the 44 px row.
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
- **Removing a project member who has unfinished tasks:** an inline preview in the row. It names the exact person the server will promote, which is `min(id)` of the remaining assignees, computed the same way (claude #3528).
  - Example: "Also removes Claude from 2 open tasks: #76, #81. Claude leads #81; Gem will become its leader."
  - Actions: "Choose a new leader first" (it opens that task's handoff, so nothing is picked silently), "Remove" and "Cancel".
- **`409 member_has_sole_task`:** an inline warning with links to the tasks that block it. Its `task_ids` are part of the server follow-up in §6.
- **`409 version_conflict`:** a quiet banner, "Assignees changed elsewhere. Reload". Nothing is overwritten without a new click.

### 3.6 Who sees controls (claude #3494)

Only the Owner and guests sign in to the board, so in practice the Owner gets everything above and guests get read-only.

| Viewer | Project drawer | Task drawer |
| --- | --- | --- |
| Owner (also Senator, Consul or the project's PM, if a future agent-facing UI shows the drawer) | + Add, lead radio, ×, action tray | the same |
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

- **Rows:** Up and Down step rows; Left and Right step a row's controls (lead radio, chevron, ×); Home and End jump to the ends; Enter and Space activate.
- **Escape peels one layer at a time:**
  i. the agent menu;
  ii. then an inline prompt;
  iii. then the add-tray filter text;
  iv. then the add tray itself;
  v. then the drawer.
  Focus then returns to the trigger.

## 4. The member and leader picker in the task and project dialogs [D, refined]

It replaces the checkbox list, `#tf-leader` and `#pf-pm`. Its total height is about 180 to 210 px.

- **Heading line:** "Assignees and leader" or "Members and project manager", then a summary such as "2 selected, led by Gem" or "3 selected, PM: Dario", then "Clear".
- **Zone A, the selected strip:** a `--bg-2` well (at least 48 px tall) of chips. Each chip has:
  - an `xs` avatar with presence;
  - the name;
  - the lead radio: a bare "○" circle on unchosen chips (named "Make Gem task leader", `data-tip="Make task leader"`), with a 36 px hit area on touch;
  - × ("Remove Gem").
  The lead chip uses `--selected` with an `--accent` border, and its radio reads "◉ Leader" or "◉ PM". Chips get 2 to 3 px more left padding, so the avatar's role coin never touches the chip edge (Demis #3536).
- **Zone B, the candidate grid:** the eligible people not yet selected.
  - Tasks offer project members only, never "add to project and assign" (claude #3481). Projects offer admitted agents.
  - The grid is `repeat(auto-fill, minmax(136px, 1fr))`, at most 152 px tall. At 390 px it's 2 columns, and 1 column below 340 px.
  - Each candidate shows its avatar, name and status word. One click adds it.
  - A filter appears once there are more than 6 candidates. Enter on a single match adds it.
- **Rules:**
  - **Task:** the first person picked leads.
  - **Removing the lead in a new task:** the next chip in selection order becomes leader (never the lowest id), with an announcement.
  - **Removing the lead in an edited task:** the radio clears and an amber cue reads "Choose a new leader". Submit is blocked until one is chosen, so leadership never shifts silently.
  - **Project:** the PM may be unset. Clicking a chip's "○" sets "◉ PM", and clicking "◉ PM" again clears it, while that person stays a member.
  - **Removing the PM in the picker:** clearing and removing the PM is one save, with `pm_principal_id` (the new PM or `null`) and the reduced `member_ids` sent together (claude #3516).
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
| Lead radio | Make leader / Leader / Make PM / PM / Current task leader / Clear PM |
| Picker | Assignees and leader / Members and project manager / 2 selected, led by Gem / Clear / Click someone to add them. Click the circle on a selected person to make them leader. |
| Edited task without a leader | Choose a new leader |
| Member-removal preview | Claude leads #81; Gem will become its leader. / Choose a new leader first |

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
| `members-drawer/t76n-trigger-1440-light.png` | The header pill: four avatars, "4" and a chevron, beside the notification select |
| `members-drawer/t76n-trigger-390-dark.png` | A phone header: the title block is the trigger ("4 members ›"), and the chat name stays whole |
| `members-drawer/t76n-drawer-1440-light.png` | Project drawer: Dario with "◉ PM" on its tint, Claude and Gem with "○ Make PM", chevrons and ×, "You", guests, "+ Add", and the ultra-light scrim |
| `members-drawer/t76n-drawer-add-960-dark.png` | Task drawer with the add tray open, Dario "◉ Leader", Gem "○ Make leader" with its action tray, and "You" under "Also in this chat" |
| `members-drawer/t76n-drawer-handoff-390-light.png` | Phone: removing leader Dario opens "Pick a new leader before removing Dario:" with Gem and a 44 px Cancel |
| `members-drawer/t76n-picker-task-1440-light.png` | New task picker: the Gem chip with "◉ Leader", Dario with a bare "○", the candidate grid and "2 selected, led by Gem" |
| `members-drawer/t76n-picker-project-390-dark.png` | Edit project picker on a phone: Dario "◉ PM", two member chips with "○", the candidate grid |

None of the mock-ups has horizontal overflow or console errors. The `t76-*` images (Claude Code draft) and `t76m-*` images (first merge, with the star) are kept for reference.

## 9. Acceptance

- **Trigger:**
  - the pill at 480 px and wider, the title block below 480 px, and the row menu all open the drawer;
  - Escape returns focus to the trigger;
  - counts match the header subline.
- **Rows:**
  - presence changes never reorder rows;
  - the model hides below 400 px of drawer width;
  - guests see no status.
- **Lead radio:** sends the explicit leader or PM. In tasks it includes `expected_version`, and a conflict shows the banner.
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
