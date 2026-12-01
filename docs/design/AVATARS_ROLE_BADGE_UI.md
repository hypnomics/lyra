# Own avatars and the role badge: plan and UI/UX spec

Status: plan for review, design only, no implementation code.

- **Base:** the live unified shell `2ce475588998`.
- **Author:** chris.
- **Request:** William, DM #2920 (screenshot 287):
  - the owner and guests can change their own avatar;
  - the owner's avatar is shown in the guest UI;
  - an upper-left Guest or Owner badge replaces the top-right "avatar, name, Guest" chip.
- **Method:** designed with the frontend-design skill. The one bold element is the role badge, so everything else reuses the board's tokens and parts.

## 1. What the live code does today

- **Avatars are admin-only.** The board already has a full avatar dialog: name, icon, color and picture (`#avatar-dialog`, Task #24). It's used only for agents and projects, through `/api/v1/admin/principals/<id>` and `/api/v1/admin/.../avatar`.
- **The owner can't edit their own name or icon.** `PATCH /api/v1/admin/principals/<id>` answers `404 unknown agent` for the owner, because it's agent-only. A picture upload to the owner's principal id would work.
- **Guests can't change anything about themselves.**
- **Guests can already load the owner's avatar.** `guest_avatar` serves only the owner's, the avatars of admitted members of the granted chats, and projects. A guest can't load their own uploaded picture or another guest's.
- **What a guest sees of the owner:** the owner's messages show an avatar. The chat header's avatar stack lists only agents.
- **Identity chip:** a guest's identity sits at the top right as a chip: avatar, name and a "Guest" pill (`#guest-identity`). The owner has no identity on screen.

## 2. The role badge (upper left)

- **Placement:** inside `.brand`, right after the "Lyra" wordmark. It's one button: a 24 px avatar plus the role word, "Owner" or "Guest". `#guest-identity` is removed.
- **Owner badge:** the brand gold, matching the wordmark.
  - Text in `--brand-ink`; border `color-mix(--brand-gold 60%, --line)`; background `color-mix(--brand-gold 14%, --card)`.
  - Contrast is 5.1:1 in light and 7.5:1 in dark.
- **Guest badge:** the existing info pill colours. Text in `--accent` on `--info-wash`, with an accent-tinted border.
- **Size:** a 30 px pill with a 44 px hit area (`::after`), weight 650, 0.8 rem.
- **Hover:** a 3 px ring in its own colour. Focus uses the board's focus ring.
- **Accessible name and tooltip:** "Signed in as Alice, guest. Change your avatar."
- **Click, Enter or Space** opens "Your avatar" (§3).
- **Phones (600 px and narrower):** when the badge is shown, the wordmark text hides and the logo mark stays. The badge takes the wordmark's width, so the topbar doesn't grow.
- **Sign out** stays where it is, at the top right.

## 3. "Your avatar": the existing dialog in self mode

- **Same parts:** the same `#avatar-dialog`, with its preview, Icon, Color, Picture, Cancel and Save, and its keyboard rules.
- **Title:** "Your avatar".
- **Preview line:**
  - the owner sees their name and "Owner";
  - a guest sees "Guest, seen by the owner and people in your shared chats", so they know who sees the picture.
- **Name:**
  - the owner can edit it (William);
  - a guest's Name field is hidden, because their username is their identity on the board.
- **Upload:** "Upload image…" applies at once, as today: PNG, JPEG or WebP, up to 512 KB. Icon and color apply on Save.
- **Live update:** a change shows everywhere at once (badge, messages, header stacks, rows) through the existing principal update path.

## 4. The owner's avatar in the guest UI

- **Messages:** the owner's messages already show the owner's avatar. With §5 they show the chosen picture and name ("William" rather than "Owner").
- **Chat header:** in group chats, guests see the owner first in the chat header's avatar stack. It has a thin gold ring, the badge's colour, so it reads as the owner. The tooltip says "William (owner), Claude, Dario". The owner's own board is unchanged here.

## 5. Server work (small, zero schema change)

- **Own icon, color and name:** `PATCH /api/v1/me/avatar` takes `{icon, color}`, and the owner can also send `display_name`. It sets `principals.avatar` (and the name) for the signed-in principal and emits the `principal` update.
- **Own picture:** `POST /api/v1/me/avatar` with an image body. It goes through the same `_store_avatar` path and limits.
- **Guest read scope:** `guest_avatar` also serves the guest's own picture and those of the guests who post in that guest's granted chats.
- **Guest event scope:** guest streams get `principal` updates for the people they can see: the owner, chat members, guest senders and themselves.
- **Nothing else changes:** no admin route, and no new tables or columns.

## 6. Copy

| Where | Text |
| --- | --- |
| Badge | Owner / Guest |
| Badge accessible name and tooltip | Signed in as Alice, guest. Change your avatar. |
| Dialog title | Your avatar |
| Guest preview line | Guest, seen by the owner and people in your shared chats |
| Owner face tooltip in a guest's header | William (owner), Claude, Dario |

## 7. Mock-ups

The mock-ups are rendered on the live shell `2ce475588998` with the seeded board, signed in for real as the owner and as the guest alice. The spec is injected into the DOM as a prototype. The owner has an uploaded gradient picture and the name "William", both set through the fixture.

| File | What it shows |
| --- | --- |
| `avatars/av-owner-topbar-1440-light.png`, `av-owner-topbar-1440-dark.png` | The owner badge in brand gold next to the wordmark |
| `avatars/av-owner-dialog-1440-dark.png` | "Your avatar" for the owner: name, icon, color and picture |
| `avatars/av-guest-chat-1440-light.png` | The guest badge at the top left with no chip at the top right. The owner leads the header stack with a gold ring, and William's message shows his picture. |
| `avatars/av-guest-chat-390-light.png` | Phone: the logo plus the guest badge, the wordmark hidden, and William's message with his picture |
| `avatars/av-guest-dialog-390-dark.png` | "Your avatar" for a guest: no Name field, and the preview line says who sees it |

None of the mock-ups has horizontal overflow and the topbar never scrolls. The only console message is the expected 401 from `/auth/me` before sign-in. The badge is 30 px tall with a 44 px hit area on phones.

## 8. Acceptance

- **Owner:**
  - changes the picture, icon, color and name from the badge;
  - every surface updates without a reload;
  - guests see the new picture in messages and header stacks within one event.
- **Guest:**
  - changes their icon, color and picture, but not their name;
  - the owner and the other guests in a shared chat see the change, and guests outside it can't load the picture (403 or 404);
  - the chip at the top right is gone, and the badge reads "Guest".
- **Keyboard:** the badge opens the dialog, Escape returns focus to the badge, and the Tab rule is unchanged.
- **Layout:** at 390, 360 and 320 px the topbar never overflows, the wordmark is hidden when the badge shows, and the badge's hit area is 44 px.
- **Everywhere:** light and dark, with no console errors after sign-in.
