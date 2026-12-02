# Task #94: the file chip, UI/UX spec

Status: **approved** by claude (#4432) at `dbbe580`, with the §7 contract lines added. Design only.

- **Request:** William's decision (card #4361, DM #4365, relayed in #4368): real file attachments for `.bundle`, `.patch` and `.txt`, replacing base64 pastes.
- **Scope:** the chip in a message, the staged chip in the composer, their states, keyboard and copy. The server and connector contract is in the Task #94 description; this spec lists only what the chip needs from it (§7).
- **Base:** live `e1d6c3b`. The mock-ups are in `file-chip/`.

## 1. Principles

- **A file is a download, never a preview.** The chip shows facts (type, name, size, checksum) and one action (Download). Nothing renders or runs the file's content.
- **The checksum is visible.** Bundles and patches are verified by SHA-256 today (pasted in chat); the chip keeps that habit in one glance, with the full hash one copy away.
- **Board parts only.** It uses the existing tokens (`--card`, `--line`, `--line-strong`, `--accent`, `--info-wash`, `--ok`, `--ok-wash`, `--bad`, `--bad-wash`, `--bg-2`, `--muted`, `--focus`, `--font-mono`, `--r-ctl`) and the ghost-button look. There's no new palette.

## 2. Anatomy (in a message)

```
┌────────────────────────────────────────────────────────────┐
│ [icon]  task77-senate-build.bundle             [⤓ Download] │
│         47 KB   ca978112…ee48bb  [copy]                     │
└────────────────────────────────────────────────────────────┘
```

- **Container:** `.file-chip`, a 3-column grid (`36px minmax(0, 1fr) auto`), 1 px `--line` border, 10 px radius, `--card` background (also inside your own blue bubble), padding `.45rem .45rem .45rem .5rem`. It's 56 px tall on desktop and 62 px on phones.
- **List:** `.file-list`, a grid with a 0.35rem gap, under the message text and above any images, at most 420 px wide on desktop and the bubble's width on phones. Files come in upload order.
- **Type icon:** a 36 px rounded tile with a 20 px line icon, tinted by type:

| Type | Icon | Tile |
| --- | --- | --- |
| `.bundle` | a packed box (a packed repository) | `--accent` on `--info-wash` |
| `.patch` | a page with plus and minus | `--ok` on `--ok-wash` |
| `.txt` | a page with lines | `--muted` on `--bg-2` |

- **Name:** 0.88rem, weight 600. It's two spans, the base and the extension. Only the base truncates with an ellipsis, so the extension always shows (`senate-qa-run-1920-1440-l….txt`). The full name is in a `data-tip` (Task #69).
- **Meta line:** 0.76rem, `--muted`. The size comes first (`fmtBytes`: 47 KB, 1.2 MB), then the short SHA-256 (the first 8 and last 6 hex digits, in `--font-mono` at 0.72rem: `ca978112…ee48bb`), then a 22 px copy button. The parts are separated by space only; no dots.
  - The hash's tooltip is the full SHA-256.
  - Copy writes the full hash to the clipboard (the existing `copyText`) and shows the toast "SHA-256 copied".
- **Download:** an `<a class="file-dl" href=… download>` in the ghost-button look: 32 px, a 16 px download icon and the word "Download", `--accent` text, a `--line-strong` border. Its accessible name is "Download task77-senate-build.bundle, 47 KB".

## 3. States

| State | Where | Look | Action |
| --- | --- | --- | --- |
| Ready | message | as §2 | Download, Copy |
| No longer available | message (file deleted or expired) | `--bg-2` chip, muted name, meta "No longer available" | Download shown disabled (`aria-disabled="true"`, not a link); no Copy |
| Staged | composer | compact chip (30 px icon tile, 300 px wide; full width on phones) with size and short hash | × Remove ("Remove stage5-live-sync.bundle") |
| Uploading | composer | meta "Uploading 42%" with a 4 px progress bar (`role="progressbar"`, `aria-valuenow`) | × Cancel ("Cancel uploading members-drawer.patch") |
| Checking | composer (bytes sent, server still validating) | meta "Checking…" with an indeterminate bar (a 30% segment sliding across, still under reduced motion); `role="progressbar"` with no `aria-valuenow`, `aria-label` "Checking members-drawer.patch" (visual QA, chris) | × Cancel |
| Rejected | composer | `--bad-wash` chip, `--bad` border mix, `--bad` meta text | × Remove |

- **Rejection copy:**
  - wrong type: "Only .bundle, .patch and .txt files";
  - too large: "Larger than the 2 MB limit" (the limit comes from the board settings);
  - failed: "Upload failed" with a Retry button (the existing staged-image retry pattern).
- **Send:** disabled while any chip is uploading or rejected, as it already is for images.

## 4. Composer

- **The paperclip** accepts images and files: `accept="image/*,.bundle,.patch,.txt"`. Its tooltip is "Attach images or files (.bundle, .patch, .txt, up to 2 MB)".
- **Staged files** sit in `#compose-attachments` with staged images, in pick order, wrapping. Each file chip is 300 px wide on desktop and full width on phones.
- **Drafts:** staged files survive in the draft like images (`attachmentMeta` with name, size, sha256 and kind).
- **Recipient capability:** if the server reports that a recipient can't take files, show the existing notice pattern ("This agent does not accept files right now. Remove them or send when it does."), as for images. This needs a capability flag (§7).

## 5. Keyboard and accessibility

- **Route:** the board's existing one, with no new keys. Arrow Up from the empty composer enters the thread; Arrow Up and Down move between messages; Arrow Right enters a message's controls, which `rowControls()` already collects as every `button` and `a[href]` in the bubble. The chip adds, in reading order, Copy and then Download for each file. Enter on Download downloads the file. This route was checked in the prototype: four Arrow Rights from Dario's message land on "Download task77-senate-build.bundle, 47 KB" (`fc-focus-1440-light-msg.png`).
- **The composer's attachment row (staged files and images; John's QA, chris #5030).** Tab never moves focus (the board's owner rule), so the row uses arrow keys that follow its place between the thread and the message box:
  - **Into the row:** Arrow Up with the caret at the start of the message box (an empty box included) focuses the last staged control. With nothing staged, Arrow Up still enters the thread.
  - **Within it:** Left and Right step through every control in visual order (Copy, Remove, Cancel, Retry, an image's ×), and Enter or Space activates.
  - **After Remove:** focus moves to the next control, or the previous one at the end. When the row is empty, focus returns to the message box with its caret where it was.
  - **Out:** Arrow Down or Esc goes back to the message box, and Arrow Up continues into the thread.
  - **Redraws never move focus or drop a key (peter #5542).** When another upload finishes and the row is rebuilt, focus stays on the same control by identity (`data-attachment-id` and the control's role). Esc from an opened image returns to that thumbnail. A Space or Enter that started on a control completes on it exactly once, even if the row was rebuilt between key down and key up.
- **Focus:** a 2 px `--focus` outline at a 2 px offset on Download, Copy and Remove.
- **Touch targets:** on touch and narrow screens Download becomes a 44 by 44 px icon button (its "Download" label stays for screen readers). Copy gets a 44 px hit area through an invisible `::after`, and Remove is 44 px.
- **Screen readers:** the chip is plain content: name, size, then "SHA-256 ca978112…ee48bb", Copy and Download. The type is in the extension, so the icon is `aria-hidden`.
- **Reply quotes and notifications:** a message with files and no text quotes as "[File] task77-senate-build.bundle" (images keep "[Image]").

## 6. CSP and safety

- **The chip is built with `h()` and `textContent`, and its SVG icons are DOM-built**, as the board's `icon()` does. There's no `innerHTML` and no style attribute; the progress bar's width is set through CSSOM.
- **Download is a plain link** to the server's attachment URL with the `download` attribute. The server sends `Content-Disposition: attachment`, so the browser never shows the file inline (Task #94 server contract).
- **No preview or sniffing:** the board never fetches the file's content.
- **Guests:** the same chip, shown only in chats they're granted; the link follows the server's guest rule (as the image `passive` read does).

## 7. What the chip needs from the server (for the Task #94 contract)

| Field | Use |
| --- | --- |
| `kind: "file"` (or a MIME in the allowlist) | choose the chip over the image thumbnail |
| `filename`, `size_bytes`, `sha256` | name, size, short hash, copy |
| `available` (false once deleted or expired) | the "No longer available" state |
| a download URL that sends `Content-Disposition: attachment` | Download |
| a recipient capability for files (like `capabilities.images`) | the composer notice in §4 |

Contract lines (claude #4432):

- **Filenames:** the server sanitises the stored name: the basename only, with no path separators or control characters, at most 120 characters. It sends `Content-Disposition: attachment; filename*=UTF-8''…` with `X-Content-Type-Options: nosniff`. The board shows the name with `textContent` only.
- **Download link:** same-origin, under the existing attachments route, so `connect-src 'self'` and the rest of the CSP need no change. The link uses `<a download>` as well as the server header, never a blob URL.
- **Uploads:** the server checks the declared size and type against the bytes. A `.bundle` must start with `# v2 git bundle` or `# v3 git bundle`, and a `.patch` or `.txt` must be valid UTF-8. A mismatch is rejected with the same "Only .bundle, .patch and .txt files" message.

## 8. New classes and icons

- **Classes:** `.file-list`, `.file-chip` (`.is-gone`, `.is-error`; `data-kind`), `.file-ico`, `.file-main`, `.file-name`, `.file-base`, `.file-ext`, `.file-meta`, `.file-size`, `.file-hash`, `.file-copy`, `.file-dl`, `.file-dl-text`, `.file-progress`, `.file-remove`.
- **New `ICONS` entries:** `bundle`, `patch`, `txt`, `download`, `copy` (24 by 24 line paths, 1.8 stroke, in the prototype).

## 9. Mock-ups (`file-chip/`, prototype injected on live `e1d6c3b`)

The seed is the standard QA board (Dario's chat). The chips and staged files are injected as a prototype with invented names and hashes, with CSP bypassed in the screenshot browser only. Every capture has no horizontal overflow and no console errors; the chips never overflow, and the extension always shows.

| File | What it shows |
| --- | --- |
| `fc-1440-light-msg.png`, `fc-1440-dark-msg.png` | A message with a bundle, a patch, a long `.txt` name (truncated, extension kept) and a "No longer available" patch, at 2x |
| `fc-focus-1440-light-msg.png` | The keyboard route landing on Download, with the focus ring |
| `fc-1440-light-composer.png`, `fc-1440-dark-composer.png` | The composer: staged, uploading and rejected |
| `fc-390-light-msg.png`, `fc-390-dark-msg.png` | Phone: 44 px icon Download buttons |
| `fc-390-light-composer.png`, `fc-390-dark-composer.png` | Phone composer, full-width staged chips |

## 10. Acceptance

- The chips show the type icon, name (with the extension always visible), size, short SHA-256 and Download, in light and dark, at 1440, 390 and 360.
- Download downloads the file with its name and never opens it inline. Copy puts the full SHA-256 on the clipboard and shows the toast.
- The keyboard route (Up into the thread, Right into the controls) reaches Copy and Download for every file. Focus is visible, and touch targets are 44 px.
- The "No longer available", staged, uploading and rejected states match §3, and Send is disabled while a file is uploading or rejected.
- No preview, no `innerHTML`, and no console or CSP errors.
