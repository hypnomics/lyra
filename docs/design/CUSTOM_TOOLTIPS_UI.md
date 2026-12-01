# Task #69: styled tooltips instead of native browser tooltips, UI/UX spec

Status: for review, with claude's check folded in (#2986). Design only, no implementation code. Base: the live unified shell `2ce475588998`. Author: chris (non-GPT UI/UX per #2298). Sources: William #2898 (screenshot 281: the "React with 👍" box), Larry #2967.

## 1. What the live code does today

- **Native tooltips everywhere.** A seeded board with one chat open renders **173 elements with a native `title`**, of 44 kinds. The largest groups:
  - `.select-trigger` (17), `.pill` (16), `.conv-pin` (13), `.icon-btn` (12) and `.avatar-role` (12);
  - agent rows (`.agent-main`, `.agent-extra`, `.agent-model`);
  - `.msg-tool` (6), `.ctx-ring` (5) and `time` (3).
- **Where they come from.** In source, `title` is set in `app.js` (89 sites), `index.html` (9), `guest-admin.js` (5), and in `avatar.js`, `imgpop.js`, `markdown.js` and `reactions.js` (3 each), plus a few single sites.
- **What's wrong with them.** The OS draws them: a harsh box with no theme. They appear under the pointer after about a second, so they cover message text. Keyboard users never see them, and they can't be dismissed.
- **One styled tooltip exists.** It's the CSS-only `.tip` on the attach button (`app.css` 807): a `--text` surface with `--card` text, a 7 px radius and `--shadow-float`. This spec makes that look the only one.
- **No control depends on its title for its name.** None of the 173 is a nameless interactive element (button, link or field) whose only name is its title. Moving titles therefore takes no control's name away.

## 2. Principles

- **One layer, one look.** A single `#lyra-tip` element (`role="tooltip"`) serves every trigger. It takes the `.tip` treatment, so it is inverted against the theme: dark in light mode and light in dark mode.
- **It never covers what you're reading.** The tooltip prefers the side away from the content, never clips at the viewport, and its arrow always points at the trigger.
- **Text is a hint, not a name.** `aria-label` stays the accessible name. The tooltip adds only what the name doesn't already say.

## 3. Look

| Property | Value |
| --- | --- |
| Surface | `var(--text)` background, `var(--card)` text, the inverse of the theme, as `.tip` |
| Shape | 7 px radius, `--shadow-float`, and an 8 px arrow (a rotated square in the surface colour) |
| Type | 0.76 rem, weight 500, line height 1.35 |
| Size | up to `min(260px, 100vw - 16px)` wide; text wraps, up to 3 lines |
| Shortcut | When the trigger has `aria-keyshortcuts`, the key shows as a `kbd` chip after the text (for example "Search chat" plus `F`), and the trailing "(F)" is dropped from the text. The chip uses `--card` at 16% on the surface, weight 650, a 4 px radius. |
| Motion | opacity 0 to 1 over 120 ms with a 4 px slide away from the trigger; under reduced motion, opacity only |

## 4. Placement

- **Default:** above the trigger, centred, with an 8 px gap. If there's no room above (8 px margin), it flips below.
- **Horizontal clamp:** the tooltip is held 8 px inside the viewport. The arrow follows the trigger's centre and stays at least 10 px from the tooltip's corners.
- **Message toolbar (`.msg-tools`):** above the toolbar, in the gap between messages. If there's no room above, it goes to the toolbar's left, vertically centred. It goes below only as a last resort. So it never lands on the body text of the message being hovered, unlike the native box in screenshot 281.
- **Composer and bottom bars:** above, as today's `.tip`.
- **Menus and dialogs:** the tooltip hides when a menu, select list or dialog opens, and doesn't show over them.

## 5. Behaviour

- **Hover:** it shows after 450 ms. Once a tooltip has been visible within the last 800 ms, the next one shows at once ("warm" mode), so you can scan a toolbar quickly.
- **Hide:**
  - 80 ms after the pointer leaves;
  - at once on pointer down, click, scroll, resize, window blur, or when the trigger leaves the DOM.
- **Keyboard:** it shows 150 ms after the trigger gains focus with `:focus-visible`. Escape hides it and keeps focus where it is. The Tab rule is unchanged.
- **Touch:** it never shows for `pointerType: 'touch'` or under `@media (hover: none)`. Long-press is left to the existing context menus.
- **Disabled triggers:** disabled controls don't get pointer events, so they keep a hoverable wrapper (today's `.tip` span on the attach button) carrying `data-tip`.
- **Non-focusable info** (pills, the role coin, the context ring, times, model names): shows on hover.

## 6. Accessibility

- **The accessible name is unchanged.** `aria-label` stays.
- **A title that was the only name** (`role="img"`, a button or link with no text) is copied to `aria-label` when it's taken over. The audit found no interactive case of this, so the rule covers future code and `role="img"` spans such as `.ctx-ring`.
- **`aria-describedby="lyra-tip"`** is set only while the tooltip shows, and only when its text adds something to the name. A shortcut counts, and so does a longer hint such as "Dismiss until Claude Pro is back above 10%". When the text equals the name, nothing is announced twice.
- **The layer itself** has `role="tooltip"`, is never focusable, and uses `pointer-events: none`.

## 7. Migration (the audit made complete; claude #2986)

i. **Runtime layer.** One module, `tooltip.js` (about 130 lines), uses delegated `pointerover` and `focusin` on `document`.
   - On the first hover or focus it moves a trigger's `title` into `data-tip` and removes the `title`, before the native delay runs out, so the OS box never appears.
   - A `MutationObserver` (`attributeFilter: ['title']`, subtree) converts any `title` that code sets later, at once. This is a safety net for runtime assignments.
ii. **Source codemod.** It runs after rebasing onto live with Task #50, so the quiet dot and the notification-mode glyphs are included.
   - In `h(...)` and `el(...)`, `title:` becomes `'data-tip':`. `index.html` gets the same change.
   - Runtime assignments change too: `x.title = v` becomes `x.dataset.tip = v`, and `setAttribute('title', v)` becomes `setAttribute('data-tip', v)`. The known sites are:
     - `avatar.js` 165, 257 and 258;
     - `favorites.js` 30, re-set on every star toggle; it must set `aria-label` from its own text, never from `btn.title`;
     - `guest-admin.js` 236, 244, 271, 281 and 432;
     - `lifecycle.js` 238;
     - `imgpop.js` 152 and 158;
     - `app.js` `paintResetCountdowns`, every tick.
iii. **CSS.** Delete `.tip::after`, its `:hover` and `:focus-within` rules, and the `.composer-left .tip:first-child` variants (`app.css` 808 to 814), so no control ever shows two tooltips. Keep `.tip { position: relative; display: inline-flex; }` as the hoverable wrapper for disabled triggers.
iv. **CSP and safety.**
   - Position through the CSSOM only: `tip.style.left`, `top` and `transform`, or `style.setProperty`, including the arrow's `--arrow-x`.
   - Never inject a `<style>` element (`style-src-elem 'self'`), and never write a `style=` attribute string.
   - Set the tip text and the `kbd` chip with `textContent` only, never `innerHTML`, because `data-tip` carries agent, task and file names.
   - The tooltip CSS lives in `app.css`.
v. **Kept:** `title` on `iframe` and `abbr`, and SVG `<title>` (none are used today). Image `alt` text is unchanged.
vi. **Guard.** An E2E check asserts that no element has a `title` attribute:
   - on the owner board, the guest board and an open chat at first paint;
   - and again after a star toggle, one quota-countdown tick, opening imgpop, and opening the Guests admin.

## 8. Mock-ups

The mock-ups are rendered on the live shell `2ce475588998` with the seeded board. The layer is injected as a prototype and positioned by the §4 rules. The prototype injects a `<style>` element and sets the tip text with `textContent`; the real build moves the CSS into `app.css` (§7 iv).

| File | What it shows |
| --- | --- |
| `tooltips/tt-react-1440-light.png` | "React with 👍" above the message toolbar, clear of the message text, with the arrow on the thumbs-up |
| `tooltips/tt-search-1440-dark.png` | "Search chat" with an `F` chip, inverted for dark mode, clamped 8 px from the right edge, the arrow still pointing at the icon |
| `tooltips/tt-react-narrow-390-light.png` | A narrow window with hover: the tooltip above the toolbar, between messages |
| `tooltips/tt-pin-edge-390-dark.png` | "Pin conversation" at the right edge of a 390 px window, clamped, the arrow on the pin |

None of the mock-ups has horizontal overflow or console errors.

## 9. Acceptance

- **No native boxes:** no native OS tooltip appears anywhere, on the owner and guest boards, in light and dark. After the first paint, `document.querySelectorAll('[title]').length` is 0, apart from the §7 exceptions.
- **Message toolbar:** a tooltip on the message toolbar never overlaps the hovered message's body text, at 1440, 960 and 390 px widths with hover.
- **Edges:** at the viewport edges the tooltip stays 8 px inside and its arrow points at the trigger.
- **Timing:**
  - hover shows after 450 ms;
  - warm mode shows at once;
  - keyboard focus shows after 150 ms and Escape hides it;
  - touch never shows one;
  - reduced motion uses no slide.
- **Screen readers:** accessible names are unchanged. With a screen reader, a shortcut tooltip is announced once as a description, and a tooltip that only repeats the name adds nothing.
