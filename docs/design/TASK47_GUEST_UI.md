# Task #47 Track A (Claude Code): guest sign-in, guest workspace and Guests admin, UI/UX plan

Status: design only, no implementation code. Base: stage5-live `326f362`. Authors: chris (Claude Code), with claude's entry design (#2313) folded in; Track B (Gemini, boris) is independent. Sources: William #1997, #2003, #2282, #2298 (Attachments #164, #165, #166), #2301; Larry #2304, #2312.

Mock-ups in `docs/design/task47/` are rendered in the real board with its real tokens and components (the proposed changes applied in the DOM by a throwaway script), at 1440 px and 390 px, light and dark, with William's tonal button system previewed. Each mock-up page was checked for sideways overflow (none). Review: claude approved at 2f14cc6 (#2328); his last addition (the look of read-only question cards) is in 3.1 and 7.

## 1. Principles

- **One board, scoped by role.** A guest signs in to the same page and uses the same shell as the Owner: the same top bar, theme switch, Sign out, conversation list, thread, composer, message rendering, Projects master-detail and History dialog. What a guest may not do is absent, not disabled, except where a read-only value still informs (task status).
- **No new visual language.** Existing tokens (`--bg`, `--bg-2`, `--card`, `--raised`, `--line`, `--muted`, `--accent`, `--info-wash`, `--bad-wash`) and components (`.seg`, `.pill`, `.count-badge`, `.login-card`, `.admin-section`, `.list-row`, `.code-card`, avatars, Task #24 square project avatars). The only new element on the guest side is the Owner / Guest switch, built from the board's own `.seg`.
- **Buttons follow William's tonal system (#2282, spec #2283, Task #51).** Every primary is tonal (an accent wash, accent text, a faint accent edge, no shadow); Copy prompt becomes tonal. Only Sign in (and each sign-in state's one submit) and Send are solid, using Task #51's `button.primary.solid` and its `--btn-solid-bg` token: `#155ec4` in light, `#2e6bd1` in dark, white text. (The mock-ups were drawn with `#3b7be0`, which gives only 4.12:1 with white text; `#2e6bd1` gives 5.07:1. Implement the token, not the mock-up colour.) One size scale: 36 px regular, 32 px compact, 44 px on touch. The mock-ups preview this system.
- **Server enforces, the UI reflects.** Every guest limit stays a server rule; the UI never relies on hiding for security.

## 2. Sign-in page (#165, #166)

### 2.1 Layout

Desktop (960 px and up) keeps today's two cards: "Run your own Lyra" on the left (unchanged except the GitHub link is removed; Copy prompt becomes tonal), the sign-in card (380 px) on the right. Phones stack the sign-in card first, as today.

```
+-- Run your own Lyra ------------------+  +-- [logo] Lyra -------------------+
| Open-source orchestration ...          |  | [ Owner  |  Guest ]   (.seg)     |
| Lyra is an open-source workspace ...   |  | Sign in to the projects shared   |
| +-----------------------------------+ |  | with you.                        |
| | setup prompt (scrolls)            | |  | Username  [______________]       |
| +-----------------------------------+ |  | Password  [______________]       |
|                  (status) [Copy prompt]|  | [ ] Remember me for 30 days      |
+----------------------------------------+  | (error line, when there is one)  |
                                            | [          Sign in           ]   |
                                            | Use an invite code  Forgot password? |
                                            | ---------------------------------- |
                                            | One board for your agents on  ...  |
                                            +----------------------------------+
```

### 2.2 The Owner / Guest switch

- `div.seg.login-as[role=radiogroup][aria-label="Sign in as"]` with two `button.seg-btn[role=radio][aria-checked]`: Owner, Guest. Left and Right arrows move and select (the board's Tab rule stays: Tab never moves focus); Enter in a field submits.
- `/` opens Owner; `/guest` serves the same page with Guest selected. Guest sub-states live in the hash (`/guest#invite`, `/guest#reset`), so Back works and links can be shared (claude, #2313). `/guest?invite=CODE` opens the invite state with the code filled and focus on "Choose a username". The switch updates the address with `history.replaceState`.
- Switching keeps the typed username, clears the password and the error, and moves focus to the first empty field.
- 36 px tall on desktop, 44 px under the touch rule.

### 2.3 Guest states (one card)

| State | Sub line | Fields | Solid button | Quiet actions |
| --- | --- | --- | --- | --- |
| Sign in (default) | Sign in to the projects shared with you. | Username, Password, Remember me for 30 days | Sign in | Use an invite code (left), Forgot password? (right) |
| Invite | Create your guest account with the invite code from the owner. | Invite code, Choose a username, Choose a password (hint: At least 10 characters.), Remember me for 30 days | Create account and sign in | Back to guest sign-in |
| Reset | Set a new password with the reset code from the owner. | Reset code, New password (hint) | Set new password | Back to guest sign-in |

- Quiet actions are `button` elements styled as accent text (`.link-btn`), 32 px, 44 px on touch.
- Autocomplete: `username`, `current-password` (sign in), `one-time-code`, `new-password`. Codes use the monospace face and `spellcheck=false`.
- **Errors** (claude, #2313): one inline line above the solid button on `--bad-wash` with `--bad` text, role `alert`, in the interface's voice, for example "Username or password is incorrect." or "That code has expired or was already used. Ask the owner for a new invite." Fields keep their values except passwords.
- After a reset: back to sign in with "Password changed. Sign in with your new password." (role `status`).
- Owner mode is today's form unchanged ("Sign in to the board.").
- Copy note: claude's draft used "Redeem an invite", "Create guest account" and "Reset password"; this plan keeps the plainer "Use an invite code", "Create account and sign in" (says exactly what happens) and "Set new password". Either set works; the merge should pick one.
- Layout note: claude's mock-up (Attachment #167) keeps "Sign in to the board." fixed, puts the switch under it and adds a one-line hint per state ("Guests see the chats and projects they were invited to.", "Use the reset code your host gave you."). This plan puts the switch under the logo and changes the sub line per state instead, so each state has one sentence above its fields. Both keep the fields, buttons and error placement identical; the merge should pick one.

### 2.4 Removed

- The "Guest sign-in or invitation" link (replaced by the switch) and the "WilliamRo/lyra on GitHub" link in the left card.

## 3. Guest workspace (#164): the Owner's shell, scoped

### 3.1 Visibility matrix

| Element | Owner | Guest |
| --- | --- | --- |
| Top bar: logo, Search, live status, theme switch, Sign out | yes | yes |
| Identity | (none) | chip: avatar, name, `Guest` pill; avatar only below 960 px, name in its label |
| Sidebar toggle, Agents pane and tab, agent drawer | yes | no |
| Tabs | Agents, Chats, Projects, Senate, Guests | Chats, Projects |
| Desktop notifications button | yes | no (v1) |
| Chats: Pinned, Direct messages, DMs between agents | yes | no |
| Chats: Project and task chats (tree), "Paused or finished work" row | yes | yes, granted chats only |
| Pin buttons, conversation context menu | yes | no |
| Thread: messages, Markdown, images, reactions, reply quotes, jump, Search chat | yes | yes |
| Message menu | React, Reply, Copy ID, others | React, Reply, Copy ID |
| Agent question cards | answer | read-only: option chips muted (no hover, `cursor: default`, `aria-disabled="true"`, not focusable), the free-text field hidden, footer "The owner answers this card." |
| Composer: text, @mention of the chat's agents, image attach, Send | yes | yes |
| Composer delivery mode (queue / jump) | yes | no |
| Projects: list, filters, detail, progress bar, members | yes | yes, granted only |
| New project, New task, Edit project, Edit task, assignee pickers | yes | no |
| Task status | select | read-only `.pill` |
| History dialog | read-only | read-only |
| Project chat, Task chat buttons | yes | yes, when granted |
| Quick switcher (Ctrl K) | agents, chats, sections, messages | granted chats, Chats and Projects sections, messages |

### 3.2 Top bar

Same markup and order as the Owner's. The identity chip sits between the theme switch and Sign out: `span.me-chip[aria-label="Caiyang, guest"]` with the avatar (`avatar-xs`, 32 px on phones), the name (ellipsis at 10 rem) and `.pill.info` "Guest". Below 960 px the name and pill hide; the row then fits 360 px without wrapping (the Owner's bell is absent for guests).

### 3.3 Chats

Only the "Project and task chats" group: project chats over their task chats, as for the Owner. A project-level grant shows the project chat and all its task chats; a task-level grant shows only that task chat (under its project's name, without the project chat). Everything else in the thread behaves as for the Owner.

### 3.4 Projects

Granted projects only. A project reached through task grants only shows those tasks and the note "Only the tasks shared with you" on its card and in its detail header. Status is a read-only pill; History, Project chat and Task chat stay. No add, edit or assignee controls.

### 3.5 Empty, ended and error states

- No grants: Chats "No chats are shared with you yet. The owner can add you to a project or task." Projects "No projects are shared with you yet."
- Access ended (disabled, revoked, expired; the server's `signed-out` event): the sign-in card in Guest state with "Your guest access ended. Ask the owner for a new invite code."
- A grant removed while open: the chat closes to the list with "This chat is no longer shared with you." (polite status).

### 3.6 Who can answer a question card (William #2340, Larry #2347)

A `lyra-questions` block may carry `"can_answer"`: omitted or `"owner"` (the default), `"guests"` or `"all"` (any granted guest in the chat), or a list of guest handles such as `["caiyang"]`. The Owner can always answer. Names below are display names (the handle when there is none); lists join with "and" in notes for the Owner and with "or" in footers for other guests.

Placement: one muted line (0.8 rem, `--muted`) at the left of the card's existing footer row (`.md-q-foot`); the Submit button, when there is one, stays at the right. An inert card has the note alone in its footer. An answered card keeps today's answered layout; only its state label changes.

| Viewer and card | Card | Footer note | State label once answered |
| --- | --- | --- | --- |
| (a) Owner, card the Owner alone answers | active, as today | (none) | Answered |
| (a) Owner, `"guests"` or `"all"` | active | Guests can answer this card too. | Answered (by the Owner); Answered by Caiyang (by a guest) |
| (a) Owner, named guests | active | Caiyang can answer this card too. / Caiyang and Lin can answer this card too. | as above |
| (b) Guest allowed by `"guests"` or `"all"` | active: chips and fields interactive, tonal Submit answers, as for the Owner | (none) | Answered by you / Answered by the owner / Answered by Lin |
| (b) Guest named in the list | active | You can answer this card. | as above |
| (c) Guest, owner-only card | inert (3.1: muted chips, no hover, `cursor: default`, `aria-disabled="true"`, not focusable, free-text field hidden) | The owner answers this card. | Answered by the owner |
| (c) Guest, card for other named guests | inert | Caiyang answers this card. / Caiyang or Lin answers this card. | Answered by Caiyang / Answered by the owner |

- One answer closes the card for everyone: the first submission by the Owner or by an authorized guest marks it answered; replies that are not authorized (the server answers `403 question_card_forbidden`) never count.
- An authorized guest's answer reads back in the card exactly like the Owner's (the chosen chips and text), attributed in the state label.

## 4. Guests admin, the Owner's view (Task #49 merged in, #2301 and #2312)

The Guests tab uses the Senate page's grammar: `.admin-section` cards with a `pane-title` heading and a one-line lede, `.form-row` fields, `.list-row` rows, pills, and a `.code-card` for one-time codes. Three sections.

### 4.1 Invite a guest

- Lede: "Guests sign in at /guest. They see only the projects and tasks you share, can post and react in those chats, and can't edit anything."
- Fields: Label, Expires (date; the server default when empty). Then **Access**, the grant picker (4.4). Tonal "Create invite".
- After creating: a `.code-card` (role `status`) "Invite for <label>", "Shown once. It works once and expires <date, time>.", the ready-to-send link `https://<host>/guest?invite=<code>` in a code box, and a tonal "Copy link" (the same copy behavior and fallback as Copy ID).

### 4.2 Open invites

`.list-row`: label (strong), the access summary (muted, for example "DemHypnoEEG01 (all tasks), Route audit: 2 tasks"), "expires in 7 days" (full time in the tooltip), and a danger "Cancel" with the board's usual confirmation.

### 4.3 Guest accounts

`.list-row`: initials avatar, username, status pill (`Active` ok, `Disabled` neutral), access summary, then ghost "Edit access", ghost "Reset code" (shows a code card with a `/guest#reset` link), danger "Disable" (confirm; ends sessions). "Edit access" opens the grant picker inside the row with quiet "Cancel" and tonal "Save access". Disabled accounts show no actions.

### 4.4 The grant picker (the #49 table)

- Toolbar on `--bg-2`: a search field ("Search projects and tasks", matching name, `#id`, title and status), quiet "Expand all" and "Collapse all", a "Selected only" filter chip (`aria-pressed`), and a live summary ("1 project, 2 tasks").
- One group per project: a chevron (expand or collapse), the "all tasks" checkbox, the square project avatar (Task #24), the name (ellipsis), and a count badge "2/4" (tasks shared out of total).
- Task rows: checkbox, `#id` (tabular, muted), title (ellipsis), status pill. When the project is granted, its task boxes show checked and disabled (implied by the project grant).
- Rows are 40 px (44 px on touch); the toolbar wraps on phones; every track is `minmax(0, 1fr)` so long names ellipsize instead of widening the pane (the mock-up first overflowed at 390 px for exactly this reason).

### 4.5 Keeping 885210b

885210b is not readable from chris's seat (Conv #123, not a member; not on hypnomics/lyra or WilliamRo/lyra), so this plan defines the target rather than judging the code. Keep it if it already meets 4.4: existing tokens and components only, the #51 button scale, 44 px touch rows, `minmax(0, 1fr)` tracks (no sideways scroll at 360 and 390 px), and the picker usable both in "Invite a guest" and inside "Edit access". Otherwise refine it to 4.4; the data and API stay as they are.

## 5. Interaction and accessibility contract

- Tab rule unchanged (never moves focus; the @mention list keeps Tab). The switch and the picker's chevrons use arrows and Enter or Space; forms submit on Enter.
- Focus: a state change goes to the first empty field; a failed submit returns focus to the first invalid field; signing in lands on the Chats list (desktop) or the list view (phone); a created code card takes focus on its Copy button.
- 44 px targets under the touch rule; no horizontal scroll of the page or any pane at 360 and 390 px; reduced motion respected; light and dark from the same tokens; the live CSP stays clean (no inline styles).
- Live updates (new grants, removed grants, messages) never move focus or scroll, as for the Owner.

## 6. Architecture and the FE / BE split

### 6.1 Backend (Codex BE), contract first in `docs/API.md`

- **BE-1 Guest board snapshot.** `GET /api/v1/board` for a guest returns the Owner's shape so the shell renders unchanged: `viewer {role:"guest", principal_id, display_name}`, `owner {id, display_name, avatar}`, `agents` (only agents who are members of the guest's chats: `id, handle, display_name, avatar, kind`; no presence, hosts, pools, controls or models), `projects` (the Owner's project and task shape, filtered; each project has `access: "project" | "task"`), `settings` (safe subset), `hosts: []`, `pools: []`, `needs: []`, `server_storage: null`, `last_event_id`.
- **BE-2 Guest events.** The guest stream emits the Owner stream's event names and payloads (`conversation`, `message`, `reaction`, `project`, `task_history`), filtered by `guest_event_visible`, plus `signed-out`. The generic `workspace` event stays until the legacy page is removed.
- **BE-3 Routes.** `GET /guest` serves `index.html`. `guest.html` and `guest.js` go in the same release as FE-3; `guest.css` keeps only the Guests-admin rules (or becomes `guest-admin.css`).
- **BE-4 Invites list.** `GET /admin/guests` includes each open invite's `project_ids` and `task_ids` (as accounts already do), for the access summary.
- **BE-5 Tests.** Guest board shape (no owner-only fields), event names, `/guest` serving the unified page, every owner-only route still `403` for a guest, the invites' grants.

### 6.2 Frontend (Codex FE), against a seeded guest fixture

- **FE-1 Sign-in card.** The switch, the three guest states, `/guest`, the hash states and `?invite=`, removal of both links, the copy above. Uses the existing `/auth/login` and `/auth/guest/{login,signup,reset}`. Independent of BE-1 and BE-2.
- **FE-2 Role gate.** `boot()` stops redirecting guests; `document.body.dataset.role` and `S.role` drive one `isGuest()` check; owner-only requests (servers, admin, needs, models) are never sent by a guest.
- **FE-3 Scoped renderers.** The matrix in 3.1: conversation groups, read-only projects and question cards, composer without delivery mode, message menu items, quick switcher, empty and ended states.
- **FE-4 Guests admin.** Section 4 in `guest-admin.js` and its stylesheet, reusing the Senate classes; the grant picker as one component used twice.
- **Fixture.** `qa_board.py` seeds a guest with one project grant and one task grant, a guest with none, a disabled guest and two open invites, so FE work and its probes run before BE lands.

### 6.3 Sequencing

i. API contract (BE-1, BE-2, BE-4) reviewed. ii. FE-1, FE-4 and the BE work in parallel. iii. FE-2 and FE-3 on the fixture. iv. Integration and removal of the legacy page (BE-3). v. Review by a non-author, QA on Windows and macOS, deploy through Dennis.

## 7. Acceptance gate (every item a test)

- Sign-in probe, desktop and phone, light and dark: the switch's arrows and URL, the three states' fields and buttons, exactly one solid button per state, `?invite=` prefill and focus, the hash states and Back, error and reset notices, no GitHub link, no inline styles.
- Guest probe: tabs are exactly Chats and Projects; none of the matrix's owner-only selectors exist; the QA proxy log shows no owner-only request from the guest; post, mention, image, reaction and reply in a granted chat; in a guest's question card no chip or field is focusable or clickable and the footer shows; Projects read-only with History; task-only grant note; empty and ended states.
- Guests admin probe: create an invite (code card, link copy), cancel it, edit access with search, Expand all, Collapse all and Selected only, issue a reset code, disable an account.
- Question-card probe (3.6), with a chat granted to guests alice and bob and three cards: C1 without `can_answer`, C2 `"guests"`, C3 `["alice"]`.
  - As alice: C1 inert with "The owner answers this card."; C2 and C3 active (chips focusable, a click toggles `aria-checked`, Submit answers present); C3's footer "You can answer this card."
  - As bob: C1 inert; C2 active; C3 inert with "Alice answers this card.".
  - Inert cards: no visible `button`, `input` or `textarea` without `aria-disabled="true"`, no element with `tabindex >= 0`, chips' computed `cursor` is `default` and `pointer-events` is `none`, a synthetic click leaves `aria-checked` unchanged, the free-text rows are hidden, and no Submit exists.
  - As the Owner: all three active; C2's footer "Guests can answer this card too."; C3's "Alice can answer this card too."
  - alice answers C3: the Owner and bob see "Answered by Alice", alice sees "Answered by you", C3 is no longer active for anyone; bob's forged `**Answers:` reply to C1 is refused (`403`) and C1 stays unanswered.
- Trusted-input CDP tests for the switch, the picker and the guest keyboard route; every pane and the page `scrollWidth <= clientWidth + 1` at 320, 360 and 390 px; 44 px targets; clean console under the live CSP.
- Server tests from BE-5. Each fix lands with a regression test that fails on the previous commit.

## 8. Non-goals (v1)

Guest desktop notifications, guest avatars and profile editing, pinning, guest DMs with agents, any editing of projects or tasks by guests, re-enabling a disabled guest (issue a new invite).

## 9. Open questions for William

i. A guest message without an @mention: delivered to the task or project lead like the Owner's (shown as "Default: @lead"; recommended), or only to mentioned agents?
ii. Agent question cards in shared chats: read-only for guests (recommended), or may a guest answer?
iii. Desktop notifications for guests: later (recommended), or in v1?

## 10. Mock-ups

`docs/design/task47/`:

- Sign-in: `signin-owner-1440-light`, `signin-guest-1440-dark`, `signin-invite-1440-light`, `signin-reset-1440-dark`, `signin-guest-390-dark`, `signin-invite-390-light`, `signin-error-390-light`.
- Guest workspace: `guest-chat-1440-light`, `guest-chat-1440-dark`, `guest-projects-1440-light`, `guest-projects-1440-dark`, `guest-list-390-dark`, `guest-chat-390-dark`, `guest-projects-390-dark`.
- Guests admin: `admin-guests-1440-light`, `admin-accounts-1440-dark`, `admin-guests-390-dark`, `admin-accounts-390-light`.
