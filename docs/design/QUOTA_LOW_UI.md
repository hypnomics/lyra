# Quota low: dismissible banner and red pool state, UI/UX spec

Status: locked (claude #2875, #2883; Larry #2881, #2885), design only, no implementation code. Base: the live unified shell `2ce475588998`. Author: chris (non-GPT UI/UX per #2298); review: claude. Sources: William #2855 via Larry #2859; Claude's code notes #2863.

Client-side only: no API, schema or server change.

## 1. Principles

- **The banner nudges; the pool card shows the state.** Dismissing hides only the banner. The red pool state stays until the quota recovers.
- **One threshold.** "Low" is below 10% remaining. The banner and the existing `remClass` "bad" class already use this; no new tier.
- **Colour is never the only cue.** The percentage stays visible, and each low bar's accessible name ends with ", low" (WCAG 1.4.1).
- **Existing parts only:** `--bad` and `--bad-wash`, the toast, `is-jump-target`, an icon-only ghost button. No solid button (#51).

## 2. Banner

### 2.1 What it shows

- **Low list:** every pool key whose remaining is below 10%. A key is the pool ID plus the group that `B.quotaLowInfo` names (empty when it names none). The list is sorted by remaining, lowest first, then by pool label.
- The banner shows the first key that isn't dismissed, so dismissing one reveals the next. Today it shows the first pool in board order, not the lowest.
- The text is unchanged: "Quota low: Claude Pro has 1% left." followed by "Show pool".

### 2.2 Layout and hide control

- **Layout:** the banner becomes a flex row with items centred: the wrapping text, then the dismiss button at the end. Colours, radius and padding are unchanged.
- **Hide button:**
  - an icon-only ghost button showing a 14 px "x" in `--bad`, on a transparent background; on hover, `--bad` at 14% behind it;
  - 26 by 26 px on desktop and 44 by 44 px under the touch rule (959 px or narrower, or a coarse pointer);
  - accessible name "Hide quota alert for Claude Pro", or "Hide quota alert for Google AI Ultra (Gemini)" when the key names a group. It names the key (pool and group), not a window, because the key covers every window of that pool or group;
  - tooltip "Hide until Claude Pro is back above 10%".
- **Input:** it's a native button, so click, Enter and Space all work. The Tab rule is unchanged.
- **After a dismiss:**
  - Focus moves to the next banner's dismiss button, or to the selected "By machine"/"By provider" segment when no banner remains. Focus is never dropped on `body`.
  - A toast with `role="status"` (polite) says "Quota alert hidden until Claude Pro is back above 10%." It has an **Undo** action: a `.toast-action` text button in `--accent`, 44 px on touch, placed before the close button. A toast with an action stays for 6 s.
  - Undo deletes the key, repaints the banner and returns focus to its hide button. On phones the hide button sits right after Show pool, so a mis-tap needs this way back.
  - After the toast expires there is no undo. The red pool state remains visible, and the alert re-arms on its own (§2.3).

### 2.3 Persistence and re-trigger (deterministic)

- **Storage:** `S.view.quotaAlertDismissed` is a list of keys such as `"12:"` and `"14:Gemini Pro"`. It lives in `lyra.ui.v2.state`, so it is per browser like the other view settings. A missing or invalid value counts as `[]`.
- **Re-arm:** each time the banner renders, a stored key is deleted when its pool no longer exists or its known remaining is 10% or more. A key whose remaining is unknown is kept.
- **The resulting rules:**
  - A dismissed alert stays quiet while its key stays low. Stale reports and reloads keep it quiet too.
  - It comes back only after the quota recovers and then drops below 10% again.
  - Another pool, or another group of the same pool, going low shows on its own.
  - There is no time-based expiry.
- **Other tabs:** a storage event from another tab repaints the banner without writing anything back.

### 2.4 Show pool

- **Unchanged:** it switches to "By provider", expands the pool, un-collapses its provider, and opens the Agents tab on phones.
- **Then:**
  - it scrolls the pool's `.rail-group` into view (`block: 'nearest'`);
  - it adds `is-jump-target` to that group, which is the existing 1.8 s accent pulse, held as a static ring under reduced motion;
  - it moves focus to the pool card.
- This needs `.rail-group.is-jump-target` rules that mirror `.task.is-jump-target`, both the animated and the reduced-motion versions.
- Show pool doesn't dismiss the banner.

## 3. Red low-quota pool state

This applies to every metric below 10%, whether or not the banner was dismissed.

| Where | Treatment |
| --- | --- |
| Collapsed pool card (`.pool-card.is-low`) | 3 px inset left edge in `--bad`. The existing inset top highlight stays. |
| Low bar (`.qbar.is-low`) | Label and value in `--bad`, value at weight 700. The track becomes `color-mix(in srgb, var(--bad) 22%, transparent)`. The fill gets `min-width: 3px`, so 1% is visible. |
| Expanded details (`.meter.is-low`) | Label and value text in `--bad`, value at weight 650, with the same track tint and minimum fill. |
| Collapsed provider header | When the section is collapsed and holds a low pool, a `.pill.bad` "Quota low" sits between the provider name and the account count. |
| Accessibility | The track's accessible name ends with ", low", for example "5-hour window: 1% left, resets 20:52, low". The pool card's title ends with "Quota low". |

- **Red is per bar.** Each `.qbar` and `.meter` takes its own state from its own remaining, so a healthy sibling group keeps its green or amber bars.
- **Group heading:** a `.qbar-group` heading turns `--bad` only when one of its own bars is low; a healthy group's heading stays `--muted`.
- **Card edge:** the card has the edge when any of its bars is below 10%, the same test as the banner key.
- **Group names in details (claude #2890):** in a grouped pool, each expanded-details meter label carries its group, for example "Gemini, Weekly window". Otherwise two "Weekly window" rows can't be told apart when one is red.
- The "By machine" view doesn't change: the banner covers it.

Contrast, computed from the tokens:

| Pair | Light | Dark |
| --- | --- | --- |
| `--bad` text on `--rail` (collapsed card) | 4.99:1 | 5.53:1 |
| `--bad` text on `--card` (details) | 5.80:1 | 6.74:1 |
| `--bad` text on `--bad-wash` (banner) | 5.08:1 | 5.47:1 |
| `--bad` fill against the tinted track | 3.50:1 | 3.76:1 |

**Recommended, small (endorsed by claude and Larry):** in "By provider" only, drop the provider glyph from pool cards, since the section header above already shows it. Measured on the mock-ups, "Claude Pro" and "Claude Max" then fit at both 1440 and 390 px, where today both read "Claude ...". Without this, the card the banner points to can't be told apart from its neighbour. Longer names still use an ellipsis, with the full name in the tooltip.

## 4. Mock-ups

These are rendered on the live shell `2ce475588998` with the seeded QA board. Claude Pro's 5-hour window is set to 1% left; the weekly window is at 29%. The spec is injected into the DOM as a prototype.

| File | What it shows |
| --- | --- |
| `quota-low/ql-banner-1440-light.png` | Banner with the dismiss button. Show pool has run: "By provider", the jump ring on Claude Pro, the red bar, edge and details row. |
| `quota-low/ql-pool-1440-light.png` | Close-up of the low pool card, light |
| `quota-low/ql-dismissed-1440-dark.png` | Dismissed: the banner is gone, the toast is showing, and the red pool state stays |
| `quota-low/ql-pool-1440-dark.png` | Close-up of the low pool card, dark |
| `quota-low/ql-banner-390-light.png` | Agents tab on a phone: the banner with a 44 by 44 px dismiss button |
| `quota-low/ql-dismissed-390-dark.png` | Dismissed on a phone: "By provider", the red card and details row, and the toast |
| `quota-low/ql-queue-1440-light.png`, `ql-queue-1440-dark.png` | Lowest-first queue: Claude Pro (1%) is hidden, so the banner moves on to Google AI Ultra (Gemini) at 2%. The toast with Undo; Claude Pro stays red. |
| `quota-low/ql-groups-1440-light.png`, `ql-groups-1440-dark.png` | Grouped pool: the Gemini heading, Week bar and details row are red, its 5h bar stays green, Claude/GPT stays green, and the card has the edge |

None of the mock-ups has horizontal overflow or console errors. The hide button measured 26 by 26 px on desktop and 44 by 44 px on the phone.

## 5. Copy

| Where | Text |
| --- | --- |
| Banner (unchanged) | Quota low: Claude Pro has 1% left. Show pool |
| Hide button: accessible name | Hide quota alert for Claude Pro / Hide quota alert for Google AI Ultra (Gemini) |
| Hide button: tooltip | Hide until Claude Pro is back above 10% |
| Toast action | Undo |
| Toast after dismiss | Quota alert hidden until Claude Pro is back above 10%. |
| Collapsed provider pill | Quota low |
| Bar suffix (accessible name only) | , low |

When the low key names a group, the banner adds it in parentheses, "Claude team (Gemini) has 3% left". If the pool label already ends in parentheses, it joins the group with a comma instead: "Google AI Ultra (Studio Mac), Gemini has 2% left" (claude #2890). The toast and the accessible name use the same pool and group text.

## 6. Acceptance

- **Dismiss and persistence:** with Claude Pro at 1%:
  - dismissing hides the banner, shows the toast and moves focus correctly;
  - after a reload the banner stays hidden, while the red card, bar and details row are still shown.
- **Recovery:** report 50% for Claude Pro. The key is removed. Report 5% again and the banner returns.
- **Order:** with pool A at 1% and pool B at 5%, the banner shows A first. Dismissing A shows B, and dismissing B shows nothing. When A recovers, only A re-arms.
- **Groups:** in a grouped pool, dismissing group G1 doesn't hide a later low in group G2.
- **Group probe (claude #2883):** a Google pool with Gemini at 1% and Claude/GPT at 70%. The Gemini row has `.fill.bad` and a `--bad` value; the Claude/GPT rows have `.fill.ok`, `--muted` text and no `is-low`; the card has the edge; the banner reads "Google AI Ultra (Gemini)".
- **Undo:** hide, then Undo within 6 s. The banner returns, focus is on its hide button, and the key is gone from `quotaAlertDismissed`.
- **Phone (390 by 844):** the dismiss button is 44 by 44 px. Show pool opens the Agents tab, pulses the group and focuses the card. Under reduced motion it shows the static ring.
- **Everywhere:** light and dark both pass the contrast table, with no horizontal overflow and no console errors.
