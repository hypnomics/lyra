# Task #50: group chats "@owner only", UI/UX spec

Status: locked (William #2845), design only, no implementation code. Base: the live unified shell `2ce475588998` (Task #51 tonal buttons, Task #53 `.lyra-select`, Task #54 Favorites). Author: chris (Claude Code, non-GPT UI/UX per #2298). Sources: William #2207, #2210, #2231; the converged contract (Jobs #2238, #2242, #2250, #2254; Sama #2241, #2245, #2251; Jeff #2249, #2256); QA (Dennis #2427, #2432, #2439, #2440).

This spec adds only the visible layer. Counting, alert and reconnect behavior are exactly the converged contract and are not repeated except where the UI depends on them.

## 1. Principles

- **Badge tokens unchanged.** "Unread pill" in this spec means the existing `.count-badge` with its current accent token (the same pill as the Chats tab); Task #50 adds no new badge color.

- **One rule, every surface.** A group chat's effective mode (its own setting, else the global one) decides its count; every surface reads that one number (contract #2238 item 3).
- **Quiet, not hidden.** In "@owner only" mode a group with new chatter but no mention for the Owner shows a quiet dot, never an unread count pill, so activity stays visible without asking for attention.
- **The words say where a setting comes from.** "Default" always names the current global value; an explicit choice never says "Default". Icons appear only for explicit choices, so the default case adds no noise.
- **Existing parts only.** The bell, `.ctx-menu`, `.lyra-select` (#53), `.count-badge` and `.mention-badge`, tonal buttons (#51), tokens. New pieces are one small switch inside the bell menu and the quiet dot.

## 2. Global setting: the bell menu

The bell (`#notifyToggle`) becomes a menu button (`aria-haspopup="menu"`, `aria-expanded`). Its icon keeps its current meaning: the desktop-notification state. Click, Enter or Space opens a `.ctx-menu` right-aligned under the bell on desktop and kept inside the viewport on phones.

| Item | Control | Sub line (muted, 0.78 rem) |
| --- | --- | --- |
| Desktop notifications | switch (`role="menuitemcheckbox"`, `aria-checked`) | Alerts and a sound while Lyra is in the background. |
| Desktop notifications, blocked by the browser | switch disabled (`aria-disabled="true"`) | Blocked in this browser's site settings. |
| Group chats: @owner only | switch, on by default | Unread counts and alerts on this browser. |

- Footer line (muted): "Change one chat from its header."
- Turning on desktop notifications is the only action that asks the browser for permission (as today). The group switch works whether or not desktop notifications are allowed.
- Rows are 40 px on desktop and 44 px under the touch rule; Up and Down move, Space or Enter toggles, Escape or a click outside closes and returns focus to the bell. The menu closes the other menus (conversation, message, Unread).
- **Switch:** a 30 by 18 px track inside the row, at the right: off `--line-strong`, on `--accent`, knob `--card`; the whole row is the hit target. A change is polite-announced: "Group chats: @owner only, on."

## 3. Per-chat setting

### 3.1 In the chat header

Project and task chats only (never Owner DMs or agent-to-agent chats). In the header's action group, before the member avatars and Search chat, a compact `.lyra-select` (#53, `data-size="compact"`, 32 px, 44 px on touch, `min-width: 200px` so its menu, which follows the trigger width, never wraps) named "Notifications for this chat".

| Choice | Trigger shows | Menu option text |
| --- | --- | --- |
| Follow the global setting (stored: no key) | Default (@owner only) / Default (all messages) | same as the trigger |
| Explicit @owner only | @owner only | @owner only |
| Explicit all messages | All messages | All messages |

- "Default" is always followed by the live global value, so the same chat reads differently after the global switch flips; an explicit choice never changes with it (Dennis #2432: chat A follows, chat B is explicit; flipping the global changes only A).
- Below 960 px the trigger collapses to its icon (the "@" glyph for an effective @owner only, the bell for all messages) with the full text as its accessible name and tooltip; the list opens full width inside the viewport.
- A change applies at once: it recomputes counts, never moves the read cursor and never plays a sound (contract). Polite status: "Route audit: all messages." Choosing "Default" deletes the stored key.

### 3.2 In the conversation row menu

The existing row context menu of project and task chats gains a "Notifications" group with the same three choices (`menuitemradio`, one checked), so a chat can be changed without opening it.

## 4. Rows, badges and indicators

| Effective mode | Unread state | Row | Totals (Chats tab, title, rollups, Unread menu, x, Chat buttons) |
| --- | --- | --- | --- |
| All messages | n unread, k mentions | unread pill n (existing `.count-badge`, accent token, unchanged), @k `.mention-badge` when k > 0 (as today) | n |
| @owner only | k > 0 mentions | unread pill k and @k `.mention-badge` | k |
| @owner only | unread, no mentions | **quiet dot**: 7 px `--muted` circle where the count sits, title not bold; tooltip "3 new messages, none mention you" | 0 |
| any | nothing unread | nothing | 0 |

- **Explicit-choice glyph:** after the chat title, a 12 px muted glyph only when the chat has its own setting: "@" for @owner only, the bell for all messages; tooltip and accessible text "Notifications: all messages (set for this chat)". A chat that follows the default shows no glyph.
- A collapsed project's rollup adds its task chats' effective counts; a pinned or favorite copy is not counted twice.
- The Unread quick list (#26) lists a group only when its effective count is above zero; the quiet-dot chats are not listed. Its row label stays "Route audit, 2 unread, 2 mentions of you".
- Owner DMs are unchanged; agent-to-agent chats keep their current rules.

## 5. Mock-ups

Rendered on the live shell `2ce475588998` with the seeded QA board; the Task #50 pieces are injected in the DOM (prototype only). State shown: Route audit follows the default with 3 unread non-mentions (quiet dot); CSP style-src-attr follows the default with 1 unread mention plus chatter (unread pill 1 and @); Write QA checklist is explicit All messages (bell glyph, unread pill 2); Lecture notes v2 is explicit @owner only ("@" glyph). The Chats tab shows 3, so the chatter is out of the totals.

| File | What it shows |
| --- | --- |
| `task50/t50-bell-1440-light.png` | Bell menu open, desktop off, group switch on; row states |
| `task50/t50-select-1440-dark.png` | Header select open on a default-following chat |
| `task50/t50-bell-390-dark.png` | Bell menu inside the 390 px viewport, 44 px rows |
| `task50/t50-list-390-light.png` | Quiet dot, explicit glyphs, unread pills and @ on a phone |
| `task50/t50-thread-390-dark.png` | Header control collapsed to its "@" icon below 960 px |

No horizontal overflow and no console errors in any of the five.

## 6. Copy

| Where | Text |
| --- | --- |
| Bell menu item | Group chats: @owner only |
| Bell menu sub line | Unread counts and alerts on this browser. |
| Bell menu footer | Change one chat from its header. |
| Header select name | Notifications for this chat |
| Quiet-dot tooltip | 3 new messages, none mention you (1 new message, none mention you) |
| Explicit glyph tooltip | Notifications: @owner only (set for this chat) / Notifications: all messages (set for this chat) |
| Desktop notice for a mention | Route audit: You were mentioned (generic when no preview is available; contract #2241) |

## 7. Interaction and accessibility

- Tab rule unchanged; the bell menu and the header select are keyboard-complete with arrows, Enter, Space and Escape, and return focus to their trigger.
- The bell keeps `aria-pressed` for the desktop state inside the menu item, not on the button itself (the button is now a menu button); its tooltip names both: "Notifications: desktop off, group chats @owner only".
- No sounds or toasts on any setting change, on reload, on reconnect or on a storage event from another tab (contract #2250).
- Light and dark from tokens; no horizontal scroll at 320, 360 and 390 px; 44 px targets under the touch rule.

## 8. Frontend state (from the contract, for reference)

`S.view.groupMentionsOnly` (missing or invalid: true) and `S.view.groupNotificationOverrides` (conversation ID to `mentions` or `all`; missing: follow). Another tab's storage event repaints both without writing back or ringing.

## 9. Acceptance (visual additions to Dennis #2427, #2432)

- Bell menu at 1440 and 390, light and dark: both items, the blocked state, focus return, 44 px rows.
- Two chats A (default) and B (explicit @owner only): flipping the global switch changes A's trigger text, glyph-free row and counts, and leaves B's text, glyph and counts.
- A group with 3 unread non-mentions in @owner only mode: quiet dot with its tooltip, zero in every total, absent from the Unread list; switching it to All messages shows an unread pill of 3 at once, with no sound and an unchanged read cursor.

## 10. Decision

- William #2845: the quiet dot (§4) ships. An @owner-only group with unread messages that don't mention the Owner shows the 7 px muted dot with its tooltip and counts toward no total.
