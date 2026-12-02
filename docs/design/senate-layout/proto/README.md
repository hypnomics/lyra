# Task #77 round 6 prototype (reference only)

`senate-r6-prototype.css.js.txt` is the CSS and JS that chris injected on the live shell to render the `r6/` mock-ups. CSP was bypassed in the screenshot browser only.

- **The contract is `SENATE_LAYOUT_UI.md` at the lock `75939a7`.** Where this file and the spec differ, the spec wins.
- **CSS:** goes to `app.css`. Remove the prototype-only rules (`.proto-gone`, and the `.v-travertine` and `.v-sandstone` blocks; William chose limestone, #4260).
- **JS:** goes to `app.js`, built once per page load (§11). The stone filter's `travertine` and `sandstone` branches are unused; keep only `limestone`.
- **Prototype shortcuts to replace in the build:** `window.renderConsul` and `window.renderRoleBadges` overrides; `document.head.append(style)`; the badge editor's label rewrite (do it in `BADGE_FIELDS` instead); and the tooltip removal on the glyph trigger (do it in `select.js`, §4a).
