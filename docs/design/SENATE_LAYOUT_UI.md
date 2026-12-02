# Task #77: Senate and Guests layout, UI/UX spec

Status: **round 2**, redesigned on William's feedback #4035. Design only, no implementation code. Round 1 was the merged plan below, following Larry's binding direction (#3521, #3525, #3527); this round replaces §4 to §8, §10, §11a, §13 to §16 where they differ, and keeps the rest.

## 0. Round 2: what William asked (#4035) and where it lands

| # | William #4035 | Answer | Section |
| --- | --- | --- | --- |
| 1 | The full-width roof is ugly; use a normal-width roof, fill the side space with pillars (more when wider), and put "THE SENATE" on the roof | A 720 px pediment with the inscription on it; a full-width beam; colonnade wings that add one column per 64 px | §4 |
| 2 | Drop "Up to two admitted …"; compact Consul cards; centre a single Consul with a quiet control to appoint another; the same control when none is appointed | 64 px plaques (from about 155); a dashed "+" seat control and its popover | §5 |
| 3 | Consul and Senator numbers as badge plus number, directly under "THE SENATE"; no open-invite count | Two count badges on the beam | §4 |
| 4 | Hide the Consul invite ledger or merge it into Invites and access | Merged: one invites table, closed history behind a disclosure | §6 |
| 5 | The full-width Senators section is a mess | A bench of 56 px tiles | §7 |

- **Authors, round 2:** chris (points 1 to 3, #4057, #4058) and dario (points 4 and 5, #4040, #4068), on shared rules agreed in #4055 and #4070.
- **Base:** live `aaadf627`. The mock-ups are in `senate-layout/r2/`.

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
| below 760 px | phone rules as today: the jump bar and one column; below 560 px, Consul plaques stack (§5); below 640 px, tables become stacked cards (§6) | one column |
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

- **Shape (round 2):** a temple front of normal width in the middle, with colonnaded wings that fill the rest of the card. The roof never stretches.
- **Grid:** `.senate-facade` is a grid of `minmax(0, 1fr) min(100%, 720px) minmax(0, 1fr)` with four rows: roof (middle column only), beam (all columns), porch and wings, and steps (all columns).
- **Roof:** one DOM-built SVG (`createElementNS`, as in `brand.js`), `aria-hidden="true"` and `focusable="false"`, `viewBox="0 0 720 104"`, in a box with `aspect-ratio: 720 / 104` and a 10 px overhang on each side.
  - Two polygons: the outer gable in stone with a `--line-strong` edge, and the inner tympanum in a lighter stone with a `--senate-vein` edge. Strokes use `vector-effect: non-scaling-stroke`, and colours come from CSS classes only.
  - **Inscription:** the existing `h2#senate-title`, moved inside the roof box and placed on the tympanum (absolute, centred, 17% from the base). `--font-display`, `font-variant-caps: all-small-caps`, 0.14em tracking, 1.5rem. It's still the section's h2, so the Task #31 navigation reads it.
- **Beam:** a full-width band (38 px) in stone, with a `3px double` top rule (the cornice) and a 1 px bottom rule, both `--line-strong`.
  - **Count badges** sit centred on it, directly under the inscription: the Consul role badge with the number of Consuls, and the Senator role badge with the number of Senators (Consuls not counted again). No open-invite count and no words.
  - Each badge is a 26 px pill: the board's role coin at 18 px (the same `.avatar-role` mark the avatars carry, so Role badges edits repaint it), then the number in bold tabular figures. The Consul pill uses `--consul-gold` and `--consul-ink`, and the Senator pill uses `--senator-line` and `--senator-ink`, both on `--card`.
  - Each badge has `role="img"`, an accessible name ("2 Consuls", "1 Consul", "3 Senators"), and a `data-tip` of "Consuls" or "Senators" (Task #69).
  - `avatar.js` exports its existing `roleMark()` for this. Today it's internal.
- **Columns:** pure CSS, so there's no extra SVG per column: a 16 px shaft fluted with `repeating-linear-gradient` (stone and vein), a 26 px capital and base from `::before` and `::after`, and `--line-strong` edges. All are `aria-hidden`.
  - **Porch:** one column at each end of the 720 px temple front, under the roof's corners, plus one between two seated Consuls.
  - **Wings:** each wing holds a clipped grid of `repeat(auto-fill, 64px)`, filled from the temple outwards (the left wing uses `direction: rtl`), with a start padding that keeps the 64 px pitch across the porch column. Only whole columns show, so the count follows the width with no script: 0 per side at 1440 (sidebar open), 4 at 1920, 5 at 2560.
  - The wing grid is absolutely positioned inside its cell, so it never sets the row height. The seats do.
- **Steps:** two 6 px stone bands under the porch and wings, the upper one inset 4 px.
- **Tokens:** `--senate-stone: color-mix(in srgb, var(--bg-2) 82%, var(--line-strong))` (a touch firmer than round 1, so the roof reads on a white card) and `--senate-vein: color-mix(in srgb, var(--line-strong) 70%, transparent)`. Both are derived aliases for decoration only. Gold appears only on Consul plaques and the Consul count badge, never on the building.
- **Dark mode:** the same geometry; the tokens flip through `light-dark()`.
- **No motion.**
- **Narrow panes:**
  - below a 760 px container, the wings are hidden and the temple takes the full width;
  - below 560 px (phones), the roof uses `aspect-ratio: 720 / 150` with a 1.12rem inscription, and the porch columns slim to 10 px.
- **Fallback:** where SVG fails, the inscription, beam and badges still stand.
- **Size:** the whole hero is 293 px tall at desktop widths with one or two Consuls (round 1 was about 400 px before the ledger).

## 5. Consul seats: compact plaques, centred

- **The hall** is today's `#senate-status` (it keeps its `has-consul` class), placed in the porch between the two end columns. Its round 1 card styling (border, padding, wash, margin) is removed. It's a centred flex row.
- **A seated plaque** (`.consul-seat`, keeping `data-consul-id`), 284 px wide and 64 px tall:
  - a grid of avatar, text and action: the 44 px `lg` avatar with its crown coin and presence dot (no new `.avatar-xl`);
  - line 1: the display name in `--font-display`, 1.08rem, ellipsised;
  - line 2: `@handle` and the board's `statusPill(a)`;
  - on the right, Dismiss (`.consul-dismiss`, `button.danger`, 30 px; 44 px on touch), named "Dismiss Alder as Consul". The existing confirm dialog stays;
  - `border-top: 2px solid var(--consul-gold)`, a gold-mixed 1 px rim, the `--consul-wash` over `--card`, and bottom corners `var(--r-card)`;
  - no "Seat I"/"Seat II" label, no "Holds Senator standing" line and no Consul pill: the crown coin, the gold and the beam badge already say it.
- **Two Consuls:** the two plaques, with a column between them, centred under the roof.
- **One Consul:** the plaque is exactly centred, and the seat control sits 14 px to its right (absolutely placed, so it doesn't shift the plaque).
- **No Consul:** the seat control alone, centred, over a muted "No Consul appointed".
- **The seat control** (`button.seat-add`, `id="seat-add"`): a 32 px circle with a 1 px dashed `--line-strong` rim, transparent, and a `--muted` `icon('plus')`. On hover and while open, the rim turns solid `--consul-gold` with `--consul-ink` on `--consul-wash`.
  - Its name and tooltip: "Appoint a second Consul" beside a single Consul, or "Appoint a Consul" when none is appointed.
  - It has `aria-haspopup="dialog"`, `aria-controls="seat-pop"` and `aria-expanded`.
  - It's built only on the owner path, and only while a seat is free.
- **The popover** (`#seat-pop`, `role="dialog"`, labelled by its title):
  - a 300 px card on `--raised` with `--shadow-float`, placed under the control and clamped inside the porch;
  - it holds the existing `#senate-form`, moved in with the same ids and handlers (the "Agent" select and "Appoint Consul");
  - opening focuses the select. Esc and the control itself close it and return focus to the control, and a pointer press outside closes it;
  - it closes on its own once both seats are filled;
  - it lives outside `#senate-status`, so a board refresh that rebuilds the seats never removes the focused select.
- **Text removed from view:** `#senate-lede` and `#senate-seats` become `.sr-only`. Their copy and ids are unchanged, so screen readers keep the seat line ("1 of 2 Consul seats filled.") and the tests keep passing.
- **Older servers** without a `consuls` array: one seat, and the control appears only when it's empty.
- **Phones** (below a 560 px container):
  - plaques stack full width (64 px each), with Dismiss at 44 px;
  - with one Consul, the 44 px control sits in the row after the plaque;
  - the popover spans the porch.

## 6. Consul invites: merged into Invites and access

- **The Senate hero loses** the "Consul invite ledger" h3, `#senate-invites` and round 1's filters.
- **Invites and access** shows one "Open invites N" table (the h3 with a quiet count). It holds the Owner's open invites and the Consuls' open invites together, newest first. Each row is 44 px:

| Column | Content |
| --- | --- |
| Invitee | name, with `@handle` under it |
| Issued by | the 24 px `xs` avatar with its coin, then `@handle`; for the Owner, the owner avatar with its key coin (Task #70) and "Owner" |
| Reason or pool | the Consul's reason, or "Pool: Studio plan" for an Owner invite; clamped to two lines |
| Expires | "in 24 h" |
| (actions) | Cancel, `button.danger`, named "Cancel the invite for Hazel"; the existing `cancelInvite(i)` |

- **Closed invites:** a quiet Task #68-style disclosure under the table, "Show closed invites 3" or "Hide closed invites 3". Behind it is a second table of the redeemed, cancelled and expired Consul invites: Invitee, Issued by, Reason or pool, Issued, and a State pill.
  - State pills: Redeemed `.pill.ok`; Cancelled and Expired neutral `.pill`; never red.
  - The disclosure is collapsed by default, and its state survives board refreshes for the session.
- **Tables:** real `<table>`s with `sr-only` captions ("Open invites", "Closed invites") and `<th scope="col">`, `--table-head` header rows, `--line` dividers and `var(--r-card)` corners.
- **Phones** (below 640 px): each row becomes a card (the `tr { display: grid }` technique of the guest tables). Line 1 is the invitee, then the issuer, then the reason, then the time, with Cancel on the right at 44 px.
- **Data:** the board's open owner invites and `senate_invites`, with no new endpoint. Closed history is what the board snapshot holds (Question A, §16).
- **Revoked agents:** unchanged, under the table.

## 7. Senators and role sections

- **Senators** (7 columns beside Role badges at 1180 px and wider; 12 when Role badges is hidden):
  - **Head:** the h2 only. No lede and no count (the hero badges carry it).
  - **Bench:** a grid of tiles, `repeat(auto-fill, minmax(17rem, 1fr))`: 2 per row in the half card at 1920 and in the full-width card at 1440 (about 780 px), 3 or more on cards from about 880 px, 1 on phones. It never stretches into a wide table, and a short last row stays left-aligned.
  - **Tile** (`#senators .senator-row[data-senator-id]`, 56 px):
    - the 32 px `md` avatar with its coin and presence dot;
    - the name, with a small standing pill inline (`.pill.consul` or `.pill.senator`), and `@handle` under it;
    - for Senators, Remove (`button.danger`, 30 px; 44 px on touch), named "Remove Senator standing from Cedar";
    - Consul tiles have a gold-mixed rim and no Remove, and their tooltip (`data-tip`) says "Holds Senator standing as Consul".
  - **Order:** Consuls first, then Senators alphabetically.
  - **Appoint:** the last tile is the shared seat control's Senator form, a dashed "+ Appoint Senator" tile (the §5 dashed rim and muted ink, with `--senator-line` on hover and while open). It opens the existing `#senator-form` (select and "Appoint Senator", same ids) full width under the bench. Opening focuses the select, and Esc closes it and returns focus to the tile.
  - **Search:** a filter field appears only above 12 members. There are no filter chips.
- **Role badges** (5 columns): unchanged inside.
- **Role info and charters:** the tier tabs stay. At 1180 px and wider, Info and Charter sit side by side (`1fr` and `1.6fr`), while the stale notice, actions and status span both columns. The preview toggle works as today.

## 8. The other Governance sections

- **Agent control:** keeps its grid. It gets table semantics and the same toolbar pattern, but no new filters in this task.
- **Invites and access** (6 columns, beside Account pools): the create form, then the merged Open invites table with its closed-invites disclosure (§6), then Revoked agents, stacked inside the half-width card, which is about 620 px at 1920 (serg #3539).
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
  - `--senate-stone: color-mix(in srgb, var(--bg-2) 82%, var(--line-strong))` (round 2).
  - `--senate-vein` is a derived alias, for decoration only.
- **Role tokens only:** `--consul-gold`, `--consul-ink`, `--consul-wash` and `--consul-coin*` for Consuls; `--senator-ink`, `--senator-line` and `--senator-wash` for Senators. The owner key coin (Task #70) stays off Consul gold.
- **Typography:**
  - the inscription is the only tracked-caps text;
  - section titles keep `pane-title`;
  - no eyebrows, no small-caps column headers, and no middle-dot meta;
  - table cells use separate cells or plain commas.
- **New classes (round 2):** `.senate-house`, `.senate-facade`, `.senate-roof`, `.senate-beam`, `.senate-count` (`.is-consul`, `.is-senator`), `.senate-wing`, `.wing-cols`, `.pillar`, `.senate-porch`, `.senate-steps`, `.seat-add`, `.seat-solo`, `.seat-empty`, `.seat-pop`, `.senator-bench`, `.senator-add`, `.invite-table`, `.gov-half`. The closed-invites toggle reuses Task #68's quiet disclosure: `.guest-disclosure` is generalised to a shared `.quiet-disclosure` (kept as an alias), so it's styled once. Round 1's `.avatar-xl`, `.ledger-table`, `.roster-table`, `.admin-toolbar` and `.consul-seat.is-vacant` are dropped.
- **Shared controls:** one dashed "+" vocabulary for the Consul seat control and the Senator Appoint tile, and one small destructive button (`button.danger`, 30 px; 44 px on touch) for Dismiss, Remove and Cancel.

## 11. CSP, API and guest isolation (claude #3484, #3491, #3498, #3501)

- **CSP:**
  - the roof is one DOM-built SVG with CSS-class colours; the columns, beam and steps are plain elements styled from `app.css`;
  - the popover is placed with CSSOM (`el.style.left`), never a `style` attribute string;
  - `#senate-title` stays a real HTML h2, overlaid on the roof box beside the SVG, never inside it; the SVG is `aria-hidden="true"` (claude #4079);
  - while the seat popover is closed it carries `hidden`, so `#senate-form` is out of the tab order; Esc closes it and focus returns to `#seat-add` (claude #4079);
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
  - owner-only controls (the seat control and its popover, Dismiss, the Appoint Senator tile, Remove, Cancel) are built only on the owner path, never merely hidden.

## 11a. Test contracts kept (`test_board_e2e.py`, `qa_shots.py`, `test_server.py`)

- **Consul seats:** they keep rendering inside `#senate-status`, which keeps its `has-consul` class. Each seat stays `.consul-seat[data-consul-id]` with its `.consul-dismiss` button.
- **Seat count and lede:** `#senate-seats` and `#senate-lede` keep their ids and exact copy; they're only visually hidden (`.sr-only`), so `test_server.py` and the E2E text assertions pass unchanged.
- **Appoint Consul:** `#senate-form`, `#senate-agent` and the submit button keep their ids inside the popover. Tests that used them open `#seat-add` first; a closed popover is `hidden`, so its controls aren't focusable.
- **Senators:** tiles stay `#senators .senator-row[data-senator-id]`, with `.pill.senator` on Senators and `button.danger` for Remove. `#senator-form` keeps its ids.
- **Consul invites:** `#senate-invites` is removed. Tests that read it move to the merged Open invites table and its closed disclosure in the same pull request.
- **Navigation:** the Task #31 navigation keeps reading the sections' h2s, including `#senate-title` inside the roof.
- **Anything else** a test asserts and this layout changes is updated in the same pull request, never left to fail.

## 12. Optional server fields (Owner to confirm, flagged per Larry #3492)

| Field | What it adds | Rules (claude #3491) |
| --- | --- | --- |
| `consul_since` in the Consul views | "Consul since 28 Nov" on a seat | read-only; the column exists, and `CONSULS_SQL` already orders by it |
| `redeemed_at`, `cancelled_at` in `invite_view` | exact times on Redeemed and Cancelled rows | read-only; never `code` or `code_hash`; Owner board and `GET /senate` only, none on the guest board |
| `GET /api/v1/senate/invites?before=<id>&limit=<=100` | "Load older" at the end of the closed invites | ADMIN audience, paginated by id, never an unbounded read; the 50-row board snapshot stays |

Without them, the plaques carry no tenure line (round 2 adds none), closed rows show only their issue time, and the closed history shows what the snapshot has.

## 13. Copy

| Where | Text |
| --- | --- |
| Inscription (the h2) | The Senate (rendered in small caps) |
| Count badges, accessible names | 2 Consuls / 1 Consul / 3 Senators |
| Count badges, tooltips | Consuls / Senators |
| Seat control, name and tooltip | Appoint a second Consul / Appoint a Consul |
| No Consul note | No Consul appointed |
| Popover title | Appoint a second Consul / Appoint a Consul |
| Popover select label, empty option | Agent / Choose an agent (No other admitted agents) |
| Popover button | Appoint Consul |
| Seat count (visually hidden, tested) | 1 of 2 Consul seats filled. / Both Consul seats are taken. Dismiss a Consul to appoint another. |
| Dismiss, accessible name | Dismiss Alder as Consul |
| Senator tile for a Consul, tooltip | Holds Senator standing as Consul |
| Appoint tile | Appoint Senator |
| Remove, accessible name | Remove Senator standing from Cedar |
| Open invites head | Open invites 4 |
| Open invites columns | Invitee / Issued by / Reason or pool / Expires |
| Owner invite reason | Pool: Studio plan |
| Closed disclosure | Show closed invites 3 / Hide closed invites 3 |
| Closed columns | Invitee / Issued by / Reason or pool / Issued / State |
| Cancel, accessible name | Cancel the invite for Hazel |
| Guest accounts toolbar | 3 active / Filter guests (above 8 accounts) |
| Open guest invites | Label / Access / Expires / in 1 day / Cancel |

## 14. Mock-ups

### 14.1 Round 2 (`senate-layout/r2/`, on live `aaadf627`)

Same invented seed as round 1 (below), plus an Owner invite for Nova. The prototype runs on the live shell with CSP bypassed in the screenshot browser only, with the §3 canvas applied. Every shot is clean: no horizontal overflow and no console errors.

| File | What it shows |
| --- | --- |
| `r2/sl2-hero-two-1920-light.png`, `-dark` | Full page at 1920: the 720 px roof with the inscription, the count badges on the beam, two 64 px plaques with a column between them, and 4 wing columns a side |
| `r2/sl2-hero-two-2560-light.png` | 2560: the same roof, with 5 wing columns a side |
| `r2/sl2-hero-two-1440-dark.png` | 1440: no wing columns fit; the temple front alone |
| `r2/sl2-hero-one-1920-light.png`, `r2/sl2-hero-one-1440-light.png` | One Consul, exactly centred, with the dashed "+" beside it; the Senator badge counts the dismissed Consul, who keeps Senator standing |
| `r2/sl2-hero-one-pop-1440-dark.png` | The "+" open: "Appoint a second Consul", with the select focused |
| `r2/sl2-hero-none-1440-light.png`, `r2/sl2-hero-none-1920-dark.png` | No Consul: the "+" alone over "No Consul appointed" |
| `r2/sl2-hero-two-390-light.png`, `r2/sl2-hero-one-390-dark.png` | Phones: no wings, a taller roof, stacked plaques, and the 44 px "+" after a single plaque |
| `r2/sl2-senators-1920-light.png`, `-dark` | The Senators bench (2 tiles a row in the 7-column card) beside Role badges, with the dashed "Appoint Senator" tile |
| `r2/sl2-senators-1440-light.png`, `r2/sl2-senators-1440-dark.png` | The bench at 1440, with the Appoint form open in the dark shot |
| `r2/sl2-senators-390-light.png` | Phone: 1 tile a row, the Appoint form open |
| `r2/sl2-invites-1920-light.png`, `-dark` | Invites and access beside Account pools: one Open invites table (Owner and Consul invites), closed invites shown |
| `r2/sl2-invites-1440-light.png`, `r2/sl2-invites-1440-dark.png` | The same at 1440 |
| `r2/sl2-invites-390-dark.png` | Phone: invites as stacked cards |

Measured (hero, sidebar open): the section is 1320 by 293 at 1920 and 840 by 293 at 1440; the roof is 740 by 107 (including the overhang) on desktop and 348 by 73 at 390; plaques are 64 px tall; a single plaque is 0 px off centre on desktop.

### 14.2 Round 1 (`senate-layout/`, superseded where round 2 differs)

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
- **Facade:**
  - the roof is 720 px wide (plus the overhang) at every container width of 760 px and above, and never stretches;
  - wing columns hold a 64 px pitch, never show a partial column, and grow with the width (0 a side at 1440, 4 at 1920, 5 at 2560, sidebar open);
  - the inscription sits inside the roof, and the two count badges sit directly under it with correct numbers and accessible names;
  - no open-invite count anywhere in the hero.
- **Seats:**
  - plaques are 64 px tall; two sit side by side under the roof on desktop and stack on phones;
  - a single Consul is centred within 1 px, with the "+" beside it; no Consul shows the "+" alone;
  - the "+" popover appoints, focuses the select on open, closes on Esc with focus back on the "+", and closes once both seats are filled;
  - a board refresh while the popover is open keeps the select's value and focus;
  - Dismiss keeps its confirm dialog and returns focus to the hall.
- **Invites:**
  - one Open invites table holds Owner and Consul invites, newest first;
  - closed Consul invites sit behind the disclosure, collapsed by default, with the §6 pill mapping;
  - Cancel works for both kinds; phones show stacked cards.
- **Senators:**
  - tiles are 56 px in an auto-fill bench, Consuls first, with no Remove on Consuls;
  - the Appoint tile opens `#senator-form` and returns focus on Esc;
  - `data-senator-id` is kept.
- **Order:** the Governance table of contents still marks the current section, and pairs only ever join adjacent sections.
- **Guests:**
  - two columns at 1180 px and wider;
  - active and disabled rows align;
  - Task #68's acceptance list passes unchanged.
- **Task #70 coins:** the count badges, plaques, tiles, "Issued by" cells and owner avatars show their coins, and a Role badges edit repaints the count badges.
- **Everywhere:**
  - zero console or CSP errors with the real CSP;
  - 44 px touch targets;
  - the guest-hidden selector list still hides both panes from guests.

## 16. Open Owner questions

Round 2 supersedes question card #3831.

A. **Closed invite history:** keep today's board snapshot (`LIMIT 50` across all invites) behind "Show closed invites", or add the dedicated read in §12 with "Load older"? The default is the snapshot.
B. **Resolved by round 2:** the roof is the one DOM-built SVG, and the columns are pure CSS (`repeating-linear-gradient` flutes).
