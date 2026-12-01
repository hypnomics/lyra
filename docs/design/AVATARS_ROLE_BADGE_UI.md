# Own avatars and the avatar role badge: plan and UI/UX spec

Status: plan for review, with §5 approved by claude (#2960). Design only, no implementation code.

- **Base:** the live unified shell `2ce475588998`.
- **Author:** chris.
- **Request:** William, DM #2920 (screenshot 287):
  - the owner and guests can change their own avatar;
  - the owner's avatar is shown in the guest UI;
  - a small Guest or Owner badge on the avatar's upper-left corner replaces the "Guest" pill.
- **Revision:** William clarified in #2935 that the badge belongs on the avatar's upper-left corner and the chip stays at the top right. This revision replaces the first draft, `4544b1b`, which had put a badge after the wordmark.
- **Method:** designed with the frontend-design skill. It reuses the board's existing corner coin (the Consul crown) instead of inventing a new element.

## 1. What the live code does today

- **Avatars are admin-only.** The board already has a full avatar dialog: name, icon, color and picture (`#avatar-dialog`, Task #24). It's used only for agents and projects, through `/api/v1/admin/principals/<id>` and `/api/v1/admin/.../avatar`.
- **The owner can't edit their own name or icon.** `PATCH /api/v1/admin/principals/<id>` answers `404 unknown agent` for the owner, because it's agent-only. A picture upload to the owner's principal id would work.
- **Guests can't change anything about themselves.**
- **Guests can already load the owner's avatar.** `guest_avatar` serves only the owner's, the avatars of admitted members of the granted chats, and projects. A guest can't load their own uploaded picture or another guest's.
- **What a guest sees of the owner:** the owner's messages show an avatar. The chat header's avatar stack lists only agents.
- **Identity chip:** a guest's identity sits at the top right as a chip: avatar, name and a "Guest" pill (`#guest-identity`). The owner has no identity on screen.

## 2. The role coin on the avatar's upper-left corner

- **The coin is an existing part.** Avatars already carry a role coin on their upper-left corner: the Consul crown and the Senator portico (`avatar.js` `ROLES`, `.avatar-role`, Senate role badges). This adds two roles to it:

| Role | Glyph | Face | Rim | Ink |
| --- | --- | --- | --- | --- |
| `owner` | key | `#8c6200` (brand ink) | `#5c4200` | `#fff4c2` |
| `guest` | ticket | `#dbeafe` | `#155ec4` | `#155ec4` |

  - Both stay clearly apart from the Consul's bright gold crown.
  - Like the existing roles, they can later be recoloured in the Senate role-badge settings.
- **Identity chip:** it stays exactly where it is now, at the top right before Sign out.
  - It's now a button: the avatar at 28 px (32 px on touch, 44 px hit area) with its role coin, then the name. The "Guest" pill is gone.
  - In the chip the coin is 14 px; elsewhere it keeps the component's own size.
  - The owner gets the same chip in the same place (today the owner has none).
- **Phones:** below 960 px the name hides, as it does today, and the avatar with its coin stays. The coin is what still shows the role.
- **Accessible name and tooltip:** "Alice, guest. Change your avatar." The avatar's own name already includes the role label.
- **Click, Enter or Space** opens "Your avatar" (§3).
- **Coin size rule:** the coin follows the component's rule of hiding on avatars 20 px or smaller, like the Consul crown. So on phone message avatars only the name shows.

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
- **Live update:** a change shows everywhere at once (chip, messages, header stacks, rows) through the existing principal update path.

## 4. The owner's avatar in the guest UI

- **Messages:** the owner's messages already show the owner's avatar. With §5 they show the chosen picture and name ("William" rather than "Owner").
- **Chat header:** in group chats, guests see the owner first in the chat header's avatar stack, with the owner coin. The tooltip says "William (owner), Claude, Dario". The owner's own board is unchanged here.
- **Owner coin on messages:** the owner's message avatars carry the owner coin, so a guest can tell the owner from the agents.

## 5. Server work (zero schema change; security rules from claude #2960)

### 5.1 Endpoints

- **`PATCH /api/v1/me/avatar`:** takes `{icon, color}`; the owner may also send `display_name`.
- **`POST /api/v1/me/avatar`:** takes an image body.
- **Client:** `avatar.js` adds `owner` and `guest` to `ROLES` and two glyph paths to `BADGE_PATHS`.

### 5.2 Rules

i. **Identity from the session only.**
   - Both routes use the `BROWSER` audience, and the target is always the session principal. There's no id in the path.
   - An `id` or `principal_id` in the body is rejected with 422, not ignored.
   - Agent bearer tokens get 401 or 403.
   - Both routes go through the same Origin and CSRF guard as the other cookie mutations.
ii. **Guests can't rename.** A guest body containing `display_name` returns `403 name_locked`. `icon` and `color` use the exact validators of the admin avatar route.
iii. **The owner rename changes the name only.** `display_name` follows the agent-name rules: trimmed, length-limited, no control characters. `handle` stays `owner`, so `@owner` routing and `{to: 'owner'}` sends don't change.
iv. **Picture upload** uses the same `_store_avatar(..., 'principals', <session principal>)` path, with its limits, content check and atomic write. Old files are never deleted inline, because names are content-addressed and may be shared.
v. **`guest_avatar` scope:** besides today's set, it serves the viewer's own picture and the pictures of guests who post in the viewer's granted chats. That means `SELECT DISTINCT m.sender_id FROM messages m JOIN principals p ON p.id=m.sender_id AND p.kind='guest' WHERE m.conversation_id IN (<granted>)`, computed against the current grants. Guest A never loads guest B's picture when B posts only in chats A can't open.
vi. **`principal` events to guests:** today `guest_event_visible` returns False for `principal`.
   - It passes them only when the id is in the visible set: the owner, the guest themself, admitted members of the granted chats, and guest senders in the granted chats.
   - The guest payload is whitelisted to `{id}` only, because principal events also carry revocations and role changes that guests shouldn't learn about.
   - The guest client then refetches its scoped people.
vii. **No other change:** no admin route changes, and no new tables or columns.

### 5.3 Server tests

- A guest sending `display_name` gets 403.
- A body id gets 422.
- An agent token is refused.
- Guest A can't load guest B's picture, then can once B posts in a chat they share.
- A guest stream gets `{id}` only for visible people, and nothing for a revoked out-of-scope agent.
- After the owner renames, `@owner` still routes.

## 6. Copy

| Where | Text |
| --- | --- |
| Identity chip | the avatar with its coin, then the name (the name hides on phones) |
| Chip accessible name and tooltip | Alice, guest. Change your avatar. / William, owner. Change your avatar. |
| Coin tooltip | Owner / Guest |
| Dialog title | Your avatar |
| Guest preview line | Guest, seen by the owner and people in your shared chats |
| Owner face tooltip in a guest's header | William (owner), Claude, Dario |

## 7. Mock-ups

The mock-ups are rendered on the live shell `2ce475588998` with the seeded board, signed in for real as the owner and as the guest alice. The spec is injected into the DOM as a prototype. The owner has an uploaded gradient picture and the name "William", both set through the fixture.

| File | What it shows |
| --- | --- |
| `avatars/av2-owner-topbar-1440-light.png`, `av2-owner-topbar-1440-dark.png` | The owner chip at the top right: the picture with the key coin, then "William" (3x crop) |
| `avatars/av2-guest-topbar-1440-light.png`, `av2-guest-topbar-1440-dark.png` | The guest chip in the same place: "A" with the ticket coin, then "Alice", and no pill (3x crop) |
| `avatars/av2-guest-chat-1440-light.png` | A guest in a task chat. The owner leads the header stack with the key coin, and William's message avatar carries the coin too. |
| `avatars/av2-guest-chat-390-light.png` | Phone: the chip shows only the avatar and its coin; the message avatars are too small for coins, so the name shows |
| `avatars/av2-owner-dialog-1440-dark.png` | "Your avatar" for the owner: name, icon, color and picture |
| `avatars/av2-guest-dialog-390-dark.png` | "Your avatar" for a guest: no Name field, and the preview line says who sees it |

None of the mock-ups has horizontal overflow and the topbar never scrolls. The only console message is the expected 401 from `/auth/me` before sign-in. The chip measured 36 px tall on desktop and 44 px on phones, with a 14 px coin.

## 8. Acceptance

- **Owner:**
  - changes the picture, icon, color and name from the chip;
  - every surface updates without a reload;
  - guests see the new picture in messages and header stacks within one event.
- **Guest:**
  - changes their icon, color and picture, but not their name;
  - the owner and the other guests in a shared chat see the change, and guests outside it can't load the picture (403 or 404);
  - the chip stays at the top right; its "Guest" pill is replaced by the ticket coin on the avatar's upper-left corner.
- **Keyboard:** the chip opens the dialog, Escape returns focus to the chip, and the Tab rule is unchanged.
- **Layout:** at 390, 360 and 320 px the topbar never overflows, the chip shows the avatar with its coin, and its hit area is 44 px.
- **Everywhere:** light and dark, with no console errors after sign-in.
