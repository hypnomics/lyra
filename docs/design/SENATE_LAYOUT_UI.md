# Task #77: Senate and Guests layout, UI/UX spec

Status: **round 6**: smooth limestone, William's pick (#4260) among three stones shown after he rejected the veined marble (#4222). Rounds 5.1 (#4186), 4 (#4156), 3 (#4103) and 2 (#4035) are kept where round 6 doesn't change them. Design only, no implementation code. Round 1 was the merged plan, following Larry's binding direction (#3521, #3525, #3527).

## 0. What William asked, and where it lands

### 0.000 Round 6 (#4222, #4260)

| # | William | Answer | Section |
| --- | --- | --- | --- |
| 1 | #4222: the marble texture is too ugly; use a new design | Three stones rendered on the same building, travertine, smooth limestone and sandstone (#4248, #4249); William chose **smooth limestone** (#4260) | §4.5 |

- **Author, round 6:** chris (this commit).
- **Cost, measured** (1920 by 1080, headless Chrome): building takes 13 to 23 ms once; the drift costs 0.02% to 0.07% of one core. The scroll test (§15) dropped 0 frames at 1920 and 390.

### 0.00 Round 5 (#4178)

| # | William #4178 | Answer | Section |
| --- | --- | --- | --- |
| 1 | Make all materials realistic, for example textures on the Senate building | Procedural veined marble (thin, wandering veins, soft clouding and grain) on the roof, beam, columns and steps; ashlar masonry with mortar joints on the cella wall; weathering at the column feet and under the capitals | §4.5 |

- **Author, round 5:** chris (#4188, this commit).
- **Cost, measured** (1920 by 1080, headless Chrome, main thread): building the scene with all textures takes 12 to 34 ms once; with the drift running, main-thread time over 10 s stays at 0.03% to 0.04% of one core. The textures are static, so the drift never repaints them.

### 0.0 Round 4 (#4156)

| # | William #4156 | Answer | Section |
| --- | --- | --- | --- |
| 1 | With one Consul, add columns to fill the blank porch on the left and right | Porch fills: evenly spaced columns on both sides of the hall, only where whole columns fit (2 a side with one Consul, 4 with none, 0 with two) | §4.2 |
| 2 | Too cartoon; make the scene more real, with a realistic sky and moving clouds, without loading the browser | A layered sky gradient with sun haze; procedural, lit clouds (SVG fractal noise) drawn once and drifted by a compositor-only transform; a finer star field; light and shadow on the marble | §4.1, §4.2 |

- **Author, round 4:** chris (#4157, this commit).
- **Cost, measured** (1920 by 1080, headless Chrome, main thread): building the scene takes 23 to 29 ms once; with the drift running, main-thread time over 10 s is 0.04% to 0.10% of one core, the same as with motion off, with no layout or style work.

### 0.1 Round 3 (#4103)

| # | William #4103 | Answer | Section |
| --- | --- | --- | --- |
| 1 | Fully redesign the Senate style; the roof follows the theme: a dark sky with stars in dark, a blue sky with clouds in light | A full-bleed sky scene behind a shaded marble temple; clouds and stars drawn once and switched by `light-dark()`, so the theme toggle flips them with no script | §4 |
| 2 | Cancel the Role badges panel; edit a role badge by clicking its badge under "THE SENATE" | The two count badges are buttons that open a badge editor popover; the Role badges section is removed | §4a |

- **Author, round 3:** chris (#4104, this commit). Dario's §6 and §7 stand; §7's bench now spans the full row.

### 0.2 Round 2 (#4035)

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
- **Width:** `.admin-wrap` becomes `width: 100%; max-width: min(100%, 2000px); margin-inline: auto; padding-inline: clamp(.75rem, 1.8vw, 1.5rem)`.
  - The cap was 1,680 px in round 1; QA on the build (Jobs #4670) found it left 131 px blank at 1920 with the sidebar collapsed, against §15. It's now 2,000 px (chris, after claude #4672).
  - Measured panes (sidebar open / collapsed): 1524 / 1896 at 1920, 1652 / 2024 at 2048, 2164 / 2536 at 2560. So 1920 fills to the padding in both states, and at 2560 the leftover space is split evenly on both sides in both states.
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
  - Each section spans all 12 columns, except one adjacent pair: Invites and access (6) beside Account pools (6). Round 3 removes Role badges, so Senators spans 12.
- **Implementation note:** add classes to those four sections in `index.html` (for example `gov-half`) rather than `:has()` selectors.

## 4. The Senate House scene (the one bold element)

- **Shape:** a full-bleed scene filling the top card edge to edge: a sky, a marble temple front of normal width in the middle, colonnaded wings standing against the sky on both sides, steps and a paved plaza along the bottom. The roof never stretches.
- **Structure:** `section.admin-section.senate-house` (padding 0, `container-type: inline-size`) holds, in order:
  - `h2#senate-title`, still the section's first child, so Task #31's `:scope > h2` navigation and screen readers read a real h2. It's set over the roof by position, not inside the SVG (claude #4079);
  - the visually hidden `#senate-lede` and `#senate-seats`;
  - `.senate-scene`, which holds the sky layer and the facade;
  - `#senate-error`, shown only when it has text.
- **Geometry tokens (on `.senate-house`):** `--temple: min(100cqw - 2rem, 720px)` and `--roof-h: calc((var(--temple) + 20px) * 120 / 720)`. The h2 sits at `top: calc(var(--scene-pad) + var(--roof-h) * .58)`, which keeps it on the tympanum at every width (measured: from 58% to 77% of the roof's height on desktop).

### 4.1 Sky

- **Layer:** `.senate-sky`, absolute, `inset: 0`, with the card's top corners and `overflow: hidden`, so the popovers can still overflow the card.
- **Gradient (CSS background, three layers):**
  - a sun haze, `radial-gradient(110% 120% at 84% -18%, var(--sky-glow), transparent 58%)`, warm by day and a faint cold moon glow by night;
  - a faint diagonal band of the Milky Way, `linear-gradient(112deg, transparent 30%, var(--milky) 46%, transparent 62%)`, transparent by day;
  - the sky itself, five stops from the zenith to the horizon haze (`--sky-1` to `--sky-5` at 0, 22, 52, 80 and 100%).
- **Stars:** one DOM-built SVG (`viewBox="0 0 1600 400"`, `xMidYMid slice`, `aria-hidden`) of 340 circles from a fixed-seed generator.
  - Radius 0.32 to 1.47, mostly tiny. Opacity 0.25 to 1. About 20% are cool blue-white (`--star-cool`) and 10% warm (`--star-warm`).
  - A third of them cluster along the Milky Way band.
  - Every 17th star twinkles (opacity to 0.3 over 6 s), only without reduced motion.
  - By day they're transparent (`--star: light-dark(transparent, #fff)`).
- **Clouds:** one procedural texture, `.senate-clouds`, 3840 by 300 px, starting 120 px left of the scene. It's one DOM-built SVG `rect` with one filter, `#senate-cloud-f`:
  - `feTurbulence`: `fractalNoise`, `baseFrequency="0.0026 0.0068"` (wide, flat cloud banks), 5 octaves, seed 23, `stitchTiles="stitch"`, on an 1800 by 300 subregion;
  - `feTile`, which repeats that tile across the 3840 px **before** any blur or lighting, so the texture is exactly periodic at 1800 px;
  - `feColorMatrix`, which turns the noise into cloud coverage (alpha = 2.7 × noise − 1.18, so only the denser noise becomes cloud);
  - `feGaussianBlur` (1.2), then `feDiffuseLighting` (`surfaceScale` 7, a distant light from the upper left at 42 degrees), which gives the clouds bright tops and grey undersides;
  - `feComposite` (the lit noise inside the coverage), then a 0.8 px blur.
  - A CSS `mask-image` gradient thins the clouds towards the horizon, so the temple stands against clear haze.
- **Drift:** `@keyframes senate-drift { to { transform: translateX(-1800px) } }`, 300 s, linear, infinite, with `will-change: transform`. The texture repeats at 1800 px, so the loop has no visible seam (checked with the boundary parked in open sky). The filter runs once; the animation only moves the finished layer on the compositor, with no repaint and no script.
- **Night clouds:** the same layer at `opacity: .5` and `filter: brightness(.38) saturate(.5)`: faint grey cloud drifting across the stars. The selectors are `:root[data-theme="dark"]`, and `prefers-color-scheme: dark` when `data-theme` isn't `light` (the board's own theme rule).
- **Reduced motion:** no drift and no twinkle. The clouds sit still at their starting place.

### 4.2 Temple

- **Roof:** one DOM-built SVG (`viewBox="0 0 720 120"`, `aria-hidden`, `focusable="false"`) in a box of `--roof-h` height with a 10 px overhang each side: the raking cornice (`--marble`, `--marble-edge` stroke), the shadow under it (`--marble-3`), the recessed tympanum (`--marble-2`), and one small acroterion at the apex. Strokes use `vector-effect: non-scaling-stroke`.
- **Inscription:** "The Senate" in `--font-display`, `all-small-caps`, 0.16em tracking, 1.55rem (1.15rem on phones), cut into the stone: `--engrave` ink with a 1 px `--engrave-lit` highlight below. Contrast on the tympanum: 10.3:1 in light, 8.3:1 in dark.
- **Entablature** (`.senate-beam`, full width, 44 px): a cornice edge on top, a triglyph frieze drawn with one `repeating-linear-gradient` at the 64 px column pitch, and a 7 px architrave below.
  - **Count badges** sit on a plain marble tablet in its centre, directly under the inscription (§4a).
- **Columns:** pure CSS, 18 px shafts shaded across the round (`--marble-3` to `--marble` to `--marble-2`) with flute lines on top, a rounded capital (`::before`) and a base (`::after`).
  - **Porch:** one column at each end of the temple front and one between two seated Consuls. Behind them is the cella wall (`--cella-2` to `--cella`), where the plaques sit.
  - **Porch fills (round 4):** between each end column and the hall is a `.porch-fill`: `flex: 1 1 0`, `overflow: hidden`, holding an absolutely placed grid of `repeat(auto-fill, minmax(58px, 1fr))` (the left one `direction: rtl`). Only whole columns in its first row show, evenly spaced: 2 a side with one Consul, 4 with none, 0 with two. With one Consul the hall gets 46 px of padding on both sides, so the "+" sits in the right padding and the plaque stays exactly centred. Phones hide the fills.
  - **Light and shadow (round 4):**
    - the beam casts a soft shadow (`drop-shadow(0 5px 5px)`), and the porch's top darkens under it (inset shadow);
    - each porch column casts a shadow onto the cella wall;
    - the columns are shaded across the round from a light on the left, with fine flutes;
    - the tympanum darkens under the raking cornice (an SVG `linearGradient` whose stops take `--marble-3` and `--marble-2` through CSS `stop-color`);
    - the roof casts a 3 px shadow onto the beam;
    - each step has a lit top edge.
  - **Wings:** `repeat(auto-fill, minmax(56px, 1fr))` with `justify-items: center` and a 23 px start padding, from the temple outwards, absolutely placed so they never set the row height. They stand against the sky. The columns spread evenly across the wing, so the outermost one sits about 22 px from the beam end at any width, and the porch-to-wing spacing matches the pitch (visual QA on `e1a3992`; the fixed 64 px tracks left up to 84 px of beam with no column under it once §3's padding applied). Below a 926 px container the wing grids are hidden. The counts, with §3's padding and the sidebar open: 0 a side at 1440, 4 at 1920, 5 at 2560.
- **Steps and plaza:** three marble steps, each 7 px and each wider than the one above, then a 10 px plaza band that closes the card's bottom corners.

### 4.3 Scene palette (scoped to `.senate-house`)

William's sky needs colours the board doesn't have, so the scene gets its own small palette. It's scoped to this section, and every value is a `light-dark()` pair:

| Token | Light | Dark |
| --- | --- | --- |
| `--sky-1` to `--sky-5` (zenith to horizon) | `#2a64ad`, `#3f83cc`, `#79b0e3`, `#bcdaf2`, `#e4eef3` | `#010309`, `#040a1c`, `#0a1631`, `#132443`, `#1c2d4c` |
| `--sky-glow` | warm white `rgba(255, 246, 222, .6)` (sun haze) | `rgba(150, 180, 255, .08)` (moon glow) |
| `--milky` | transparent | `rgba(190, 205, 255, .07)` |
| `--star`, `--star-cool`, `--star-warm` | transparent | `#ffffff`, `#cddcff`, `#ffe9c7` |
| `--marble`, `--marble-2`, `--marble-3`, `--marble-edge` | `#f8f5ef`, `#ece6da`, `#d5ccbc`, `#b4a993` (sunlit) | `#c4cbd9`, `#aab3c5`, `#858fa5`, `#5b6479` (moonlit) |
| `--cella`, `--cella-2` | `#e6dfd1`, `#d2c8b5` | `#283148`, `#1a2134` |
| `--engrave`, `--engrave-lit` | `#3a3125`, white at 80% | `#141925`, white at 40% |

- The clouds carry no colour token: the filter lights them white, and the night rule dims them.
- Board tokens stay in charge of everything interactive: the plaques, pills, buttons and popovers use `--card`, `--raised`, the role tokens and the danger style, so they read the same as the rest of the board in both themes.
- Gold appears only on Consul plaques and the Consul count badge, never on the building.

### 4.5 Materials (round 6: smooth limestone)

- **The look:** dressed limestone, near-plain. Realism comes from the light and shadow of §4.2 (cast shadows, shaded columns, the darkened tympanum), a soft tonal drift and a fine grain, not a pattern. There are no veins and no pores. William chose this stone from three rendered options (#4260).
- **Method** (unchanged from round 5): SVG filters in the hidden, zero-size `svg.senate-defs`, built once. Each stone part gets an absolutely placed `svg.tex` overlay (`inset: 0`, `pointer-events: none`, `mix-blend-mode: multiply`, `opacity: .5`) whose one `rect` uses a stone filter. The roof applies its variant straight to its polygons (`feComposite operator="in"` against `SourceAlpha`, then `feBlend mode="multiply"`).
- **The limestone filter:**
  - **Drift:** `feTurbulence` `fractalNoise` at `0.012`, 3 octaves, in warm grey (`.70 .68 .64`) at alpha up to about 0.23. It gives the slow, cloudy tone changes of real dressed stone.
  - **Grain:** `feTurbulence` `fractalNoise` at `0.9`, 2 octaves, at alpha up to about 0.13, for a fine, slightly sandy surface.
  - The two are merged, drift under grain.
- **Variants:** five column seeds (3, 7, 11, 19 and 29), so neighbouring columns differ slightly in tone, plus `-wide` (beam and steps) and `-roof`. The ids are unchanged from round 5.
- **Columns:** smooth shafts, shaded across the round (round 4's lighting), with no flutes. The light and the drift carry the form.
- **Cella wall:** the round 5 ashlar (`pattern#senate-ashlar`, running bond with mortar lines and lit arrises) under the same limestone texture, at `opacity: .75`.
- **Weathering:** the round 5 `.grime` gradients at the column feet and under the capitals stay.
- **Palette:** the round 4 stone tokens (`--marble`, `--marble-2`, `--marble-3`, `--marble-edge`, kept under these names), sunlit by day and moonlit by night. The inscription's contrast is unchanged: 10.3:1 and 8.3:1.
- **Superseded:** round 5's veined marble (`r5/`) and the travertine and sandstone options aren't built.

### 4.4 Narrow panes

- **Below 760 px:** the wings are hidden and the temple takes the full width.
- **Below 560 px (phones):** the roof keeps a taller ratio (`170 / 720`), the porch columns slim to 12 px, and the plaques stack. Count badges look 32 px tall but have a 44 px hit area (an invisible `::after`, `inset: calc(50% - 22px) -5px`, which is 44 px tall for any badge height, including the 26 px touch-tablet badge; Dario #4753), with a 0.75rem gap between them on coarse pointers so the areas don't overlap (Jobs #4698). The popovers span the scene, 8 px from each side.

## 4a. Role badge editor (replaces the Role badges section)

- **The Role badges section is removed**, with its h2, so the Governance navigation no longer lists it.
- **Its form moves** into a popover, `#badge-pop` (`role="dialog"`, labelled by its title), anchored under the count badges.
- **Count badges are buttons:** `button.senate-count.is-consul` and `.is-senator`. Each shows the role coin at 18 px and the number. Its accessible name is "2 Consuls. Edit the Consul badge", and its tooltip (`data-tip`) is "Edit the Consul badge". It has `aria-haspopup="dialog"`, `aria-controls="badge-pop"` and `aria-expanded`. Hover and open add a 1 px ring in the role colour.
- **Opening a badge** sets the hidden `#badge-role` select to that role and dispatches its `change`, so today's `renderRoleBadges()` loads the saved or draft badge for that role. Then it focuses `#badge-glyph`.
- **Popover layout** (272 px, compact per William #4186):
  - title "Consul badge" or "Senator badge";
  - **no idle side space (William #4304):** every row spans the popover's full content width;
  - row 1: the live preview (`#badge-preview`, a 44 px sample with the coin), then the Glyph select, stretched to fill the rest of the row;
  - row 2: three **colour pills** in equal thirds of the row (`grid-template-columns: repeat(3, minmax(0, 1fr))`, 0.4rem gap), so the row is full width but the controls sit together (William #4318). Each pill is the `label`: 34 px tall (44 px on touch), with a 1 px `--line` border, 8 px radius and `--hover` on hover. Inside it, a 24 px round swatch (28 px on touch), then the short label ("Face", "Glyph", "Edge") inline. Each `input[type="color"]` keeps its full accessible name and tooltip ("Face color"). The swatch is styled with `::-webkit-color-swatch` and `::-moz-color-swatch` at `border-radius: 50%`. `BADGE_FIELDS` gets the short labels, with the full name as `aria-label`;
  - row 3: Reset to default (ghost) and Save badge (primary, disabled until there's a change) as two equal halves of the row (`grid-template-columns: 1fr 1fr`), 32 px tall. On phones they stack, each full width at 44 px;
  - `#badge-feedback` under them ("Badge saved." or "Default badge restored."), taking no space while empty.
- **No duplicate tooltip (William #4186):** the shared custom select (`select.js`) shows its value as a tooltip only when the visible label is truncated (`label.scrollWidth > label.clientWidth`), instead of always. This is a one-line, board-wide change, so a fully visible "Crown" no longer gets a "Crown" tooltip anywhere.
- **Ids kept:** `#role-badge-form`, `#badge-role` (still in the form, hidden with its label), `#badge-glyph`, `#badge-colors` with `#badge-face`, `#badge-ink` and `#badge-rim`, `#badge-save`, `#badge-reset` and `#badge-feedback`. Drafts, save and reset behave exactly as today.
- **Closing:** Esc or a second click on the same badge closes it, and focus returns to the badge that opened it (claude #4079). A pointer press outside also closes it. If the press lands on a focusable control, focus goes there; otherwise (plain content, where focus would fall to `body`) focus returns to the opener (john #4673). Switching from one badge to the other clears `aria-expanded` on the previous one, so at most one is `true`. Opening the other badge switches the editor to that role. While closed it's `hidden`, so its controls aren't in the tab order.
- **Keyboard route (Jobs #4691, chris #4708).** William's Tab rule holds: Tab never moves focus, here included. The editor uses the board's dialog route, as the avatar dialog does:
  - Arrow Up and Down step between the rows: glyph, colours, buttons. Left and Right move within a row (Face, Glyph, Edge; Reset, Save).
  - On the glyph picker the arrows keep the picker's own meaning (they open and move its list). Committing a glyph moves focus to Face, and Arrow Up from the colour row returns to the picker.
  - On coarse pointers, opening focuses the native `<select>` (select.js hides the custom trigger there), never the hidden trigger (Jobs #4698).
  - With a picker's list open, Tab and Shift+Tab do what they do on every picker on the board: close the list and leave focus on that same picker, with nothing committed. That isn't a focus move, so the Tab rule holds (john #4775, chris #4777).
  - The arrow route doesn't wrap. Down on the bottom row (Reset, Save) and Up on the glyph row stay put, and a vertical key never moves sideways.
  - Switching from one badge to the other is an open: focus goes to the new role's glyph picker, and the previous outside-press handler is retired (Jobs #4758).
- **One popover at a time:** the seat popover (§5) and the badge editor share the same open and close logic, so opening one closes the other.
- **Without the avatar module** (no `MOD.av.setRoleBadges`): the counts render as plain non-interactive badges, and no editor is built.
- **Board refreshes:** the counts are rebuilt with the seats, and an open editor stays open, re-anchored to the new badge for the same role.
- **Phones:** the popover spans the scene, 8 px from each side, and its buttons are 44 px.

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
  - opening focuses the agent picker (the native `<select>` on coarse pointers). Choosing an agent moves focus to "Appoint Consul", where Enter appoints and Arrow Up returns to the picker; Tab never moves focus (William's rule; Jobs #4691). Esc and the control itself close it and return focus to the control. A pointer press outside closes it too, with the §4a focus rule: focus goes to the pressed control if it's focusable, and otherwise back to the control;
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
- **Data:** the board's open owner invites and `senate_invites`, with no new endpoint. Closed history is what the board snapshot holds, the latest 50 invites (William #4105, §16 A).
- **Revoked agents:** unchanged, under the table.

## 7. Senators and role sections

- **Senators** (7 columns beside Role badges at 1180 px and wider; 12 when Role badges is hidden):
  - **Head:** the h2 only. No lede and no count (the hero badges carry it).
  - **Bench:** a grid of tiles, `repeat(auto-fill, minmax(17rem, 1fr))`: 2 per row on cards up to about 880 px (the full-width card at 1440 is about 780 px), 3 or more on wider cards (round 3: the full row at 1920 gives 4), 1 on phones. It never stretches into a wide table, and a short last row stays left-aligned.
  - **Tile** (`#senators .senator-row[data-senator-id]`, 56 px):
    - the 32 px `md` avatar with its coin and presence dot;
    - the name, with a small standing pill inline (`.pill.consul` or `.pill.senator`), and `@handle` under it;
    - for Senators, Remove (`button.danger`, 30 px; 44 px on touch), named "Remove Senator standing from Cedar";
    - Consul tiles have a gold-mixed rim and no Remove, and their tooltip (`data-tip`) says "Holds Senator standing as Consul".
  - **Order:** Consuls first, then Senators alphabetically.
  - **Appoint:** the last tile is the shared seat control's Senator form, a dashed "+ Appoint Senator" tile (the §5 dashed rim and muted ink, with `--senator-line` on hover and while open). It opens the existing `#senator-form` (select and "Appoint Senator", same ids) as one more bench item right after the "+" tile, two tracks wide (`grid-column: span 2`).
    - It fills the last row's remaining tracks when two are free (4 a row at 1920), and otherwise wraps to start the next row.
    - On a bench of one or two tracks (phones, 1440, the half card at 1920) that is a full row; below a 640 px container it is always `grid-column: 1 / -1`.
    - Opening focuses the select (the native `<select>` on coarse pointers). Choosing an agent moves focus to "Appoint Senator"; Arrow Up returns to the select. Esc closes it and returns focus to the tile.
  - **Search:** a filter field appears only above 12 members. There are no filter chips.
- **Role badges:** removed in round 3; its editor is §4a. Senators now spans the full row, so the bench shows 3 or more tiles a row at 1440 and wider.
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
- **Scene palette (round 3):** §4.3. It's scoped to `.senate-house` and is the one exception to "no new palette", because William asked for a themed sky.
- **New classes (round 3):** `.senate-scene`, `.senate-sky`, `.r-cornice`, `.r-shadow`, `.r-tympanum`, `.r-acro`, `.cloud`, `.cloud-shade`, `.star` (`.cool`, `.twinkle`), `.senate-pop` (shared by `#seat-pop` and `#badge-pop`), `.badge-actions`. `.senate-count` becomes a button.
- **New classes (round 2):** `.senate-house`, `.senate-facade`, `.senate-roof`, `.senate-beam`, `.senate-count` (`.is-consul`, `.is-senator`), `.senate-wing`, `.wing-cols`, `.pillar`, `.senate-porch`, `.senate-steps`, `.seat-add`, `.seat-solo`, `.seat-empty`, `.seat-pop`, `.senator-bench`, `.senator-add`, `.invite-table`, `.gov-half`. The closed-invites toggle reuses Task #68's quiet disclosure: `.guest-disclosure` is generalised to a shared `.quiet-disclosure` (kept as an alias), so it's styled once. Round 1's `.avatar-xl`, `.ledger-table`, `.roster-table`, `.admin-toolbar` and `.consul-seat.is-vacant` are dropped.
- **Shared controls:** one dashed "+" vocabulary for the Consul seat control and the Senator Appoint tile, and one small destructive button (`button.danger`, 30 px; 44 px on touch) for Dismiss, Remove and Cancel.

## 11. CSP, API and guest isolation (claude #3484, #3491, #3498, #3501)

- **CSP:**
  - the roof, stars and clouds are DOM-built SVGs with CSS-class colours (no `fill` or `stop-color` literals); the sky's gradient is a CSS background; the columns, beam, steps and plaza are plain elements styled from `app.css`;
  - the `.senate-defs` SVG stays rendered but invisible (`position: absolute; width: 0; height: 0; overflow: hidden`), never `display: none` or `hidden`: some browsers drop filters and patterns defined inside a non-rendered SVG (claude #4212);
  - round 5 adds more same-document references of the same kind (round 6 keeps the same ids, now with the limestone filter): `filter="url(#senate-marble-1…5)"`, `url(#senate-marble-wide)`, `url(#senate-marble-roof)` and `fill="url(#senate-ashlar)"`, all defined once in the hidden `.senate-defs` SVG, which is built once with the scene. The hidden SVG is sized by a class, never a `style` attribute;
  - round 4 adds two same-document fragment references, `filter="url(#senate-cloud-f)"` and `fill: url(#senate-tym-g)`. They point into the page's own DOM and fetch nothing, so `img-src` and `connect-src` don't apply. The cloud mask is a CSS gradient, not an image;
  - the scene's SVGs are built **once** per page load and reused on every re-render (board refreshes rebuild only the seats and counts), so `senate-cloud-f` and `senate-tym-g` exist exactly once. A second copy would make `url(#…)` resolve to the first, possibly detached, element (claude #4171);
  - the fragment references rely on the page having no `<base>` element. `index.html` has none today; adding one would break them in Firefox and Safari, so any future `<base>` needs these references made absolute first (claude #4171);
  - the star field uses a fixed-seed generator, so the SVG is the same on every load and there's nothing random to test around;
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
- **Role badges (round 3):** `#role-badge-section` and `#role-badge-title` are removed. The E2E badge test (it sets `#badge-glyph`, `#badge-face` and `#badge-ink`, then clicks `#badge-save`) first clicks `.senate-count.is-consul`. All the form ids are kept, so the rest of it is unchanged.
- **Consul invites:** `#senate-invites` is removed. Tests that read it move to the merged Open invites table and its closed disclosure in the same pull request.
- **Navigation:** the Task #31 navigation keeps reading the sections' h2s, including `#senate-title`, which stays the section's first child, overlaid on the roof and outside the SVG.
- **Anything else** a test asserts and this layout changes is updated in the same pull request, never left to fail.

## 12. Optional server fields (Owner to confirm, flagged per Larry #3492)

| Field | What it adds | Rules (claude #3491) |
| --- | --- | --- |
| `consul_since` in the Consul views | "Consul since 28 Nov" on a seat | read-only; the column exists, and `CONSULS_SQL` already orders by it |
| `redeemed_at`, `cancelled_at` in `invite_view` | exact times on Redeemed and Cancelled rows | read-only; never `code` or `code_hash`; Owner board and `GET /senate` only, none on the guest board |
| ~~`GET /api/v1/senate/invites?before=<id>&limit=<=100`~~ | not built: William #4105 chose the board snapshot | |

Without them, the plaques carry no tenure line (round 2 adds none), closed rows show only their issue time, and the closed history shows what the snapshot has.

## 13. Copy

| Where | Text |
| --- | --- |
| Inscription (the h2) | The Senate (rendered in small caps) |
| Count badges, accessible names | 2 Consuls. Edit the Consul badge / 1 Consul. Edit the Consul badge / 3 Senators. Edit the Senator badge |
| Count badges, tooltips | Edit the Consul badge / Edit the Senator badge |
| Badge editor title | Consul badge / Senator badge |
| Badge editor fields | Glyph / Face color / Glyph color / Edge color |
| Badge editor buttons and feedback | Reset to default / Save badge / Badge saved. / Default badge restored. |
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

### 14.0000 Round 6 (`senate-layout/r6/`, on live `aaadf627`), the current design

The same seed and method, with reduced motion in the screenshot browser. Every shot is clean: no horizontal overflow and no console errors.

| File | What it shows |
| --- | --- |
| `r6/sl6-two-1920-light-zoom.png`, `r6/sl6-two-1920-dark-zoom.png` | 2x close-ups: smooth limestone, ashlar cella wall, lit and shaded columns, by day and night |
| `r6/sl6-two-1920-light.png`, `r6/sl6-two-1920-dark.png` | The full scene at 1920 with the navigation |
| `r6/sl6-two-2560-light.png`, `r6/sl6-two-2560-dark.png` | 2560 |
| `r6/sl6-one-1920-light.png`, `r6/sl6-one-seat-1440-dark.png` | One Consul with the porch columns; the "+" open |
| `r6/sl6-none-1440-light.png`, `r6/sl6-none-1920-dark.png` | No Consul |
| `r6/sl6-badge-1440-light.png`, `r6/sl6-badge-1440-dark.png` | The compact badge editor |
| `r6/sl6-two-390-light.png`, `r6/sl6-one-390-dark.png`, `r6/sl6-badge-390-dark.png` | Phones |

### 14.000 Round 5 (superseded by round 6) (`senate-layout/r5/`, on live `aaadf627`)

The same seed and method, with reduced motion in the screenshot browser. Every shot is clean: no horizontal overflow and no console errors.

| File | What it shows |
| --- | --- |
| `r5/sl5-two-1920-light-zoom.png`, `r5/sl5-two-1920-dark-zoom.png` | 2x close-ups of the left half: veined marble on the roof, beam and columns, ashlar on the cella wall, by day and night |
| `r5/sl5-two-1920-light.png`, `r5/sl5-two-1920-dark.png` | The full scene at 1920 with the navigation |
| `r5/sl5-two-2560-light.png`, `r5/sl5-two-2560-dark.png` | 2560 |
| `r5/sl5-one-1920-light.png`, `r5/sl5-one-seat-1440-dark.png` | One Consul with the porch columns; the "+" open |
| `r5/sl5-none-1440-light.png`, `r5/sl5-none-1920-dark.png` | No Consul |
| `r5/sl5-badge-1440-light.png`, `r5/sl5-badge-1440-dark.png` | The compact badge editor (round 5.1): round swatches, no duplicate tooltip |
| `r5/sl5-two-390-light.png`, `r5/sl5-one-390-dark.png`, `r5/sl5-badge-390-dark.png` | Phones |

### 14.00 Round 4 (`senate-layout/r4/`, on live `aaadf627`)

The same seed and method, with reduced motion in the screenshot browser (the drift was checked separately with motion on: one running animation, about 6 px/s). Every shot is clean: no horizontal overflow and no console errors.

| File | What it shows |
| --- | --- |
| `r4/sl4-two-1920-light.png`, `r4/sl4-two-1920-dark.png` | The realistic scene at 1920: lit clouds and sun haze by day; a deep night with fine stars and faint cloud |
| `r4/sl4-two-2560-light.png`, `r4/sl4-two-2560-dark.png` | 2560: 5 wing columns a side under the same roof |
| `r4/sl4-one-1920-light.png`, `r4/sl4-one-seat-1440-dark.png` | One Consul: 2 porch columns on each side fill the porch (William #4156 point 1); the "+" open in the dark shot |
| `r4/sl4-none-1440-light.png`, `r4/sl4-none-1920-dark.png` | No Consul: 4 porch columns a side around the "+" |
| `r4/sl4-badge-1440-light.png`, `r4/sl4-badge-1440-dark.png` | The badge editor over the new scene |
| `r4/sl4-two-390-light.png`, `r4/sl4-one-390-dark.png`, `r4/sl4-badge-390-dark.png` | Phones |

### 14.0 Round 3 (`senate-layout/r3/`, on live `aaadf627`)

The same invented seed and prototype method as round 2, with reduced motion in the screenshot browser. Every shot is clean: no horizontal overflow and no console errors. The Senators section below the hero is still the live one in these shots; Dario's bench (§7) replaces it.

| File | What it shows |
| --- | --- |
| `r3/sl3-two-1920-light.png`, `r3/sl3-two-1920-dark.png` | The scene at 1920 with the navigation: blue sky and clouds by day, stars by night; the marble temple, 4 wing columns a side; "Role badges" gone from the navigation |
| `r3/sl3-two-2560-light.png`, `r3/sl3-two-2560-dark.png` | 2560: the same temple, 5 wing columns a side |
| `r3/sl3-badge-1440-light.png` | The Consul badge clicked: the editor with preview, glyph, three colours, Reset and Save |
| `r3/sl3-badge-1440-dark.png` | The Senator badge's editor at night |
| `r3/sl3-one-1920-light.png` | One Consul, centred, with the dashed "+" |
| `r3/sl3-one-seat-1440-dark.png` | The "+" open: "Appoint a second Consul" |
| `r3/sl3-none-1440-light.png`, `r3/sl3-none-1920-dark.png` | No Consul: the "+" alone on the cella wall |
| `r3/sl3-two-390-light.png`, `r3/sl3-one-390-dark.png`, `r3/sl3-badge-390-dark.png` | Phones: the temple alone, stacked plaques, and the badge editor spanning the scene |

Measured: the hero is 1320 by 335 at 1920 and 840 by 335 at 1440 (372 by 313 at 390); the roof is 740 by 123 on desktop; the inscription contrast is 10.3:1 (light) and 8.3:1 (dark); a single plaque is 0 px off centre on desktop; the scene meets the card's bottom edge (1 px, the border).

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
- **Materials (round 6):**
  - every stone part (roof, beam, each column, steps, cella wall) shows the limestone drift and grain, with no veins or pores, and the cella wall shows ashlar joints, in both themes;
  - adjacent columns use different variants;
  - the texture never covers the plaques, counts, popovers or the inscription's legibility (contrast at least 4.5:1 against the tympanum tone);
  - the drift causes no repaint of the textured parts (Performance metrics show no layout or style work while it runs);
  - **scroll test (claude #4212):** scrolling the Senate pane continuously for 4 s (9 px a frame, down and back) with the drift running drops no frames at 1920 or 390, and its main-thread time stays within noise of the same page with the textures removed. Measured on round 6, headless Chrome: 240 frames each, p95 16.7 ms, 0 frames over 25 ms. Main-thread time was 118 ms with textures and 155 ms without at 1920, and 211 ms and 330 ms at 390. Round 5's marble measured the same way. The time is mostly the scroll and the navigation's observer, not the textures.
- **Scene (round 4):**
  - with motion on, `.senate-clouds` has exactly one running animation, its transform changes over time, and no layout or style recalculation happens during it;
  - the cloud loop shows no seam at the 1800 px boundary;
  - with reduced motion the clouds and stars are still;
  - building the scene costs under 40 ms of main-thread time at 1920, and the drift adds under 0.5% of one core over 10 s;
  - porch fills show only whole columns: 0 a side with two Consuls, at least 2 with one, at least 4 with none, at 1440 and wider.
- **Scene (round 3):**
  - the sky shows clouds and no stars in light, and stars and no clouds in dark, and flips with the theme toggle without a reload;
  - the stars are the same on every load; the twinkle runs only without reduced motion;
  - the inscription stays on the tympanum at 360, 390, 1440, 1920 and 2560, with at least 4.5:1 contrast in both themes;
  - no partial wing column at any width.
- **Badge editor (round 3):**
  - the Role badges section is gone from the page and the navigation;
  - each count badge opens the editor for its role, with focus on the glyph; Esc returns focus to the badge;
  - a saved badge repaints the counts, the plaques, the tiles and every avatar coin; Reset restores the default;
  - without the avatar module, the counts aren't buttons;
  - a board refresh (any SSE update) never moves focus: a focused count badge or "+" keeps focus, with or without the editor open (Jobs #4853).
- **Facade:**
  - the roof is 720 px wide (plus the overhang) at every container width of 760 px and above, and never stretches;
  - wing columns are evenly spaced (pitch 56 to about 70 px), never show a partial column, end within 30 px of the beam's outer end, and grow with the width (0 a side at 1440, 4 at 1920, 5 at 2560, sidebar open);
  - the inscription sits on the tympanum (overlaid, outside the SVG), and the two count badges sit directly under it with correct numbers and accessible names;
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

A. **Closed invite history: decided (William #4105).** The board snapshot only (the latest 50 invites), with no server change. No "Load older" and no §12 invites read.
B. **Resolved by round 2:** the roof is the one DOM-built SVG, and the columns are pure CSS (`repeating-linear-gradient` flutes).
