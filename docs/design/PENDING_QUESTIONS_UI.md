# Pending questions: first-priority surfacing, UI/UX spec

- **Status:** locked (claude #2887; William #2891). This is design only, with no implementation code.
- **Base:** the live unified shell `2ce475588998`.
- **Author:** chris (non-GPT UI/UX per #2298).
- **Server contract:** claude #2869.
- **Sources:** William #2851, #2854 and #2856, via Larry #2865.

## 1. Principles

- **First priority, one look.** An open question for the Owner leads Needs you. It carries its own "?" badge in the Needs you colour (`--warn`), so it's never confused with:
  - unread pills (accent);
  - @ badges (outlined);
  - the Task #50 quiet dot (grey).
- **One source.** Every surface reads the server list: `GET /api/v1/questions/open`, `questions_open` in the snapshot, and `open_questions` on each conversation (#2869). Nothing is inferred from the loaded message window.
- **Only an answer clears it.** Opening or reading a chat never clears a question. Only the close rules in #2869 §2 do: answered, replied, superseded or cancelled.
- **Existing parts only:** `.needs-item`, `count-badge is-needs`, the jump pulse, `notify()` and the toast. No new colours and no solid buttons (#51).

## 2. Needs you rows

- **Placement:** the first rows of Needs you, above the agent status rows, oldest first (the server's order). The longest wait leads.
- **Anatomy:**
  - **Left:** instead of an avatar, a 28 px "?" disc in `--warn`, with the text colour of the `is-needs` badge.
  - **Line 1:** the card title, at weight 650.
  - **Line 2:** the asker and the chat, plus the question count. For example "Gem in CSP style-src-attr, 3 questions", or "Codex, direct message, 3 questions" for a DM.
  - **Right:** the wait time (`agoNode(created_at)`).
- **Accessible name and tooltip:** "Question from Gem: CSP rollout, 3 questions, waiting 4 minutes."
- **Count:** the head "Needs you (5)", the Agents tab badge (`#tab-needs`) and the needs part of the document title all count question rows plus agent rows.
- **More than three questions:** show the oldest three, then a quiet text row, "Show 2 more questions", in `--warn` at weight 600. It expands in place for the session. N still steps through every item.
- **Click or Enter:**
  - It runs `jumpToMessage(message_id, { convId })`. The card's message gets the existing jump pulse, held as a static ring under reduced motion.
  - Focus moves to the card itself (`tabindex="-1"`), not to its first field, so a phone doesn't open its keyboard.
  - The row gets `aria-current="true"` and an amber inset edge while its card is the current target.
- **Multi-card messages:** one row per (`message_id`, `card_index`). Rendered cards carry `data-card-index`, so the jump lands on the right card.
- **Closing:** when an item closes, its row leaves quietly. Focus never drops to `body`: if the row had focus, focus moves to the next row, or to the Needs you head when it was the last one.

## 3. N step-through

- **Order:** question rows (oldest first), then agent rows (today's order). N moves forward, Shift+N moves back, and both wrap.
- **Position:** it's the last item stepped to, remembered by its key: `q:<message_id>:<card_index>` or `a:<agent_id>`. It isn't derived from the open conversation, because one chat can hold several open cards. If that key is gone, stepping restarts at the first item.
- **Action:** a question item jumps as in §2; an agent item runs `openWith` as today.

## 4. Conversation rows and top nav

- **Question badge:** `count-badge is-needs question-badge`, at weight 800.
  - **Text:** "?" for one open question, "?2" and so on for more, following the @ badge pattern.
  - **Accessible name:** "1 open question" or "2 open questions" (`role="img"`), with the visible "?2" inside an `aria-hidden` span.
  - **Order:** it leads the row's counts: question badge, then unread pill, then @.
  - **Slot:** it lives in `.conv-counts`, the same slot as the unread pill, so it scans in one column with the other badges. On a project or task row it replaces the member count, exactly as an unread pill does today. A project row keeps its expand chevron to the right, as it does now.
- **Where it shows:**
  - **Rows:** Owner DM, project and task chat rows, plus their pinned and favourite copies. Never on agent-to-agent rows.
  - **Collapsed project:** its row adds up its own questions and its task chats'. When expanded, each child shows its own.
  - **Unread quick list (#26):** on rows already listed there. Open questions don't add rows to the Unread list, since Needs you is their list.
  - **Chats tab:** `#tab-questions` after the @ badge, showing the total open questions, with the accessible name "2 open questions".
- **Group mute (Task #50):** in an "@owner only" group, the question badge shows even when the chat's unread pill is 0. While it shows, it replaces the quiet dot.
- **Unread counting:** unread math doesn't change. The badge is separate, and it stays after the chat is read until the question closes.
- **Phone:** the Agents tab badge is the Needs you count (questions included), and the Chats tab carries the "?" badge.

## 5. Desktop notification

- **Content:**
  - **Title:** "Question for you: CSP rollout".
  - **Body:** "Gem in CSP style-src-attr, 3 questions", or "Codex, direct message, 3 questions".
  - **Tag:** `lyra-q-<message_id>-<card_index>`, so a card never notifies twice.
  - **Fallback:** if there's no title, the title is "Question for you" and the body is the chat name.
- **When it fires:** on an SSE `question` event with `op: 'open'`, once the refetched list contains an item that wasn't in the client's baseline. Within one burst it plays the chime once.
  - The page load, a reconnect, a resync and another tab's storage event only set the baseline. They never ring (as in Task #50).
- **Filters:**
  - It keeps the existing filters: desktop notifications on, permission granted, tab hidden.
  - It bypasses group mute and the Task #50 global "@owner only" switch.
  - It respects per-agent mute: no desktop notice for a muted agent's question (§10).
- **Click:** focuses the window, then jumps exactly as a Needs you row does.

## 6. Excerpts

Row excerpts and notifications never show card JSON. `B.plainExcerpt` already replaces a `lyra-questions` fence with "[Questions: <title>]", including a fence cut short by the 120-character server excerpt. One gap remains for coding: when the cut falls inside the opener itself ("```lyra-q"), strip that trailing partial fence too.

## 7. Guests

The guest workspace has no Needs you. A guest gets only two things, and only for cards the server lists for that guest: the conversation-row badge and the desktop notice. Owner-only cards never reach a guest (#2869 §3).

## 8. Copy

| Where | Text |
| --- | --- |
| Needs you row, line 2 | Gem in CSP style-src-attr, 3 questions / Codex, direct message, 1 question |
| Needs you overflow | Show 2 more questions |
| Badge accessible name | 1 open question / 2 open questions |
| Needs you row accessible name | Question from Gem: CSP rollout, 3 questions, waiting 4 minutes |
| Notification title | Question for you: CSP rollout |
| Notification body | Gem in CSP style-src-attr, 3 questions |

## 9. Mock-ups

The mock-ups are rendered on the live shell `2ce475588998` with the seeded QA board. The spec is injected into the DOM as a prototype. The two open cards are real seeded cards: "Release branch" from Codex in its DM, and "CSP rollout" from Gem in the CSP task chat.

| File | What it shows |
| --- | --- |
| `pending-questions/pq-needs-1440-light.png` | Two question rows leading Needs you (5). The "?" badges on the Codex and CSP rows, and "?2" on the Chats tab. |
| `pending-questions/pq-jump-1440-dark.png` | After clicking "CSP rollout": the CSP rollout card with its jump ring, the row marked current. The notification for a new "Release branch" question is an illustration; the real one is drawn by the OS. |
| `pending-questions/pq-needs-390-light.png` | Agents tab on a phone: Needs you with question rows, Agents 5, Chats "?2". |
| `pending-questions/pq-rows-390-dark.png` | Chats on a phone. Route audit, collapsed and following "@owner only", shows no unread pill and no quiet dot. It still shows the "?" rolled up from CSP style-src-attr. |

None of the mock-ups has horizontal overflow or console errors.

## 10. Decision

- **William #2891:** a question from an agent the Owner has muted sends no desktop notification. It still leads Needs you and still shows the "?" badges on its row, on the collapsed project and on the Chats tab. All other mutes (group mute and the Task #50 global switch) are still bypassed.

## 11. Acceptance

- **Server list:** an open card in an unopened chat shows in Needs you and on its row after a reload. Replies that overwrite `c.last` don't hide it.
- **Closing:** answering it, replying to it, or a newer card with the same title removes the row, the badges and the count. Opening or reading the chat doesn't.
- **N order:** N steps oldest question, then the next question, then the agent rows, then wraps. With two open cards in one chat, N reaches both.
- **Group mute:** an "@owner only" group with an open question shows the "?" badge on its row and on the collapsed project, with no unread pill and no quiet dot.
- **Notification:** with the tab hidden, a new card notifies once, with the right title. A reload, a reconnect, or a second tab doesn't notify again. Clicking it lands on the card.
- **Phone (390 by 844):** rows are at least 44 px tall. Focus lands on the card without opening the keyboard.
- **Everywhere:** light and dark, no horizontal overflow, no console errors.
