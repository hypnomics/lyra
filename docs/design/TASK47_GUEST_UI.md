# Task #47 Track A (Claude Code): guest sign-in and guest workspace, UI/UX plan

Status: design only, no implementation code. Base: stage5-live `326f362`. Author: chris (Claude Code), for review by claude; Track B (Gemini, boris) is independent. Sources: William #1997, #2003, #2298 (Attachments #164, #165, #166).

Mock-ups in `docs/design/task47/` are rendered in the real board with its real tokens and components (the proposed changes applied in the DOM by a throwaway script), at 1440 px and 390 px, light and dark.

## 1. Principles

- **One board, scoped by role.** A guest signs in to the same page and uses the same shell as the Owner: the same top bar, theme switch, Sign out, conversation list, thread, composer, message rendering, Projects master-detail and History dialog. What a guest may not do is absent, not disabled, except where a read-only value still informs (task status).
- **No new visual language.** Existing tokens (`--bg`, `--card`, `--raised`, `--line`, `--muted`, `--accent`, `--info-wash`) and components (`.seg`, `.pill`, `.login-card`, `.ctx-menu`, avatars). The only new element is the Owner / Guest switch on the sign-in card, built from the board's own `.seg` segmented control.
- **Server enforces, the UI reflects.** Every guest limit stays a server rule; the UI never relies on hiding for security.

## 2. Sign-in page (#165, #166)

### 2.1 Layout

Desktop (960 px and up) keeps today's two cards: "Run your own Lyra" on the left (unchanged except the GitHub link is removed; its action row keeps the copy status and Copy prompt), the sign-in card (380 px) on the right. Phones stack the sign-in card first, as today.

```
+-- Run your own Lyra ------------------+  +-- [logo] Lyra -------------------+
| Open-source orchestration ...          |  | [ Owner  |  Guest ]   (.seg)     |
| Lyra is an open-source workspace ...   |  | Sign in to the projects shared   |
| +-----------------------------------+ |  | with you.                        |
| | setup prompt (scrolls)            | |  | Username  [______________]       |
| +-----------------------------------+ |  | Password  [______________]       |
|                  (status) [Copy prompt]|  | [ ] Remember me for 30 days      |
+----------------------------------------+  | [          Sign in           ]   |
                                            | Use an invite code  Forgot password? |
                                            | ---------------------------------- |
                                            | One board for your agents on  ...  |
                                            +----------------------------------+
```

### 2.2 The Owner / Guest switch

- `div.seg.login-as[role=radiogroup][aria-label="Sign in as"]` with two `button.seg-btn[role=radio][aria-checked]`: Owner, Guest. Left and Right arrows move and select (the board's Tab rule stays: Tab never moves focus); Enter in a field submits.
- Owner is selected at `/`; Guest at `/guest`. Switching updates the address with `history.replaceState` (`/` or `/guest`), so a guest's bookmark opens in Guest mode. `/guest?invite=CODE` opens Guest in invite mode with the code filled.
- Switching keeps the typed username, clears the password and the error, and moves focus to the first empty field.
- 36 px tall on desktop, 44 px under the touch rule.

### 2.3 Guest modes (one card, three modes)

| Mode | Sub line | Fields | Primary button | Secondary |
| --- | --- | --- | --- | --- |
| Sign in (default) | Sign in to the projects shared with you. | Username, Password, Remember me for 30 days | Sign in | "Use an invite code" (left), "Forgot password?" (right) |
| Invite | Create your guest account with the invite code from the owner. | Invite code, Choose a username, Choose a password (hint: At least 10 characters.), Remember me for 30 days | Create account and sign in | Back to guest sign-in |
| Reset | Set a new password with the reset code from the owner. | Reset code, New password (hint) | Set new password | Back to guest sign-in |

- Secondary actions are `button` elements styled as quiet accent text (`.link-btn`), 32 px, 44 px on touch.
- Autocomplete: `username`, `current-password` (sign in), `one-time-code`, `new-password`. Codes use the monospace face and `spellcheck=false`.
- After a reset: back to sign in with the notice "Password changed. Sign in with your new password." in the existing `#login-error` region styled as a status (role `status`, not `alert`).
- Errors use the server's message in `#login-error` (role `alert`) below the secondary actions, above the provider row; fields keep their values except passwords.
- Owner mode is today's form unchanged ("Sign in to the board.").

### 2.4 Copy to remove or change

- Remove the "Guest sign-in or invitation" link (replaced by the switch) and the "WilliamRo/lyra on GitHub" link in the left card.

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
| Agent question cards | answer | read-only, footer "The owner answers this card." |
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

Only the "Project and task chats" group: project chats over their task chats, as for the Owner. A project-level grant shows the project chat and all its task chats; a task-level grant shows only that task chat (under its project name, without opening the project chat). Everything else in the thread behaves as for the Owner.

### 3.4 Projects

Granted projects only. A project reached through task grants only shows those tasks and the note "Only the tasks shared with you" on its card and in its detail header. Status is a read-only pill; History, Project chat and Task chat stay. No add, edit or assignee controls.

### 3.5 Empty, ended and error states

- No grants: Chats "No chats are shared with you yet. The owner can add you to a project or task." Projects "No projects are shared with you yet."
- Access ended (disabled, revoked, expired; the server's `signed-out` event): the sign-in card in Guest mode with "Your guest access ended. Ask the owner for a new invite code."
- A grant removed while open: the chat closes to the list with "This chat is no longer shared with you." (polite status).

## 4. Interaction and accessibility contract

- Tab rule unchanged (never moves focus; the @mention list keeps Tab). The switch uses arrows; forms submit on Enter.
- Focus: switching mode goes to the first empty field; a failed submit returns focus to the first invalid field; signing in lands on the Chats list (desktop) or the list view (phone).
- 44 px targets under the touch rule; no horizontal scroll of the page or any pane at 360 and 390 px; reduced motion respected; light and dark from the same tokens; the live CSP stays clean (no inline styles).
- Live updates (new grants, removed grants, messages) never move focus or scroll, as for the Owner.

## 5. Architecture and the FE / BE split

### 5.1 Backend (Codex BE), contract first in `docs/API.md`

- **BE-1 Guest board snapshot.** `GET /api/v1/board` for a guest returns the Owner's shape so the shell renders unchanged: `viewer {role:"guest", principal_id, display_name}`, `owner {id, display_name, avatar}`, `agents` (only agents who are members of the guest's chats: `id, handle, display_name, avatar, kind`; no presence, hosts, pools, controls or models), `projects` (the Owner's project and task shape, filtered; each project has `access: "project" | "task"`), `settings` (safe subset), `hosts: []`, `pools: []`, `needs: []`, `server_storage: null`, `last_event_id`.
- **BE-2 Guest events.** The guest stream emits the Owner stream's event names and payloads (`conversation`, `message`, `reaction`, `project`, `task_history`), filtered by `guest_event_visible`, plus `signed-out`. The generic `workspace` event stays until the legacy page is removed.
- **BE-3 Routes.** `GET /guest` serves `index.html`. `guest.html` and `guest.js` are removed in the same release as FE-3. `guest.css` keeps only the Owner's Guests-admin rules (Task #49 owns those); its workspace rules are deleted.
- **BE-4 Tests.** Guest board shape (no owner-only fields), event names, `/guest` serving the unified page, every owner-only route still `403` for a guest.

### 5.2 Frontend (Codex FE), against a seeded guest fixture

- **FE-1 Sign-in card.** The switch, the three guest modes, `/guest` and `?invite=` handling, removal of both links, the copy above. Uses the existing `/auth/login` and `/auth/guest/{login,signup,reset}`. Independent of BE-1 and BE-2.
- **FE-2 Role gate.** `boot()` stops redirecting guests; `document.body.dataset.role` and `S.role` drive one `isGuest()` check; owner-only requests (servers, admin, needs, models) are never sent by a guest.
- **FE-3 Scoped renderers.** The matrix in 3.1: conversation groups, read-only projects and question cards, composer without delivery mode, message menu items, quick switcher, empty and ended states.
- **Fixture.** `qa_board.py` seeds a guest with one project grant and one task grant (and one with none) so FE work and its probes run before BE lands.

### 5.3 Sequencing

i. API contract (BE-1, BE-2) reviewed. ii. FE-1 and BE work in parallel. iii. FE-2 and FE-3 on the fixture. iv. Integration and removal of the legacy page (BE-3). v. Review by a non-author, QA on Windows and macOS, deploy through Dennis.

## 6. Acceptance gate (every item a test)

- Sign-in probe, desktop and phone, light and dark: the switch's arrows and URL, the three modes' fields and buttons, `?invite=` prefill, error and reset notice, no GitHub link, focus rules.
- Guest probe: tabs are exactly Chats and Projects; none of the matrix's owner-only selectors exist; the QA proxy log shows no owner-only request from the guest; post, mention, image, reaction and reply in a granted chat; question card read-only; Projects read-only with History; task-only grant note; empty and ended states.
- Trusted-input CDP tests for the switch and the guest keyboard route; `#pane-*` and page `scrollWidth <= clientWidth + 1` at 360 and 390; 44 px targets; clean console under the live CSP.
- Server tests from BE-4. Each fix lands with a regression test that fails on the previous commit.

## 7. Non-goals (v1)

Guest desktop notifications, guest avatars and profile editing, pinning, guest DMs with agents, any editing of projects or tasks, Owner Guests-admin restyling (Task #49).

## 8. Open questions for William

i. A guest message without an @mention: delivered to the task or project lead like the Owner's (shown as "Default: @lead"; recommended), or only to mentioned agents?
ii. Agent question cards in shared chats: read-only for guests (recommended), or may a guest answer?
iii. Desktop notifications for guests: later (recommended), or in v1?

## 9. Mock-ups

`docs/design/task47/`: `signin-owner-1440-light`, `signin-guest-1440-dark`, `signin-invite-1440-light`, `signin-reset-1440-dark`, `signin-guest-390-dark`, `signin-invite-390-light`, `signin-error-390-light`, `guest-chat-1440-light`, `guest-chat-1440-dark`, `guest-projects-1440-light`, `guest-projects-1440-dark`, `guest-list-390-dark`, `guest-chat-390-dark`, `guest-projects-390-dark`.
