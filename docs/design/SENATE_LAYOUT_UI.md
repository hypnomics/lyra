# Task #77: Senate and Guests layout, UI/UX spec

Status: merged plan for Owner review, following Larry's binding direction (#3521, #3525, #3527). Design only, no implementation code.

- **Base:** live HEAD `6661566`, whose shell is identical to `73b7527` (it adds only a test change, #71).
- **Authors:** dario (Claude Code, #3489, #3493) and serg (Gemini, #3497). Merged by dario on the resolutions of #3506 and #3507, which serg agreed in #3509.
- **Reviews:** design by serg (#3539, five items, now applied); tokens by chris (#3496; the merged spec approved in #3534 with five fixes, now applied); CSP, API and guest isolation by claude (#3484, #3491, #3498, #3501; the merged spec approved in #3533).
- **Request:** William #3463, through Larry #3479.
- **Goals:**
  - no unused right-hand space on desktop;
  - a Senate page with Roman Senate House details;
  - two Consuls side by side;
  - structured, filterable tables in place of flat row lists;
  - Task #68 (disabled guests) and Task #70 (avatars and role coins) kept intact.

## 1. What the live code does today

- **Blank space:** `.admin-wrap { max-width: 1080px }`. At 1920 by 1080 with the sidebar open, the Senate and Guests panes are 1524 px wide but the content stops at 1080 px. That leaves 444 px (29%) blank on the right of both pages, as `sl-before-senate-1920-light.png` shows. At 1440 with the sidebar open, the pane is 1044 px and there's no gap; collapsing the sidebar brings it back.
- **Senate:** the Governance tab is a 12.5rem sticky table of contents (Task #31) beside a single column of eight stacked sections. In order: The Senate, Role badges, Senators, Role info and charters, Agent control, Invites and access, Account pools, and Lyra Server Storage.
- **Consuls:** the two Co-Consul seats are stacked (`.consul-seat + .consul-seat`). The Appoint form sits under the card even when both seats are taken.
- **Consul invite ledger:** flat `.list-row` flex rows, with open, redeemed, expired and cancelled invites mixed together. There are no columns, filter or sort. The source is the board's `senate_invites`, a slice of `list_invites()`, which reads `LIMIT 50` across all invites, so old Consul invites silently drop off.
- **Senators:** `.senator-row` with avatar, name and Remove. The Appoint form sits below the list.
- **Guests:** three stacked sections: Invite a guest, Open invites and Guest accounts. Guest accounts already carries Task #68's disclosure and Re-enable.

## 2. Principles

- **Fill the pane, not the screen.** The pane changes width when the sidebar opens or closes, so every breakpoint is a container width.
- **One bold element.** The Senate House facade is the only decoration. Everything else uses existing parts: `.seg`, `.pill`, `.lyra-select`, the avatar and its coin, `--table-head`, and no new button style (#51).
- **Reading order is the DOM order.** Only sections that are already adjacent pair up, so visual order, reading and focus order (WCAG 1.3.2, 2.4.3) and the table of contents all agree.
- **Shipped work stays as shipped.** Task #68's disclosure, `role="group"` list, Re-enable and focus handling, Task #70's coins, Task #31's navigation, and every existing id and E2E hook are kept.

## 3. Canvas and columns (both pages)

- **Container:** `.pane-admin` gets `container-type: inline-size`. Container queries already exist in `app.css`, for `.rail-agents` and `.servers-list`.
- **Width:** `.admin-wrap` becomes `width: 100%; max-width: min(100%, 1680px); margin-inline: auto; padding-inline: clamp(.75rem, 1.8vw, 1.5rem)`.
  - At 1920 the pane is filled. Only on panes wider than 1680 px (2560 px screens) is the leftover space split evenly on both sides.
  - Ledes are capped at 72ch.
- **Tracks:**

| Pane width | Senate Governance | Guests |
| --- | --- | --- |
| below 760 px | phone rules as today: the jump bar and one column; below 640 px, seats turn compact but stay side by side (§5) and tables become stacked cards (§6) | one column |
| 760 to 1179 px | as today: table of contents and one column | one column |
| 1180 px and wider | table of contents, then a 12-column body (below) | one column up to 1239 px; from 1240 px, 2 columns, `minmax(380px, 5fr)` and `minmax(420px, 7fr)` |

- **Guests threshold (serg #3539):** Guests switches at 1240 px rather than 1180. At 1180 the fixed account-row tracks (§9) would leave only about 150 px for the name and access column.
- **Governance body at 1180 px and wider:**
  - The body uses `align-items: start`, so a short card beside a tall one ends at its content instead of stretching into an empty tail (serg #3539).
  - Each section spans all 12 columns, except two adjacent pairs:
    - Role badges (5 columns) beside Senators (7);
    - Invites and access (6) beside Account pools (6).
  - When Role badges is hidden, which it is without the avatar module, Senators spans 12.
- **Implementation note:** add classes to those four sections in `index.html` (for example `gov-half`) rather than `:has()` selectors.

## 4. The Senate House facade (the one bold element)

- **Mechanism:** one only. This draft uses the DOM-built SVG (claude #3501, #3507), which Larry #3527 allows when it renders sharper. Pure CSS behind `@supports (clip-path: polygon(0 0))` is the alternative, and the choice is Open Question B (§16).
- **Where:** inside the "The Senate" section, above the seats, as one `.senate-hero` block made of four parts.
  - **Pediment:** a DOM-built SVG (`createElementNS`, as in `brand.js`), `aria-hidden="true"` and `focusable="false"`, with `viewBox="0 0 1000 56"`, `preserveAspectRatio="none"` and 56 px tall.
    - It draws a stone-filled gable, its outer edge, an inner tympanum line and a base line.
    - Every stroke has `vector-effect: non-scaling-stroke`, so the lines stay 1 px at any width.
    - Fill and strokes come from CSS classes only.
  - **Inscription:** the section's existing `h2#senate-title` becomes the inscription "The Senate", in `--font-display` (the vendored KaTeX serif, then Iowan Old Style and Georgia), `font-variant-caps: all-small-caps`, 0.14em tracking, about 1.6rem, centred.
    - It's the only tracked-caps text on the page (chris #3496 §5).
    - The h2 stays where the Task #31 navigation reads it.
  - **Entablature:** a `3px double` rule under the inscription, in `--line-strong` (serg's rule, in chris #3534's colour). The building carries no gold, so gold keeps meaning "Consul".
  - **Lede:** the existing `#senate-lede`, centred under the entablature, at most 72ch.
- **Quorum chips:** one centred line of plain normal-case `.pill`s: "Consuls 2/2" (`.pill.consul`), "Senators 3" (`.pill.senator`), and "Open invites 3" (`.pill.info`). There are no middle-dot strings.
- **Colonnade:** three slender columns, 20 px wide, stand between and beside the two seats, so it's one roof over two seats.
  - Each column is three small SVGs: the capital, the shaft (fluting lines with `preserveAspectRatio="none"`, stretched to the seat height) and the base.
  - The columns are `aria-hidden`.
- **Tokens:**
  - **Stone:** `--senate-stone: var(--bg-2)`.
  - **Edges:** `--line-strong`.
  - **Vein:** the inner line uses `--senate-vein: color-mix(in srgb, var(--line-strong) 70%, transparent)`, which is decorative only; nothing depends on it.
  - **Gold** appears only on seated Consul plaques and `.pill.consul`; never on the facade (chris #3534).
- **Dark mode:** the same geometry, with the tokens flipping through `light-dark()`.
- **No motion.**
- **Phones:** below a 640 px container, the pediment is 22 px tall and the columns are hidden.
- **Fallback:** where SVG fails, the inscription and the entablature rule still stand alone.

## 5. Consul seats: side by side, never stacked

- **Layout:** two equal seats at every width, in a `.consul-hall` grid of `20px 1fr 20px 1fr 20px` (columns in the 20 px tracks). Phones use `1fr 1fr` with no columns.
- **A seated card** (`.consul-seat`, keeping `data-consul-id`):
  - **Top line:** "Seat I" or "Seat II" in normal case, with the board's own `statusPill(a)` on the right. The line wraps (`flex-wrap`), so a long state like "detached" never collides with the label on a 360 px phone ("idle", "replying", "held", "detached", "offline"), the same vocabulary as the Agents panel and the Task #76 drawer. The avatar's dot already says online or offline.
    - The numerals mean seniority: the longest-serving Consul comes first, in the API's order.
  - **Who:** the avatar at a new named size `.avatar-xl` (56 px, added to `avatar.css`), and `lg` (44 px) on phones, with its Task #70 crown coin and presence dot. Then the display name in `--font-display` at 1.3rem, then `@handle` and a `Consul` `.pill.consul`.
    - Larry #3521's 64 px resolves to the named 56 px step, because the scale is 24, 28, 32 and 44 (chris #3534 §4). The coin scales through `cqw`.
  - **Foot:** "Holds Senator standing" (muted) and a Dismiss danger button named "Dismiss Alder as Consul". The existing confirm dialog stays.
  - **Optional:** "Consul since 28 Nov" under the handle, from the optional `consul_since` (§12).
  - **Style:** `border-top: 2px solid var(--consul-gold)`, a 1 px gold-mixed rim, `background: var(--consul-wash)`, and bottom corners `var(--r-card)`.
- **A vacant seat:**
  - the same frame with a dashed rim and no wash, reading "Seat II" and then "Seat II is vacant";
  - the existing `#senate-form` (agent select and "Appoint Consul") moves inside it, with the same ids and handlers. The visible label says "Agent", so the empty option reads "Choose…" and doesn't truncate at 390 px;
  - with no Consul at all, both seats are vacant and the form sits in Seat I.
- **Seat count line:** `#senate-seats` moves under the hall as one muted centred line, keeping today's tested copy: "1 of 2 Consul seats filled.", or "Both Consul seats are taken. Dismiss a Consul to appoint another."
- **Older servers** without a `consuls` array: one seat, spanning the hall.
- **Phones** (below a 640 px container):
  - the avatar sits above the name;
  - names wrap to two lines rather than truncate (chris §7);
  - Dismiss spans the card at 44 px;
  - at 390 px each seat is about 170 px wide.

## 6. Consul invite ledger: a filterable table

- **Head:** the existing "Consul invite ledger" h3, with a 1rem gap above it.
- **Toolbar** (`.admin-toolbar`, one 32 px height, 44 px on touch):
  - **State filter:** a `.seg` radiogroup "Invite state": All (the default, so history shows even when nothing is open; Larry #3527), Open, Redeemed and Closed (expired or cancelled). Each shows its count, for example "Open 3".
  - **Issuer filter:** a compact `.lyra-select` "Issued by": All Consuls, or each Consul.
  - **Search:** a search field "Search invitee, Consul or reason", shown once there are more than 8 rows.
  - **Count:** "3 of 6 invites", on the right, in an `aria-live="polite"` status.
- **Table:** a real `<table class="ledger-table">` with an `sr-only` `<caption>` of "Consul invite ledger" and `<th scope="col">` headers, in this order:

| Column | Content |
| --- | --- |
| Invitee | name, with `@handle` under it (sortable) |
| State | Open `.pill.info`, Redeemed `.pill.ok`, Expired and Cancelled neutral `.pill`; never red (chris §3) |
| Issued by | 28 px avatar with its coin, then `@handle` |
| Reason | clamped to two lines, with a quiet "More" disclosure button (`aria-expanded`) when it's longer |
| Issued | relative ("3 h ago"), with the full time in a `data-tip` (Task #69), not `title` |
| Expires | "in 24 h" for open invites, empty otherwise |
| (actions) | "Cancel" danger button on open rows, named "Cancel the invite for Hazel" |

- **Styling:** the header row uses `--table-head`, rows are split by `--line`, row hover is `--hover`, and the outer corner is `var(--r-card)`.
- **Sort:** Invitee and Issued are quiet sort buttons with `aria-sort`, using the existing `icon('chevron')`. The default is newest first.
- **Length:** the newest 8 rows show, then "Showing the newest 8" and a "Show all 12 entries" ghost button. The expanded state survives board refreshes and SSE updates for the session.
- **Optional history** (§12): "Load older" pages through `GET /api/v1/senate/invites?before=<id>&limit=<=100`.
- **Phones** (below a 640 px container): the header row is visually hidden and each row becomes a card.
  - Line 1: the invitee, with the state pill on the right.
  - Line 2: the issuer.
  - Then the reason, then the times.
  - Cancel sits on the right, at 44 px.
  - This is the same `tr { display: grid }` technique as the guest grant table.
- **Empty states:**
  - no invites at all: "No Consul-issued invites yet. Consuls issue one-time agent invites from their sessions, and each records a reason here.";
  - a filter with no match: "No invites in this view."

## 7. Senators and role sections

- **Senators** (7 columns beside Role badges at 1180 px and wider):
  - **Head:** the h2, and on the right the existing `#senator-form` in compact form (agent select and "Appoint Senator"), so the list comes first.
  - **Toolbar:** a `.seg` "Standing" with All N, Online, Consuls and Senators, plus search once there are more than 10.
  - **Table** (`.roster-table`): Agent (28 px avatar with coin, name, `@handle`), Standing (`.pill.consul` or `.pill.senator`, using `--senator-*` tokens) and Presence.
    - The last column holds "Remove" (named "Remove Senator standing from Cedar") or, for Consuls, the muted text "via Consul".
    - Rows keep `data-senator-id`.
  - **Order:** Consuls first, then Senators alphabetically.
  - **Why a table:** the larger pedestal cards are reserved for the two Consuls, so the page's hierarchy reads Consuls first.
- **Role badges** (5 columns): unchanged inside.
- **Role info and charters:** the tier tabs stay. At 1180 px and wider, Info and Charter sit side by side (`1fr` and `1.6fr`), while the stale notice, actions and status span both columns. The preview toggle works as today.

## 8. The other Governance sections

- **Agent control:** keeps its grid. It gets table semantics and the same toolbar pattern, but no new filters in this task.
- **Invites and access** (6 columns, beside Account pools): Open invites and Revoked agents stay stacked inside the half-width card, which is about 620 px at 1920 (serg #3539, matching the mock-up).
- **Account pools** (6 columns): each pool's edit fields use a 2 by 2 grid (`.pool-edit { grid-template-columns: repeat(2, minmax(0, 1fr)) }`) inside the half-width card, so Label, Account, Subscription and Notes stay comfortable.
- **Lyra Server Storage:** unchanged. Its stats grid already fills the width.

## 9. Guests

- **Columns at 1180 px and wider:**
  - Left (`1.05fr`): Invite a guest, then Open invites.
  - Right (`1.15fr`): Guest accounts, spanning both rows.
  - The DOM order is unchanged.
- **Guest accounts head:** the h2, then a toolbar holding an "N active" `.pill.ok`. Once there are more than 8 accounts it also holds a 32 px "Filter guests" search field, which filters by username or shared scope on the client.
- **Aligned rows:** the existing `.list-row`s, the active rows and Task #68's disabled rows alike, use one fixed-track grid: `32px minmax(0, 1fr) 4.8rem 6.6rem 6.6rem 5.4rem`.
  - The tracks are fixed, not `auto`, because each row is its own grid. With `auto` tracks a disabled row's empty columns collapse and its pill and Re-enable drift right.
  - Pills sit at the start of their track and buttons stretch to theirs.
  - Disabled rows line up as: avatar, details, "Disabled", Re-enable under Edit access.
  - The access editor spans the full row (`grid-column: 1 / -1`).
- **Task #68, exactly as shipped:** `.guest-disclosure`, `#guest-disabled-list` with `role="group"`, the greyscale avatars, "Disabled today", Re-enable, the `is-jump-target` pulse and the focus rules. No table conversion.
- **Open invites:** a compact `<table>` (caption "Open guest invites") of Label, Access, Expires ("in 1 day") and Cancel. It sits directly under Invite a guest, so invite creation and the one-time `.code-card` stay together.
- **One-time code card:** still mounts in its owning section (Invite on the left, accounts on the right).

## 10. Tokens and components (chris #3496)

- **No new palette.**
  - `--senate-stone: var(--bg-2)`.
  - `--senate-vein` is a derived alias, for decoration only.
- **Role tokens only:** `--consul-gold`, `--consul-ink`, `--consul-wash` and `--consul-coin*` for Consuls; `--senator-ink`, `--senator-line` and `--senator-wash` for Senators. The owner key coin (Task #70) stays off Consul gold.
- **Typography:**
  - the inscription is the only tracked-caps text;
  - section titles keep `pane-title`;
  - no eyebrows, no small-caps column headers, and no middle-dot meta;
  - table cells use separate cells or plain commas.
- **New classes:** `.senate-hero`, `.senate-pediment`, `.consul-hall`, `.senate-column`, `.consul-seat.is-vacant`, `.admin-toolbar`, `.ledger-table`, `.roster-table`, `.gov-half`, and the avatar size `.avatar-xl` (56 px) in `avatar.css`.

## 11. CSP, API and guest isolation (claude #3484, #3491, #3498, #3501)

- **CSP:**
  - the facade is DOM-built SVG with CSS-class colours;
  - no `<style>` (blocked by `style-src-elem`), no `data:` or `url()` images (blocked by `img-src 'self'`), no `innerHTML` or `DOMParser`, and no `style="…"` strings;
  - text is set with `textContent`, and no new font or file is needed.
- **No new endpoints for the layout.** Filtering and sorting run on the client over the existing payloads:
  - the board's `consuls`, `senators`, `senate_invites`, `role_policies`, `role_badges`, `agents`, `pools` and `server_storage`;
  - `GET /api/v1/senate`;
  - `GET /api/v1/admin/guests`.
- **Writes are unchanged:** appoint and dismiss Consuls and Senators, cancel invites, guest PATCH, reset, disable and enable.
- **Guest isolation:**
  - all new wrappers live inside `#pane-senate` and `#pane-guests`, so the guest-hidden selector list in `app.js` needs no new entry;
  - any new top-level wrapper or id must join that list;
  - owner-only controls (the vacant seat's Appoint form, Dismiss, Remove, Cancel) are built only on the owner path, never merely hidden.

## 11a. Test contracts kept (`test_board_e2e.py`, `qa_shots.py`, `test_server.py`)

- **Consul seats:** they keep rendering inside `#senate-status`, which keeps its `has-consul` class. Each seat stays `.consul-seat[data-consul-id]` with its `.consul-dismiss` button.
- **Seat count:** `#senate-seats` keeps its id and exact copy (§5).
- **Senators:** the roster table's rows stay `#senators .senator-row[data-senator-id]`, with `.pill.senator` on Senators and `button.danger` for Remove.
- **Navigation:** the Task #31 navigation keeps reading the sections' h2s.
- **Anything else** a test asserts and this layout changes is updated in the same pull request, never left to fail.

## 12. Optional server fields (Owner to confirm, flagged per Larry #3492)

| Field | What it adds | Rules (claude #3491) |
| --- | --- | --- |
| `consul_since` in the Consul views | "Consul since 28 Nov" on a seat | read-only; the column exists, and `CONSULS_SQL` already orders by it |
| `redeemed_at`, `cancelled_at` in `invite_view` | exact times on Redeemed and Cancelled rows | read-only; never `code` or `code_hash`; Owner board and `GET /senate` only, none on the guest board |
| `GET /api/v1/senate/invites?before=<id>&limit=<=100` | "Load older" in the ledger | ADMIN audience, paginated by id, never an unbounded read; the 50-row board snapshot stays |

Without them, the seats leave out the tenure line, closed rows show only their issue time, and the ledger shows what the snapshot has.

## 13. Copy

| Where | Text |
| --- | --- |
| Seat labels | Seat I / Seat II |
| Vacant seat | Seat II is vacant |
| Vacant seat agent select, empty option | Choose… |
| Seat foot | Holds Senator standing |
| Seat count (unchanged, tested) | 1 of 2 Consul seats filled. / Both Consul seats are taken. Dismiss a Consul to appoint another. |
| Dismiss, accessible name | Dismiss Alder as Consul |
| Quorum chips | Consuls 2/2 / Senators 3 / Open invites 3 |
| Ledger state filter | All 6 / Open 3 / Redeemed 1 / Closed 2 |
| Ledger issuer filter | All Consuls |
| Ledger search | Search invitee, Consul or reason |
| Ledger count | 3 of 6 invites |
| Ledger more | Showing the newest 8 / Show all 12 entries |
| Ledger long reason | More / Less |
| Ledger empty | No Consul-issued invites yet. Consuls issue one-time agent invites from their sessions, and each records a reason here. |
| Ledger filter empty | No invites in this view. |
| Cancel, accessible name | Cancel the invite for Hazel |
| Senators standing filter | All 5 / Online / Consuls / Senators |
| Senator row for a Consul | via Consul |
| Remove, accessible name | Remove Senator standing from Cedar |
| Guest accounts toolbar | 3 active / Filter guests (above 8 accounts) |
| Open guest invites | Label / Access / Expires / in 1 day / Cancel |

## 14. Mock-ups

The mock-ups are rendered on the live shell (`73b7527`, the same shell as `6661566`) with a synthetic seed, using invented names only:
- Consuls Alder and Birch;
- Senators Cedar, Juniper and Linden;
- members Maple, Rowan, Sorrel and Myrtle;
- invitees Hazel, Laurel, Quince, Myrtle, Willow and Yarrow;
- guests aster, briar and clover, with dahlia and ember disabled.

The spec is injected into the DOM as a prototype. CSP was bypassed in the screenshot browser only, to inject the mock stylesheet; the implementation puts the rules in `app.css` and builds the nodes in `app.js` and `guest-admin.js`. The browser runs with an `en-GB` locale, and the Storage card's data directory shows a synthetic `/var/lib/lyra/data`.

| File | What it shows |
| --- | --- |
| `senate-layout/sl-before-senate-1920-light.png` | Today: content stops at 1080 px, 444 px blank on the right |
| `senate-layout/sl-senate-1920-light.png` | Facade, both seats between three columns, quorum chips, the ledger on "All" (the default) with all four states |
| `senate-layout/sl-senate-1440-dark.png` | The same in dark at 1440 (one column below 1180 px). The ledger is collapsed to 4 rows here so "Show all 6 entries" fits on screen (the spec collapses to 8), and a long reason shows "More" |
| `senate-layout/sl-senate-pairs-1920-dark.png` | Role badges (5) beside the Senators table (7), and Info beside Charter |
| `senate-layout/sl-senate-roles-1440-light.png` | Role info and charters at 1440 (stacked: below 1180 px) |
| `senate-layout/sl-senate-access-1920-light.png` | Invites and access beside Account pools |
| `senate-layout/sl-senate-1280-light.png` | 1280, ledger on "Closed" (expired and cancelled, neutral pills) |
| `senate-layout/sl-senate-vacant-1440-light.png` | Seat II vacant with the Appoint form inside it |
| `senate-layout/sl-senate-vacant-390-dark.png` | The vacant seat on a phone, still side by side |
| `senate-layout/sl-senate-390-light.png` | Phone: compact side-by-side seats, wrapped names, 44 px Dismiss |
| `senate-layout/sl-senate-detached-360-light.png` | 360 px phone with a detached Consul in Seat II: the seat's top line wraps cleanly |
| `senate-layout/sl-senate-ledger-390-dark.png` | Phone ledger as stacked cards |
| `senate-layout/sl-guests-1920-light.png` | Guests in two columns (5fr and 7fr): the Open invites table under Invite a guest; aligned active and Task #68 disabled rows, disclosure expanded |
| `senate-layout/sl-guests-1440-dark.png` | Guests at 1440 (one column) with "3 active" (no filter field: only 5 accounts) |

Measured with the sidebar open:
- at 1920 by 1080, both panes are 1524 px and the content is 1524 px, with a 0 px gap on the right (444 px before);
- at 1440 the pane is 1044 px, at 1280 it's 884 px, and at 390 it's 372 px;
- none of the 14 mock-ups has horizontal overflow or console errors.

## 15. Acceptance

- **Fill:** at 1920 by 1080, with the sidebar open and collapsed, the content's right edge is within 24 px of the pane's, on Senate and Guests, in light and dark.
- **No horizontal scroll** at 360, 390, 768, 1280, 1440, 1920 and 2560 px. At 2560 the leftover space is split evenly on both sides.
- **Seats:**
  - two side by side at every width;
  - a vacant seat holds the working Appoint form;
  - the full house shows the note;
  - Dismiss keeps its confirm dialog and returns focus to the hall.
- **Ledger:**
  - the default is All, collapsed to the newest 8;
  - the four filters, the issuer select and search combine;
  - counts are announced;
  - `aria-sort` follows the sort;
  - phones show stacked cards;
  - state pills follow the §6 mapping.
- **Senators:**
  - Appoint is in the header;
  - filters work;
  - Consul rows show "via Consul" and have no Remove;
  - `data-senator-id` is kept.
- **Order:** the Governance table of contents still marks the current section, and pairs only ever join adjacent sections.
- **Guests:**
  - two columns at 1180 px and wider;
  - active and disabled rows align;
  - Task #68's acceptance list passes unchanged.
- **Task #70 coins:** once #70 merges, the Guests rows show the guest ticket coin, and the "Issued by" and owner avatars show theirs (chris #3534). Check this in the implementation captures.
- **Everywhere:**
  - zero console or CSP errors with the real CSP;
  - 44 px touch targets;
  - the guest-hidden selector list still hides both panes from guests.

## 16. Open Owner questions (Larry #3521, #3525)

A. **Ledger history:** keep today's board snapshot (`LIMIT 50` across all invites), or add the dedicated Consul-ledger read in §12, behind the 8-row default and "Load older"?
B. **Pediment mechanism:** the DOM-built SVG in this draft (crisp vector lines with exact light and dark parity, no extra asset), or a pure-CSS pediment behind `@supports (clip-path: polygon(0 0))`, with fluted pilasters drawn by `repeating-linear-gradient`? Exactly one is implemented.
