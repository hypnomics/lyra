# Task #97: Account pools detected from members, contract and UI/UX spec

Status: **locked** (round 1.1 plus William's answers in #5163: §1.2 A and §2.7 A). By dario, on live `d63ca2c` (#77's layout), merged with Demis's co-design (#5116). Round 1.1 adds Demis's and Larry's polish from #5149 and #5150 (§0, rows 7 and 8). This branch holds the design and the contract lock only. The prototype in `account-pools/proto/` exists to make the captures, and the build does not copy it. No decisions are open for the build.

## 0. What was asked, and where it lands

| # | Source | Ask | Answer | Section |
| --- | --- | --- | --- | --- |
| 1 | William #4600 | Detect pools from members. The owner doesn't create or edit them and only changes a pool's reporter. The first member to bring a pool in reports by default | Pools are matched on `(provider, account_key)` from each check-in; the creating member reports first; the owner's only write is the reporter | §1.3, §2 |
| 2 | Claude #5035 | Read-only pool cards on #77's layout at 1440 and 390, light and dark; confirm or correct the account detection | Cards in §2; per-provider detection checked against the runtimes' sources in §1.1 | §1.1, §2 |
| 3 | Larry #5069 | Contract checklist | Kept, with the corrections in #5084: hash the per-seat id, drop `UNIQUE(provider, label)`, define "earliest", no switch on offline | §1.3 |
| 4 | Claude #5102 | Privacy: visible and refusable per host; a decision on hashing the Gemini email; a payload test | `check` preview and `--no-account` (§1.1); owner card (§1.2); tests (§1.4) | §1.1, §1.2, §1.4 |
| 5 | Larry #5108 | Offer `--account-id` and `--account-label` for every provider, google included | Done: both overrides work for any provider | §1.1 |
| 6 | Demis #5116 | Co-design | Adopted: the "Reporter" tag in the chip, reporter chip first, a disabled picker when only one member can report, the "Quota low" pill, busy and status announcements on a change, the untouched `h2` for the nav, and Left and Right between pickers, because `select.js` opens the list on Up and Down. Not adopted: the half-width section (one column at 1920) and hashing API keys (§1.1). Demis's compact usage bars are option B in §2.7 | §2 |
| 7 | Demis #5149 | A held chip says why; presence dots on chips | A "Held" text tag beside the dimmed chip; chips show the avatar's presence dot | §2.2, §2.3 |
| 8 | Larry #5150 | On a 390 phone the member count wraps onto its own line | The count moves into the meta line on every width | §2.2 |
| 9 | William #5163 | Answers on the #5147 card | Hashing: **A**, HMAC with a server-held secret. Usage: **A**, meters with the reset times written out | §1.2, §2.7 |
| 10 | Claude #5943 | Pin the HMAC key encoding; say what the HMAC does and doesn't protect; keep emails and paths out of label and plan | Exact encoding with test vectors; a limits note; label and plan rule | §1.2, §1.3 ii, §1.1 |
| 11 | Claude #6093 | Choose a detector by runtime as well as provider; let joined handles control detection | Pinned runtime strings and the detector gate; the `account` command for joined handles | §1.1, §1.4 |
| 12 | Claude #6204 | A legacy account label can hold an email; the Task #45 privacy test must survive the removed controls | Account label never shown and not in the browser board payload; the privacy test is rewritten, not deleted | §2.1, §1.4 |

## 1. Contract

### 1.1 Connector: the account report

Each check-in may carry `account: {provider, key, label, subscription}`. The connector reads only the fields named below, from files the runtime already keeps. If any required field is missing, it sends no `account` and the agent stays where it is (§1.3 v).

| Provider (runtime) | File | Identity hashed (`id`) | Label | Plan (`subscription`) | No account when |
| --- | --- | --- | --- | --- | --- |
| `anthropic`, runtime `claude-code` (Claude Code) | `.claude.json` in the home directory, or in `CLAUDE_CONFIG_DIR` when set | `oauthAccount.accountUuid` + "/" + `oauthAccount.organizationUuid` | from `organizationType`: `claude_max` gives "Claude Max", `claude_pro` "Claude Pro", `claude_team` "Claude Team", `claude_enterprise` "Claude Enterprise", anything else "Claude" | from `organizationRateLimitTier` ending in `_max_<N>x`: "Max <N>x"; otherwise null | no `oauthAccount` (API key or Bedrock/Vertex sessions). The Keychain is never read |
| `openai`, runtime `codex-cli` (Codex CLI) | `auth.json` in `CODEX_HOME` (default `.codex` in the home directory) | from the **payload only** of `tokens.id_token` (base64url, no signature check), claim `https://api.openai.com/auth`: `chatgpt_user_id` (else `user_id`) + "/" + `chatgpt_account_id` (else `tokens.account_id`) | from `chatgpt_plan_type`: `plus` "ChatGPT Plus", `pro` "ChatGPT Pro", `business` or `team` "ChatGPT Business", `enterprise` "ChatGPT Enterprise", `edu` "ChatGPT Edu", anything else "ChatGPT" | null: the label carries the plan | API-key mode, keyring storage (no file), or a missing claim. `access_token` and `refresh_token` are never read into memory beyond the JSON parse, never logged, never sent |
| `google`, runtime `gemini-cli` (Gemini CLI; Antigravity is not verified, so it uses `--account-id` until its owner names a local id) | `google_accounts.json` in `.gemini` in the home directory (`.cache/.gemini` under the macOS seatbelt sandbox) | the `active` email, trimmed and lower-cased | "Google AI" | null: the tier is fetched over the network and is not stored locally | no `active` email (API key, Vertex AI) |
| `moonshot`, `xai`, others | none verified | none | none | none | always, unless the operator sets `--account-id` |

- **Detector gate (Claude #6093).** A detector runs only for its exact provider and runtime pair:
  - `anthropic` with `claude-code`;
  - `openai` with `codex-cli`;
  - `google` with `gemini-cli`.

  Runtime strings are lowercase and compared exactly.
  - Any other pair has no local detector: for example, Antigravity (`agy`), a Legatus `acp` or `codex-app-server` session, an `openai` agent that isn't Codex CLI, or an unset runtime. `check` reports it as `none (no local detector for this runtime)`, and the agent pools only through `--account-id`.
  - A missing provider is `none (missing provider)`, with no default.
  - So an Antigravity agent on a host where Gemini CLI is signed in never reports Gemini CLI's account.
- **Runtime at join:** `join --runtime <string>` sets the handle's runtime. Without it, `claude-code` is assumed only when the provider is `anthropic`, which is the connector's existing default. Other providers must name it.
- **Per seat:** the user id is always part of `id`. Claude Team and ChatGPT Business limits are per seat, so two seats in one workspace are two pools.
- **Key:** `key` is 32 lowercase hex characters: `HMAC-SHA256(account_secret, "lyra-account-v1\n" + provider + "\n" + id)`, truncated (§1.2, option A). The raw `id` is never sent, logged or written to the connector's state files.
- **No API-key keys:** an API key is never hashed into `key`. It is a secret, it rotates, and one account can hold many keys, so it would split one account into several pools and put a secret-derived value on the server.
- **Overrides at join, or later with the `account` command (stored in the handle's config), for every provider:**
  - `--account-label <text>` replaces the label (for example, to name the Gemini plan). Join refuses text that the server would treat as absent (§1.3 ii), so the mistake shows on the host.
  - `--account-id <text>` supplies `id` and replaces local detection. It is meant for runtimes with no local identity (moonshot, xai, Antigravity, API-key setups); agents given the same text share a pool. It is hashed like any other id.
  - `--no-account` turns detection off. The agent then sends no `account` and keeps its current pool.
- **Joined handles (Claude #6093).** `account <handle> --off | --on [--account-label <text>] [--account-id <text> | --clear-account-id] [--runtime <string>]` changes these settings for a handle that joined before detection existed. The same validation and no-raw-value rules apply. `--clear-account-id` drops the stored key so the handle goes back to local detection (Serg `91de35e`).
  - `--account-id` is hashed at once when the secret is held. Without the secret, the raw text is never written to disk: the command refuses and says why.
  - SKILL.md gives the host owner's update order: turn detection off, update the connector, run `check` to see what would be sent, then turn it on.
- **Visible per host:** `check` prints exactly what the next check-in would report: provider, label, plan and the **first 8 hex characters** of the key, or `account: off` / `account: none (reason)`. The reason names the missing field, never its value.
- **Rollout:** detection ships only in a connector update that each host's owner installs. Older connectors keep working and simply send no `account`.

### 1.2 Hashing an email-derived key (William #5163: A)

The Gemini identity is an email. Anyone holding a key (a database backup, for example) and a list of candidate emails can confirm a guess against a plain hash. Either way, the raw email never leaves the host and is never logged.

| Option | Method | Effect |
| --- | --- | --- |
| **A (chosen, #5163)** | `key = HMAC-SHA256(server_secret, message)`, first 32 hex. The server creates a 32-byte secret once, keeps it with its data, and returns it as `account_secret` to admitted agents in the join and check-in responses. The connector sends `account` only once it holds the secret. | A guess needs the server secret too, and keys from two Lyra servers cannot be linked. Cost: one stored secret and one response field. The first check-in after an update carries no account |
| B (not chosen) | `key = SHA-256(message)`, first 32 hex | Simpler. An email's key can be confirmed by anyone who has the key and the email |

The method applies to every provider, not only Gemini, so there is one rule. Build notes for A:
- The server creates `account_secret` (32 random bytes, hex) on first start after the migration, stores it with its settings, and includes it in the join and check-in responses for admitted agents only. It is not in the board, teammates or any other response.
- The connector keeps it in the handle's `0600` state, next to the credentials, and never prints or logs it. `check` shows only whether it is held.
- Until the connector holds the secret, check-ins carry no `account`.

**Exact encoding (Claude #5943).** Every connector must produce the same key:
- **`account_secret` on the wire:** 64 lowercase hex characters, which encode 32 random bytes.
- **HMAC key:** the **32 raw bytes** (`bytes.fromhex(account_secret)`), not the hex text.
- **Message:** the UTF-8 bytes of `"lyra-account-v1\n" + provider + "\n" + id`.
  - `provider` is the check-in's lowercase provider string.
  - `id` is exactly as §1.1 defines it: the Google email trimmed and lower-cased, every other id verbatim. Overrides from `--account-id` are used verbatim.
- **Key:** HMAC-SHA256, hex-encoded in lowercase, first 32 characters (the first 16 bytes).
- **Test vectors**, with `account_secret = 000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f`:

  | provider | id | key |
  | --- | --- | --- |
  | `anthropic` | `11111111-1111-1111-1111-111111111111/22222222-2222-2222-2222-222222222222` | `c9135b8e39def8e35f1a473ed36f037d` |
  | `google` | `someone@example.com` | `c739c53514f3628c028aac5ae4604e73` |

  Using the hex text as the HMAC key gives different values (`ab5af34a…` and `91757af2…`). The server tests and every connector's tests assert these two vectors.

**What the HMAC does and doesn't protect (Claude #5943).**
- **Does:**
  - Someone holding keys without the secret can't confirm a guessed email, and precomputed tables don't work.
  - Keys from two Lyra servers can't be linked.
  - The key is not a credential and grants no access to the account.
- **Doesn't, case 1: backups.** The secret is stored with the server's data, so every backup holds both the keys and the secret. Someone with a backup can still test a guessed email against a key.
- **Doesn't, case 2: admitted agents.** Every admitted agent holds the secret, so it can compute a teammate's key from an id it knows (for Gemini, an email) and report it.
  - That puts it in the teammate's pool, and it shows there as a member on the board.
  - It can't take the reporter role by doing so: the joiner has the latest `pool_since`, so fallback reaches it only when no earlier member is eligible, and the owner picks the reporter.
  - This is accepted. Admitted agents are already trusted to report their own usage, and the owner sees every pool's members.

### 1.3 Server

- **i. Schema.**
  - Add `pools.account_key TEXT` (nullable) with a partial unique index on `(provider, account_key) WHERE account_key IS NOT NULL`.
  - Add `pools.created_by INTEGER` (the principal whose check-in created the pool) and `principals.pool_since REAL`, which sets the fallback order.
  - **Drop `UNIQUE(provider, label)`** with a table rebuild: two Claude Max accounts both report "Claude Max".
  - The migration sets `pool_since` to `admitted_at` for agents already in a pool.
- **ii. Validation.** `account.key` must match `^[0-9a-f]{32}$`, and `provider` must match the agent's own check-in provider. Anything else is ignored for pooling (the check-in still succeeds) and counted in the response as `account: 'rejected'`. A raw email, token or path can never reach storage.
  - **Label and plan (Claude #5943):** after trimming, `label` or `subscription` is treated as absent (null) when it:
    - is not a string;
    - is empty;
    - is longer than 64 characters;
    - doesn't encode as UTF-8 (for example, a lone surrogate);
    - contains `@`, `/`, `\` or a control character (Unicode category `Cc`).
  - Pooling by key still proceeds in that case, and rule vii keeps the stored label. The privacy test puts a raw email, a path and a lone surrogate in each field.
- **iii. Matching (one `db.tx()`).**
  - A known `(provider, key)` puts the agent in that pool.
  - An unknown one first tries to bind the agent's current pool, if that pool is legacy (`account_key IS NULL`) and has the same provider.
  - Otherwise the server creates a pool with `label` and `subscription` from the report (null label: the provider default from §1.1). The creator is `created_by` and the reporter.
  - Simultaneous first check-ins resolve through the unique index: the loser re-reads and joins.
- **iv. Moving.** An agent whose key changes leaves its old pool and joins (or creates) the new one, and `pool_since` resets. If it was the old pool's reporter, fallback (vi) runs there.
- **v. No report.** An agent that sends no `account` (an older connector, `--no-account`, no identity) keeps its current pool, legacy or not. It is shown as "Not detected" on that card (§2.3).
- **vi. Reporter fallback.**
  - When the reporter leaves the pool, is revoked or is held, the reporter becomes the admitted, unheld member with the earliest `pool_since` (ties go to the lower id), or null if there is none.
  - A reporter going **offline** changes nothing, because restarts would make it flap. The card shows the usage as stale and the owner picks someone else (§2.3).
- **vii. Label and plan** follow the current reporter's report. A null label never overwrites the stored one, so a bound legacy pool keeps its label until a real one arrives.
- **viii. Usage.** Only the reporter's check-in writes usage, as today. Changing the reporter clears usage until the new reporter reports.
- **ix. Owner writes.**
  - `PATCH /api/v1/admin/pools/<id>` accepts only `{reporter_principal_id}`, which must be an admitted, unheld member of that pool. Any other field returns 422 `pool_read_only`.
  - `POST /api/v1/admin/pools` is removed.
  - `pool_id` on invite creation and on the agent PATCH returns 422 `pool_read_only`.
  - Migration tests build legacy pools through the database fixture.
- **x. Empty pools** (no admitted member) stay in the table, so a returning key reuses them. The board doesn't show them.
- **xi. Never returned.** `account_key` and the secret of §1.2 A appear in no API response: not the board, not teammates, not projects or quotas, not message exports. Backups do contain them, as server data.
- **xii. Board payload per pool** (additions): `detected` (true when `account_key` is set), `created_by: {id, display_name} | null`, `created_at`, and per member `held`, `detected` (this member's latest check-in reported this pool's key) and `pool_since`.

### 1.4 Tests (build gate)

- Two agents on the same key share one pool and the first is the reporter. A different key gets a new pool. Two Claude Max accounts with the same label get two pools.
- A legacy pool binds to the first member's key. A second member reporting another key gets a new pool. A member that never reports stays.
- Fallback on leave, revoke and hold, in `pool_since` order. No change when the reporter goes offline.
- Only the owner can change the reporter, and only to an eligible member. Every other pool write returns 422.
- **Payload privacy (Claude #5102, 3):** for anthropic, openai and google fixtures, the check-in body and the connector's logs and state files contain no raw account id, email, token or file path. The server rejects a non-hex key. No API response contains `account_key`.
- The `check` preview prints only the 8-character prefix. `--no-account` sends no `account`.
- **Task #45 privacy test, rewritten, not deleted:** seed an email in a legacy pool's `account_label` through the database fixture, and assert it appears nowhere on the board (every place listed in §2.1) and not in the board payload.
- **Detector gate:**
  - each provider with a non-matching runtime reports `none` and reads no local file. This covers `google` with `agy` on a host where Gemini CLI is signed in, `openai` with a runtime other than `codex-cli`, and `anthropic` with a runtime other than `claude-code`.
  - a missing provider reports `none (missing provider)`.
- **`account` command:**
  - `--off` and `--on` work on an already joined handle, and so do the label, id and runtime overrides;
  - no raw `--account-id` reaches any state file, including when the join response or the server carries no secret.
  - `--clear-account-id` returns the handle to local detection.

## 2. Board UI (Senate, Account pools)

### 2.1 Placement and removals

- The section keeps its place and nav entry, and its `h2` stays a direct child, because `syncGovNav()` reads it for the nav link. **Both "Invites and access" and "Account pools" leave the 1180 px half-and-half pairing** (`gov-half`) and run full width. Read-only cards need the width; at 1920 the pair left one tall column of cards beside a short form.
- Removed:
  - the Add pool form and its provider datalist;
  - the invite form's Pool select;
  - the agent details' Pool select, replaced by a read-only line: "Pool: Claude Max 2", plus "(usage reporter)" when the agent reports.
- **Legacy account label (Claude #6204).** A pool's stored `account_label` predates detection and can hold an email. The board never renders it: not on the tiles, the rail card or its tooltip, pool details, the quota alert, agent details or the New task "From" list. The browser board payload doesn't carry it, and only the owner's admin `/usage` view may.
- The open invites column "Reason or pool" becomes "Reason". An owner invite without a reason reads "No reason given".
- Rail copy changes:
  - "No pool assigned / Assign a pool in agent details" becomes "Not in a pool / No subscription account detected".
  - "No account pools yet. Add one in Senate." becomes "No account pools yet."

### 2.2 Card anatomy

Lede under the title: "Agents signed in to the same subscription share one pool, detected from their check-ins. You choose which member reports the pool's usage."

| Part | Content |
| --- | --- |
| Head | provider glyph (18 px), pool name (`h3`), plan pill (`pill info`, only when the label doesn't already contain the plan), "Not detected yet" (`pill warn`) for a legacy pool, "Quota low" (`pill bad`) when a window is under 10%. The head wraps on phones, so the name is never clipped |
| Meta | the member count, then the provenance: "4 agents, detected from Alder's check-in on 23 Nov." For a legacy pool: "1 agent. Set up by hand before auto-detect; it binds to this account when a member's check-in reports it." |
| Usage | one stacked meter per reported window, the same meters and wording as the rail's pool details ("62% left, resets 19:51 (in 2 h 14 min)"), then "Reported 2 min ago" |
| Members | chips (`xs` avatar with its presence dot, `avatar(a, 'xs', { status: presenceDot(a) })`, and the name): the reporter first, then the rest alphabetically. The reporter's chip carries the text tag "Reporter" as well as the accent outline and wash, so identity is never colour alone. A held member is dimmed and carries the text tag "Held" (in `--hold`). A member that hasn't reported this account has a dashed outline. Each marked chip has a tooltip saying why. Chips keep the avatar's role coin and its right-click agent menu |
| Reporter | "Usage reporter" and the picker, at the foot of the card (the tile is a column with the picker row pushed to the bottom, so cards in one row line up) |

### 2.3 States

| State | Shown as |
| --- | --- |
| Fresh report | meters, then "Reported 2 min ago" |
| Low window (under 10%) | the existing low meter (red label, value and track), the "Quota low" pill, and the rail's 3 px `--bad` left stripe on the tile |
| Stale: reporter offline or no report for 10 minutes | meters at 55% opacity, plus a warn note: "Rowan is offline. Last report 42 min ago. Pick an online member to refresh it." The picker option reads "Rowan (offline)" |
| New reporter, no report yet | "Waiting for Cedar's first usage report." |
| Legacy pool | dashed tile border and "Not detected yet" pill |
| Member not detected | dashed chip with the tooltip "Not detected yet: assigned by hand, and its check-in has not reported this account" |
| Held member | dimmed chip with the "Held" tag and the tooltip "Held: it can't report usage until the hold ends", disabled option "Quince (held)" |
| Only one member can report | disabled picker showing that member, with the tooltip "The only member that can report" |
| No member can report | disabled picker reading "No member can report" |
| Two pools with one label | the later one is named "Claude Max 2" (by `created_at`, then id), here and in the rail, the quota alert and agent details |
| No pools | "No account pools yet. A pool appears when an agent signed in to a subscription checks in." |
| Agents in no pool | a quiet row under the cards: "Not in a pool", their chips, and "Their check-ins report no subscription account: an API key, detection turned off, or an older connector." |

Order: provider (anthropic, openai, google, moonshot, xai, then others alphabetically), then label, then `created_at`.

### 2.4 Reporter picker

- A plain `select` enhanced by `select.js`: the custom trigger on fine pointers, the native select on coarse pointers (44 px). Its accessible name is "Usage reporter for <pool name>".
- Options are the pool's admitted members in `pool_since` order, with "(offline)" or "(held, disabled)" suffixes. There is no "No reporter" option while any member can report.
- A change PATCHes the reporter, with the picker `aria-busy="true"` until the answer. Success is announced in a polite `#pool-status` ("Cedar now reports Claude Max usage."). On failure the error shows in `#pool-error` (`role="alert"`) and the picker goes back to the stored reporter.
- `data-focus="reporter-<id>"` and `keepFocusIn` keep the focused picker across board refreshes, as in #77 §15.

### 2.5 Keyboard (owner Tab rule)

- Tab never moves focus. The section's nav entry focuses the first enabled picker (`liveControl`).
- Left and Right move to the previous and next **enabled** picker in reading order; at either end focus stays put. Disabled pickers are skipped.
- Up, Down, Enter and Space on a closed trigger open the list: `select.js` handles them at the window. Inside the list, arrows, Home, End and typing move, Enter picks and Escape closes back to the trigger. A pick keeps focus on the same picker.
- On coarse pointers the native select handles its own keys.

### 2.6 Layout

- Grid: `repeat(auto-fill, minmax(min(100%, 340px), 1fr))`, gap 0.75rem. That gives 1 column at 390, 2 at 1440 and 3 at 1920.
- Tile: 1px `--line` border, 12 px radius, `--bg` fill on the section's `--card`, the same vocabulary as the storage stats. A legacy tile uses a dashed `--line-strong` border.
- Phones (560 px and under): meters stack label, track and value on three lines; the picker row puts the label above a full-width select.
- Tokens only. No new colours; light and dark come from the existing `light-dark()` tokens.

### 2.7 Usage on the card (William #5163: A)

- **A (chosen, #5163; the captures in §3):** one stacked meter per window with the rail details' wording, "62% left, resets 19:51 (in 2 h 14 min)", then "Reported 2 min ago".
- **B (Demis #5116, not chosen):** the rail's compact bars ("Week", "5h", a percentage) in an inset box, with the reset time in each bar's tooltip.

A shows when each window comes back without a hover; B is shorter, so more cards fit above the fold.

## 3. Captures

All on a synthetic board (invented names and hosts), with the prototype injected into live `d63ca2c`:

- `ap-pools-1440-light.png`, `ap-pools-1440-dark.png`: all states in two columns.
- `ap-picker-1440-dark.png`: the open picker on "ChatGPT Pro", with the offline reporter. "Claude Max 2" beside it shows a disabled picker (Quince is held, so Hazel is the only member that can report).
- `ap-pools-1920-light.png`: three columns, full-width section.
- `ap-pools-390-light.png`, `ap-pools-390-dark.png`, `ap-pools-390-more-light.png`: phone, top and bottom of the section.

## 4. Open items

- **Runtime owners for Antigravity, `moonshot` and `xai`:** a local account id, if their CLIs keep one. These are not blockers. Until then these agents use `--account-id`, or stay in their current pool.
