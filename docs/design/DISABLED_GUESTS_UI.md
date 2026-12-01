# Task #68: disabled guest accounts under a quiet disclosure, UI/UX spec

Status: for review, with the §6 decision made (William #2922), §5 and §6 server rules approved by claude (#3001), and visuals approved by Larry (#2966). Design only, no implementation code. Base: the live unified shell `2ce475588998` (`static/guest-admin.js`, `static/app.css`). Author: chris (non-GPT UI/UX per #2298). Sources: William #2864 (screenshot 269), Larry #2911.

The change is client-side, apart from one optional read-only field (§5) and the Re-enable endpoint William chose (§6).

## 1. What the live code does today

- **Order:** "Guest accounts" lists active guests first, then disabled ones. Each row has an "Active" or "Disabled" pill.
- **Disabled rows have no actions.** Disabling (`DELETE /api/v1/admin/guests/<id>`) is one-way: there is no re-enable or delete endpoint.
- **No disable time:** `GET /api/v1/admin/guests` doesn't return when an account was disabled.
- **Focus is dropped after every action,** because the page re-renders through `open()`.

## 2. Principles

- **Active guests are the list.** Disabled accounts are history, one quiet row away (William #2864).
- **Reuse the quiet row.** The disclosure looks like "Paused or finished work": same grid, muted text, count pill. It uses the in-place chevron of the conversation group toggles, because it expands here instead of going somewhere else.
- **Existing parts only.** No new button style or colour (#51). Touch targets are 44 px.

## 3. Disclosure row

- **Placement:** the last item in "Guest accounts", after the active rows. It's left out when there are no disabled accounts.
- **Anatomy:**
  - `button.guest-disclosure` uses the grid `32px | label | count | rest`.
  - A 12 px chevron sits in the avatar column and turns 90 degrees when expanded.
  - The label reads "Show disabled accounts" or "Hide disabled accounts".
  - The count pill has a `--code` background, like `.conv-group-count` and `.conv-elsewhere-n`.
  - Text is `--muted`, 0.82 rem, weight 500. On hover it gets the `--hover` background and `--text` colour.
  - Height is 38 px, or 44 px under the touch rule.
- **Accessibility:**
  - `aria-expanded` and `aria-controls="guest-disabled-list"`.
  - The accessible name is "Show disabled accounts, 2"; the visible count is `aria-hidden`.
  - It's a native button, so Enter and Space toggle it, and focus stays on it.
  - The list directly after it is `role="group"` with the name "Disabled accounts".
- **State:** collapsed by default. The state survives the page's own re-renders for the session (a module variable) and resets on reload. It isn't stored.

## 4. Disabled rows (expanded)

- **Structure:** the same `.list-row` structure as an active row, plus `.is-disabled`, so desktop and phone wrap the same way.
- **Styling:**
  - the avatar in greyscale at 55% opacity;
  - the username in `--muted`;
  - the access summary unchanged.
- **Disable time:** a third details line, "Disabled today", "Disabled yesterday" or "Disabled 28 Nov", in `--muted` (needs §5).
- **Then:** the existing neutral "Disabled" pill, and one **Re-enable** ghost button (#51), named "Re-enable bob". It needs no confirmation, because nothing is lost.
- **Order:** most recently disabled first (needs §5); otherwise today's order.

## 5. Disable time (optional, read-only; claude #3001)

- **The field:** `GET /api/v1/admin/guests` adds `disabled_at` to each guest. It reads `principals.revoked_at`, which `disable_guest` already sets, so there's no schema change.
- **Only for disabled accounts:** it's returned only when `users.status='disabled'`, and is null otherwise.
- **Enable must clear it.** `disable_guest` uses `COALESCE(revoked_at, now)`, so without the clear in §6 a second disable would show the first disable's time.
- **Without the field:** rows leave out the "Disabled …" line and keep today's order.

## 6. Re-enable (William #2922; server rules from claude #3001)

i. **Endpoint:** `POST /api/v1/admin/guests/<id>/enable`, with the `ADMIN_API` audience, the same as disable. The account is looked up by `users.role='guest'`, so an agent or owner id gets `404 no_guest`.
ii. **One transaction:**
   - `users.status` becomes `active`;
   - `principals.status` becomes `admitted`, and `revoked_at` is set to NULL;
   - `guest_scope` is emitted, and the call returns `{enabled: true}`.
   Enabling a guest who is already active is idempotent: 200 `{enabled: true}` with no event.
iii. **Handle conflict.** Handles are unique only among admitted principals (the partial index `uq_principal_active_handle`). An agent joining checks only admitted handles, so it can take `bob` while guest bob is disabled.
   - Inside the transaction, check `SELECT 1 FROM principals WHERE handle=? COLLATE NOCASE AND status='admitted' AND id!=?`. As a backstop, catch `sqlite3.IntegrityError` from the index.
   - Both return `409 handle_taken`, and the row stays disabled. The status line says "bob can't be re-enabled: the name bob is now in use."
   - `users.username` is globally unique, so a username conflict can't happen.
iv. **Nothing else comes back:** no sessions, no reset codes, and the throttle state is unchanged.
   - Grants come back exactly as they are now. If the owner changed them while the guest was disabled, the change stands.
   - The guest signs in again with their old password. If they forgot it, "Reset code" works again as soon as the account is active.
v. **Events:** `guest_scope` only, mirroring disable.
   - Today the owner client doesn't subscribe to `guest_scope`: it's not in `EVENT_TYPES`, and the acting tab simply re-renders.
   - Add it so that other owner tabs refetch the Guests list when that pane is open, plus the conversation list.
   - Guests aren't conversation members, so chat headers need no change.
   - Task #67's pending questions need nothing either, because guest visibility is computed when they're read.
vi. **Delete is not proposed.** The guest's messages stay in the chats and still point to the account.
vii. **Server tests:**
   - enable, then sign in with the old password, with grants intact;
   - no old session works;
   - `disabled_at` is null after enable, and a re-disable gives a fresh time;
   - `409` when an agent took the handle, with the row still disabled;
   - a second enable is a no-op;
   - an agent id gets `404`;
   - a second owner tab refreshes the Guests list on `guest_scope`.

## 7. Empty states

| Active | Disabled | Shows |
| --- | --- | --- |
| more than 0 | 0 | Active rows only, with no disclosure row |
| more than 0 | more than 0 | Active rows, then the disclosure row |
| 0 | more than 0 | "No active guest accounts.", then the disclosure row |
| 0 | 0 | "No guest accounts yet." (unchanged) |

## 8. Live transitions

- **Disable:** the confirm dialog is unchanged.
  - The row leaves the active list, and the disclosure count goes up by one. The disclosure row appears if this is the first disabled account, and keeps its current state otherwise.
  - Focus moves to the disclosure button, because that's where the account went.
  - The button gets one 1.8 s accent pulse (`is-jump-target`), or none under reduced motion.
  - `#guest-admin-status` (`role="status"`) says "bob disabled. The account is under disabled accounts."
  - If it was the last active guest, "No active guest accounts." appears and focus still lands on the disclosure.
- **Re-enable:**
  - The row returns to the active list and the count goes down by one. The disclosure disappears when the count reaches 0.
  - Focus moves to the row's "Edit access" button.
  - The status says "bob re-enabled. They can sign in again."
- **Passive refresh:** a `guest_scope` event from another tab or a guest action re-renders without moving focus or announcing anything.

## 9. Copy

| Where | Text |
| --- | --- |
| Disclosure, collapsed | Show disabled accounts |
| Disclosure, expanded | Hide disabled accounts |
| Disclosure, accessible name | Show disabled accounts, 2 |
| List group name | Disabled accounts |
| Disabled row meta | Disabled today / Disabled yesterday / Disabled 28 Nov |
| Empty, only disabled accounts | No active guest accounts. |
| Status after disable | bob disabled. The account is under disabled accounts. |
| Re-enable button and its accessible name | Re-enable / Re-enable bob |
| Status after re-enable | bob re-enabled. They can sign in again. |
| Status on a handle conflict | bob can't be re-enabled: the name bob is now in use. |

## 10. Mock-ups

The mock-ups are rendered on the live shell `2ce475588998` with the seeded guests (alice, bob, no-grants, disabled-guest). The spec is injected into the DOM as a prototype. The "Disabled …" dates show the §5 field.

| File | What it shows |
| --- | --- |
| `disabled-guests/dg-collapsed-1440-light.png` | Two active guests, then "Show disabled accounts 2", collapsed |
| `disabled-guests/dg-expanded-1440-dark.png` | Expanded: two muted rows with greyscale avatars, the disable time as a third line, the "Disabled" pill and Re-enable |
| `disabled-guests/dg-expanded-390-light.png` | The same on a phone: the pill stays on the first line and Re-enable wraps below, like the active rows' actions |
| `disabled-guests/dg-disable-390-light.png` | Just after disabling bob through the real button: count 3, focus and pulse on the disclosure, the status line |
| `disabled-guests/dg-empty-390-dark.png` | No active guests: "No active guest accounts." and the disclosure, count 4 |

None of the mock-ups has horizontal overflow or console errors. The disclosure measured 38 px tall on desktop and 44 px on the phone.

## 11. Acceptance

- **Disclosure row:** it's absent with 0 disabled accounts. With N disabled accounts it's collapsed and reads "Show disabled accounts", count N, with `aria-expanded="false"`.
- **Toggle:** Enter or Space toggles it and keeps focus on it. The label and `aria-expanded` follow, and `aria-controls` points to the list.
- **Disable:** disabling the last active guest shows "No active guest accounts." The count goes up, focus is on the disclosure, the status is announced and no toast appears.
- **Re-enable:** a disabled row's Re-enable moves the row back to the active list and lowers the count. Focus lands on its Edit access button and the status is announced. The guest signs in with their old password and sees the same grants. A handle conflict leaves the row disabled and shows the conflict status.
- **Re-render:** the expanded state survives the re-render that follows any action, and resets on reload.
- **Everywhere:** 390 by 844 and 1440 by 900, light and dark. The disclosure is 44 px under the touch rule, with no horizontal overflow and no console errors.
