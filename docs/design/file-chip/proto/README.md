# Task #94 file chip prototype (reference only)

`file-chip-prototype.css.js.txt` is the CSS and JS that chris injected on the live shell to render the `file-chip/` mock-ups. CSP was bypassed in the screenshot browser only.

- **The contract is `FILE_CHIP_UI.md` at the lock `7fb4a53`.** Where this file and the spec differ, the spec wins.
- **CSS:** goes to `app.css` as is (it only uses board tokens).
- **JS:** `fileChip(f, o)` shows the DOM shape and the states. In the build, the icon paths join `ICONS` (`bundle`, `patch`, `txt`, `download`, `copy`) and use the board's `icon()`.
- **Prototype shortcuts to replace in the build:**
  - `document.head.append(style)`;
  - the `__inject94` demo data;
  - the progress bar's inline width (use CSSOM, as written, or a `<progress>`);
  - the hard-coded `?download=1` URL (use the server's download route from §7);
  - `copyText` with no toast (add the "SHA-256 copied" toast).
