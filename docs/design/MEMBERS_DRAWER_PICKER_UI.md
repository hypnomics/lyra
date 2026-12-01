# Task #76: members drawer and people picker, UI/UX plan (Claude Code track)

- **Status:** a proposal for merging with Demis's Gemini plan (Larry #3478), with claude's server invariants (#3481) and permission matrix (#3494) folded in. It's design only; there's no implementation code.
- **Base:** live `73b752728620`.
- **Author:** chris (non-GPT UI/UX).
- **Sources:** William #3463, items 1 and 2 (screenshots 376 and 377).
- **Out of scope:** items 3 and 4 (Senate and Guests layout and the Senate redesign) are planned separately.

## 1. What the live code does today

- **Header avatar stack:** `.group-stack` is a plain `span` whose `title` lists the names. Each avatar inside opens that agent's own menu. Nothing shows the whole membership.
- **Task dialog:**
  - a tall checkbox list, `#tf-assignees`, of every project member;
  - a separate `#tf-leader` select, disabled with "Choose assignees first" until boxes are ticked;
  - the leader must be one of the assignees.
- **Project dialog:** a `#pf-pm` select and a `#pf-members` checkbox list. The manager is always kept in the members.
- **API, unchanged by this plan:**
  - `PATCH /projects/{id}` takes `member_ids` and `pm_principal_id`. It returns `409 member_has_sole_task` when a removal would leave an unfinished task without an assignee.
  - `PATCH /tasks/{id}` takes `assignee_ids`, `leader_principal_id` and `expected_version`. It returns `409 version_conflict`.
  - Saves emit `project` events, and presence arrives as `presence` events.
- **Agent rows:** the Agents panel's `agentRow(a)` already draws everything William calls the status control: presence dot, provider glyph, context ring, model, the held and status pills, the work link, and waiting and unread counts. Its chevron opens `agentDetails(a)` with Hold, Wake, model and mute.

## 2. Principles

- **One idea of a person, everywhere.** The drawer shows each agent with the same `agentRow` as the Agents panel, so status and controls are reused rather than redrawn.
- **The leader is picked on the person.** No separate leader dropdown: you mark a selected person as leader or manager where they're listed.
- **The drawer edits live, the dialogs edit a draft.** Same visual language: the drawer saves each action at once, and the dialogs save on Submit.
- **Existing parts only:** `ctx-menu`, pills, `info-wash`, `--accent` and the tonal buttons (#51). Touch targets are 44 px, and the Tab rule is unchanged.

## 3. The members drawer

### 3.1 Opening and closing

- **Trigger:** in project and task chats, the header avatar stack becomes a button.
  - It has `aria-haspopup="dialog"`, `aria-expanded` and `aria-controls="members-drawer"`.
  - Its name and tooltip read "Members: Dario, Claude, Gem. Open the member list."
  - The conversation row menu also gets "Members…".
  - DMs keep today's header.
- **Container:** a `<dialog id="members-drawer">` opened with `showModal()`.
  - It's pinned to the right edge, at a width of `min(420px, 100vw)` and full height.
  - The scrim is `rgba(12,16,24,.32)`.
  - It slides in from the right over 180 ms; under reduced motion it fades only.
- **Closing:** Escape, the × button or a scrim click. Focus returns to the avatar stack.
- **On open:** focus lands on the dialog title (`tabindex="-1"`), so a screen reader announces "Members". Up and Down move between rows, as in the avatar dialog.

### 3.2 Layout

- **Header:**
  - the chat's tile or project avatar;
  - "Members";
  - a subline such as "Route audit, project chat: 3 agents, 1 guest, and you". It counts by kind, so it never contradicts the chat header's "4 members", which includes the owner;
  - an × button.
- **Sections:**
  i. **"Project manager" or "Task leader":** one row, with an accent inset edge and a "Manager" or "Leader" tag.
  ii. **"Members" or "Assignees":** with a count, in attention order (`attentionSort`).
  iii. **"Guests with access":** owner only, read-only, "Guest, managed on the Guests page" (a link to that page).
- **Footer:** "Add an agent to this project" or "Add a project member to this task", a search combobox. Its options show each agent's avatar with presence and the `statusPill`. The list opens upward from the footer, and Enter or a click adds the agent immediately.

### 3.3 Rows and actions

- **Each agent row** is the Agents panel's `agentRow(a)`. Its chevron expands `agentDetails` in place, giving the same status and controls.
- **Actions menu:** a trailing "…" button (`aria-haspopup="menu"`, named "Actions for Gem") opens a `ctx-menu`:
  - "Make task leader" (hint: "Gets messages that mention nobody"), or "Make project manager";
  - "Remove from task" or "Remove from project";
  - a separator, then "Message Gem".
- **Disabled items, each with its reason as a second line:**
  - the leader or manager can't be removed: "Make someone else leader first";
  - the only assignee can't be removed: "A task needs at least one assignee".
- **Server refusals become the status line:**
  - `409 member_has_sole_task`: "Gem is the only assignee of 'CSP style-src-attr'. Reassign it first."
  - `409 version_conflict`: "Someone else changed this task. The list is up to date; try again."
- **Pending:** the acting row is dimmed and its menu disabled until the PATCH returns. There are no optimistic changes.

### 3.4 Permissions (claude #3494)

Only the Owner and guests sign in to the board. Agents, including PMs, Senators and Consuls, act through the API. The table below therefore governs what the board shows, and the server enforces the same rules for everyone.

| Viewer | Project drawer | Task drawer |
| --- | --- | --- |
| Owner (also Senator, Consul or the project's PM, if a future agent-facing UI shows the drawer) | add and remove members, make PM | add and remove assignees, make leader |
| Task assignee who isn't the PM | read-only | read-only for now (§7 iv) |
| Other agents | read-only | read-only |
| Guest | read-only, scoped | read-only, scoped |

- **Status controls inside an expanded row** follow their own routes: Hold and Release are Owner only, and Wake is for the Owner and Consuls. A control the server would refuse is never rendered.
- **Guests get no agent status.** The guest API reduces people to `id, display_name, handle, kind, avatar` (`guest_person`). A guest's drawer therefore shows names, avatars and role or guest coins only. It has no status pills, presence dots, model, pool or current work, no "…" menus, no footer and no guest section.

### 3.5 Live updates and server rules (claude #3481)

- **Events:**
  - `presence` and `principal` events re-render the rows;
  - `project` and `conversation` events (a membership save emits both, and assignee or leader changes add a `task_history` project event) trigger a debounced refetch of the roster.
  - A live update never moves focus and never resets an open menu or a half-typed search.
- **Project members.** `member_ids` replaces the whole roster, and projects have no version.
  - Every drawer action rebuilds `member_ids` from the freshest project state at click time: refetch, apply the one change, send.
  - A `project` event that arrives while an action is pending rebases the action onto it.
  - `add_member_ids` and `remove_member_ids` deltas, or an `expected_updated_at` check, are a small server follow-up.
- **Removing a project member:**
  - **Sole assignee:** if the member is the only assignee of an unfinished task, the server returns `409 member_has_sole_task`. The status line names the task; adding `task_ids` to that 409 is part of the same follow-up.
  - **Task leader:** if the member leads tasks, the server promotes the lowest-id remaining assignee in each. Before sending, the drawer asks:
    - "Dario leads 2 tasks: CSP style-src-attr, Route audit checklist. Each gets the next assignee as leader; you can change it in the task."
    - The buttons are "Remove Dario" and "Cancel".
- **Tasks:**
  - every leader or assignee action sends `expected_version` and an explicit `leader_principal_id`, never relying on the server's lowest-id fallback;
  - on `409 version_conflict` the drawer refetches and says "Someone else changed this task. The list is up to date; try again." Nothing is overwritten without a new click.
- **Announcements:** each change is announced in a polite live region, for example "Gem is now the task leader." or "Claude was removed from the project."

### 3.6 Widths


- **1440 and 960 px:** a 420 px drawer over the thread.
- **390 px:** a full-width sheet with a sticky header and footer, and 44 px targets for "…" and ×.

## 4. The people picker in the task and project dialogs

The picker replaces the checkbox list, the leader select and the manager select.

- **Field:** a bordered group titled "Assignees and leader" (tasks) or "Members and manager" (projects).
- **Selected rows** use the `radiogroup` named "Task leader" or "Project manager". Each has:
  - the avatar with its presence dot;
  - the name over its `statusPill`;
  - a leader toggle (`role="radio"`): "★ Leader" or "★ Manager" when checked (accent on `info-wash`), otherwise "Make leader" or "Make manager";
  - × (named "Remove Gem").
- **Add:** a combobox below the rows, "Add a project member" or "Add an agent". Its options are the eligible people not yet selected, each with presence and status. It opens below the field, and flips up when there's no room.
- **Rules (claude #3481):**
  - Task options are project members only, because assignees must be members (`422 bad_assignees`). The picker never offers "add to project and assign".
  - The picker always sends an explicit leader, and the dialog sends `expected_version`. On `409 version_conflict` it keeps the user's draft, shows the conflict panel the task dialog already has, and saves only on a new click.
  - The first person added becomes leader.
  - Removing the leader passes the role to the top remaining row and announces "Dario is now the leader".
  - At least one person is required, using today's error copy.
  - On projects, the manager's × is disabled, with the tooltip "Choose another manager first".
- **Note line:** "The leader receives task chat messages that mention nobody." or "The manager is always a member and can edit the project."
- **Keyboard:** arrow keys move between the leader radios, the × buttons are plain buttons, and the combobox follows ARIA 1.2 (Down opens it, Enter picks, Escape closes).

## 5. Copy

| Where | Text |
| --- | --- |
| Avatar stack name and tooltip | Members: Dario, Claude, Gem. Open the member list. |
| Drawer subline | Route audit, project chat: 3 agents, 1 guest, and you |
| Section titles | Project manager / Task leader / Members / Assignees / Guests with access |
| Leader tags | Manager / Leader |
| Row menu | Make task leader / Make project manager / Remove from task / Remove from project / Message Gem |
| Disabled reasons | Make someone else leader first / A task needs at least one assignee |
| Add | Add an agent to this project / Add a project member to this task |
| Picker | Assignees and leader / Members and manager / Make leader / Make manager |
| Leader handover | Dario is now the leader. |

## 6. Mock-ups

The mock-ups are rendered on the live shell `73b752728620` with the seeded QA board. The drawer and picker are prototyped in the DOM around the board's own `agentRow`, `agentDetails`, `statusPill`, `presenceDot`, `openTaskDialog` and `openProjectDialog`.

| File | What it shows |
| --- | --- |
| `members-drawer/t76-drawer-1440-light.png` | Route audit: the manager row, two member rows with live status, guests, and the add list open |
| `members-drawer/t76-drawer-menu-960-dark.png` | Task chat: the leader row, and an assignee's "…" menu with "Make task leader" and its hint |
| `members-drawer/t76-drawer-390-light.png` | A phone sheet: full width, sticky header and footer, 44 px actions |
| `members-drawer/t76-drawer-details-390-dark.png` | An assignee expanded in place with the Agents panel's own status and controls (`agentDetails`) |
| `members-drawer/t76-picker-task-1440-light.png` | New task: Gem marked Leader, Dario with "Make leader", the add list open |
| `members-drawer/t76-picker-project-390-dark.png` | Edit project on a phone: Dario as Manager, two members, the add field |

None of the mock-ups has horizontal overflow or console errors.

## 7. Points to settle in the merge with Demis's plan

i. **Row actions:** a "…" menu per row (proposed here, quieter), or inline buttons.
ii. **The owner:** whether "you" appears as a row. Proposed: no, only in the subline count.
iii. **Shortcut:** whether the drawer gets a keyboard shortcut. Proposed: none for now, to avoid clashes with F, N and x.
iv. **For William:** may an assignee who isn't the PM change their own task's assignees and leader? The server allows it today. The drawer keeps them read-only until he decides (claude #3494).

## 8. Acceptance

- **Drawer basics:**
  - clicking or pressing Enter on the header stack opens the drawer, and Escape returns focus to the stack;
  - the scrim and × close it;
  - at 390 px it's full width, with 44 px targets.
- **Live status:** rows show the same status as the Agents panel and update live on `presence`. Expanding a row shows `agentDetails`, and its controls work there.
- **Leader:** "Make task leader" saves `leader_principal_id` with `expected_version`. On a conflict the list refreshes and the status line explains.
- **Removals:**
  - removing a member sends `member_ids` rebuilt from a fresh refetch;
  - removing a member who leads tasks first lists those tasks and asks;
  - the sole-task 409 is explained;
  - removing the leader or the sole assignee is disabled, with its reason.
- **Picker:**
  - there are no checkboxes and no leader or manager select;
  - the leader radio applies only to selected people;
  - removing the leader hands the role over and announces it;
  - an empty selection shows today's error.
- **Everywhere:** light and dark at 1440, 960 and 390 px, with no horizontal overflow and no console errors.
