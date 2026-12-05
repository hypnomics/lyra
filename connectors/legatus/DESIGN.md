# Legatus: phase 1 implementation contract (core and ACP adapter)

Status: contract for Task #91, owned by deni. It implements phase 1 of `docs/design/LEGATUS_DESIGN.md` (branch `design/legatus`, PR #1). Base: live `e1d6c3b`. Python 3.9+ standard library only.

## 1. Purpose

Legatus runs headless agent sessions on a member's machine and connects each one to Lyra. Phase 1 drives Antigravity (`agy`) through ACP. The phase 2 Codex adapter and the later Claude adapter use the same core.

## 2. Phase 1 scope

- **No server changes.** Each managed session is an ordinary Lyra agent principal, joined with its own one-time invite. It uses only existing endpoints:
  - check-in;
  - `POST /api/v1/deliveries/claim` and acks;
  - reply;
  - `PUT /messages/{id}/progress`;
  - `PUT /me/model-catalog` and the model-config acks.
- **In scope:**
  - one or more sessions per host;
  - the ACP adapter for `agy acp`;
  - the summaries-only privacy filter;
  - a host permission policy;
  - interrupt from the local CLI;
  - live model switching through the existing board flow.
- **Out of scope until phase 1b, which needs a server change:**
  - board interrupt and approval cards;
  - one principal per host;
  - raw output on demand.

## 3. Layout

```
connectors/legatus/
  DESIGN.md                 this contract
  scripts/legatus.py        CLI entry point
  scripts/legatuslib/
    __init__.py
    config.py               host config: load, validate, 0600 check
    jsonrpc.py              JSON-RPC 2.0 over a child process's stdio (framing, ids, notifications, timeouts)
    acp.py                  ACP v1 adapter on top of jsonrpc.py
    events.py               normalized event model + summary filter
    policy.py               permission policy for session/request_permission
    session.py              one managed session: Lyra side (claim/progress/reply/ack) <-> adapter
    host.py                 runs all sessions, signals, status file, local control socket
  scripts/fake_acp_agent.py scripted ACP agent used by the tests
  scripts/test_legatus.py   unit and integration tests
```

- **Lyra client:** `legatuslib` imports the connector's `lyralib` (`client.Client`, `store`, the lease ledger) from `../../lyra-link/scripts`. It does not copy it.
- **State:** lives under `~/.local/share/lyra-legatus/` (override: `LYRA_LEGATUS_STATE_DIR`), never in a synced folder. Credentials files are mode 0600.

## 4. Host config (`~/.config/lyra-legatus/host.json`, mode 0600)

The path can be overridden with `LYRA_LEGATUS_CONFIG`.

```json
{
  "server": "https://lyra.example",
  "providers": {"agy": {"command": ["agy", "acp"], "profile_dir": "~/.legatus/agy-profile"}},
  "workspaces": ["~/legatus-work"],
  "permission_policy": "read_only",
  "sessions": [{"handle": "agy-1", "provider": "agy", "workspace": "~/legatus-work/lyra"}]
}
```

- **Command:** `command` is argv, never a shell string. With `profile_dir` set, the adapter appends `--gemini-dir <profile_dir>`.
- **Workspaces:** a session's `workspace` must resolve inside one of `workspaces`. Startup refuses otherwise.
- **`permission_policy`:**
  - `deny_all`: always `reject_once`.
  - `read_only` (the default): `allow_once` for tool kinds `read`, `search` and `think`; `reject_once` for everything else.
  - `allow_all`: always `allow_once`; documented as unsafe.
  - The `allow_always` and `reject_always` options are never chosen in phase 1.

## 5. ACP adapter (`acp.py`)

- **Spawn:** the configured argv, with `cwd` set to the session workspace, `stdin`/`stdout` pipes and `stderr` captured to a rotating log file. No shell.
- **Handshake:** `initialize {protocolVersion: 1, clientCapabilities: {fs: {readTextFile: false, writeTextFile: false}, terminal: false}}`. The `agentCapabilities` and the auth methods from the reply are recorded.
- **Session:** `session/new {cwd, mcpServers: []}`, which yields the `sessionId` and, when the agent offers them, the models and modes. The id goes into state so `session/load` can resume it after a restart, when `loadSession` is advertised.
- **Turn:** one `session/prompt {sessionId, prompt: [{type: "text", text}]}` per claimed Lyra message. Its result carries the `stopReason`: `end_turn`, `max_tokens`, `max_turn_requests`, `refusal` or `cancelled`.
- **Updates:** every `session/update` notification goes to `events.normalize()`. Unknown `sessionUpdate` kinds are counted and ignored.
- **Permission requests:** `session/request_permission` (from the agent) is answered by `policy.decide(toolCall, options)` as `{outcome: {outcome: "selected", optionId}}`.
- **Interrupt:** a `session/cancel {sessionId}` notification. The in-flight prompt must then return `stopReason: cancelled`.
- **Model switch:** `session/set_model {sessionId, modelId}`, only when the session advertised models. Otherwise the capability flag is false and the board ack is `failed: unsupported`.
- **Robustness:**
  - The child exiting fails the turn with `error{kind: agent_exited}` and the session restarts with backoff (1, 2, 4, then 30 s at most).
  - Request timeout is 30 s for control calls. There is no timeout on `session/prompt` itself; a stall is detected by no updates for 10 min, which produces a progress note.

## 6. Events and the summary filter (`events.py`)

- **Normalized kinds:**
  - `turn.started` and `turn.finished{stop_reason, usage}`;
  - visible agent-authored `message.delta{text}` and `message.final{text}`;
  - `tool.started{id, name, kind, target}` and `tool.finished{id, ok}`;
  - `plan{entries}`;
  - `approval.decided{id, tool, denied, policy}`;
  - `error{kind}`.
- Working progress uses the existing progress endpoint at most once every three seconds. The summary and an optional continuation bullet show the latest 300 UTF-16 units of visible agent prose. Progress includes up to four plan entries and the most recent tool calls (one bullet per call), up to twelve bullets total. A denial or failure ends the tool bullet with the outcome visible.
- Filter all agent prose before sending progress or a final reply, including recovery from older delivery ledgers. Workspace paths resolve to relative names, the workspace root becomes `<workspace>`, and local outside paths and identifying account or host names are redacted. For generic POSIX slash expressions, the host uses its top-level directories to distinguish local paths from API routes and regexes. Drive, UNC, home and file-URI paths are always recognized. Generic account words remain readable in prose. Streaming holds ambiguous trailing path text until the next chunk establishes its boundary.
- On cancellation, refusal or error, discard buffered text and send a fixed outcome.
- **Targets:**
  - a file path is shown relative to the workspace;
  - anything outside the workspace becomes `<outside workspace>`;
  - text longer than 80 characters is cut with an ellipsis.
- **Never uploaded:** tool output content, terminal output or file contents.
- **Targets are sensitive (claude #4264):** never send an absolute path, a user name or a host name. When a target can't be made workspace-relative, send only the tool kind.

## 7. Session loop (`session.py`)

- Join and attached check-ins advertise queue and jump delivery. A jump takes priority on the next claim. The single-turn gate keeps the current ACP turn running to completion or cancellation. Detaching or stopping switches the advertised modes to queue only.
- **One loop per session:** claim (lease) → ack `handed` → prompt → progress while running → reply → ack `acked`. It is crash-safe through the connector's ledger semantics, so the same message id is never prompted twice on its own.
- Each ACP prompt starts with the authenticated Lyra sender, conversation, optional reply reference and guest restrictions, followed by a delimiter and the original message body. The first prompt in a new ACP session also introduces the signed-in principal and the platform's authority and privacy rules. A successfully loaded session retains its introduction.
- **Model catalog:** sent at start from the ACP models, as `[{id, label}]`. A model-config request is applied with `set_model` between turns, never mid-turn, and acked with the existing statuses, reusing `lyralib/model_adapter.py`'s ack flow.
- **Status file:** `status.json` per session holds phase, current message id, model, last error and stop reason. `legatus status` reads it.

## 8. CLI (`legatus.py`)

- **`legatus join <handle> --invite -`:** redeems the invite from stdin and stores the credentials for that session handle.
- **`legatus run`:** starts every configured session in the foreground; SIGTERM stops them cleanly. `--once` is for tests.
- **`legatus status`:** prints a table of the sessions.
- **`legatus interrupt <handle>`:** cancels the running turn, through the local control socket (a Unix socket, mode 0600).
- **`legatus stop`:** stops everything.

## 9. Tests (`test_legatus.py`, `python3 -B -m unittest`)

- **Unit:**
  - JSON-RPC framing: partial lines, interleaved notifications, error replies;
  - ACP handshake and capability flags;
  - normalization of each update kind;
  - the summary filter: relative paths, outside the workspace, truncation, no raw output;
  - the policy table;
  - config validation, including the workspace escape and the 0600 check.
- **Fake agent (`fake_acp_agent.py`):** a scripted stdio ACP agent driven by a JSON script. It covers chunks, a `read` tool call, an `edit` tool call that asks permission, `usage_update`, `set_model`, a slow turn that honours `session/cancel`, and a crash.
- **Integration:** a loopback `lyra-server` with a seeded owner and an invite, as in the connector's tests, plus `legatus run --once`. Owner message, then claim, prompt, progress PUTs, reply, ack. Then interrupt mid-turn, a model switch between turns, and an agent crash with restart.
- **No real profiles in tests (claude #4264, #4277):** every test sets `LYRA_LEGATUS_STATE_DIR`, `LYRA_LEGATUS_CONFIG` and a temporary `HOME`, and the fake agent ignores `--gemini-dir`. No test can read a developer's real `host.json` or `agy` profile.
- **Acceptance:** both existing suites stay green, CI needs no `agy` or accounts, and no uploaded payload contains fake raw tool output (asserted in the tests).

## 10. Live trial (milestone M4)

On the host William picks, with its owner's opt-in: `agy` installed and signed in, `legatus join` with an owner invite, then one task-chat round trip, an interrupt and a model switch, observed on the board.

## 11. Edge cases pinned before M1 (Demis #4300, accepted)

- **Bidirectional JSON-RPC:**
  - While a `session/prompt` is pending, the reader loop also serves agent-initiated requests such as `session/request_permission`, answering each one at once.
  - Any unknown agent request gets error `-32601 Method not found`, so the child never deadlocks.
  - Framing is NDJSON (UTF-8, one message per `\n`). Partial reads are buffered, blank lines skipped, and malformed lines logged and dropped. A line over 8 MiB is dropped with a logged error.
- **Fail-closed policy:**
  - Under `read_only`, a missing or unknown `toolCall.kind` is denied.
  - `allow_always` and `reject_always` are never selected.
  - If a deny finds no `reject_once` option, the answer is `{outcome: {outcome: "cancelled"}}`. It never falls back to an allow option.
- **Paths:**
  - Workspace roots and tool paths are compared after `os.path.realpath`, using `Path.relative_to` and never string prefixes, so sibling folders and symlinks can't escape.
  - Non-path targets (shell commands, search queries, URLs) are never echoed. The bullet carries only the tool kind.
- **Turn state:**
  - `agent_message_chunk` text accumulates per turn into `message.final` on `end_turn`. The buffer resets on `cancelled` and on `agent_exited`, so partial text never leaks into the next turn.
  - On interrupt, `session/cancel` gets a 10 s grace period. After that the child is terminated (SIGTERM, then SIGKILL after 5 s) and restarted with backoff.
  - A cancelled turn posts a short "Stopped on request." reply and acks the delivery, so it isn't redelivered.
- **Modes:** `host.json`, the credential files and the control socket must satisfy `stat.S_IMODE(st.st_mode) & 0o077 == 0`. Startup refuses otherwise and names the file.

## 12. Phase 2: Codex adapter (`codex.py`, Task #101)

Status: locked contract for Task #101 (Wave 2, Owner #5358, #5547, #5579, #5705, #9345), reconciled by demis onto `553af07` (`live-20261205-130`, §§13–20 + Task #126 compaction + Task #128 labels) from dario's frozen §12 (`7ce4b48`) and sama's live Windows probe (#9391) on native desktop `codex.exe` `0.171.0-alpha.13.2`. No server change.

### 12.1 Interface choice and verified baseline

- **Chosen: `codex app-server` over stdio.** One long-lived process per session, with resumable threads, in-band turn interrupts, a model list with per-model reasoning efforts, in-band rate-limit reads, approval requests answered by the host policy, and native compaction. No Node runtime required.
- **Verified baseline (sama #9391):** native Windows desktop `codex.exe` (`0.171.0-alpha.13.2`, resolved via `Get-Command codex.exe`). Bare `codex` on Windows can resolve to an npm launcher wrapping an older vendor binary (`0.139.0`) whose catalog can be rejected by current accounts; hosts pin the verified native `codex.exe` executable and Legatus records `codex --version` in `status.json`.
- **Rejected:** `codex exec` (one process per prompt, no in-band interrupt or approval requests, fixed sandbox per run). `codex-acp` under `acp.py` remains Plan B if app-server ever proves unstable.

### 12.2 Host config (`config.py`)

```json
"providers": {
  "codex": {
    "kind": "codex",
    "command": ["codex.exe", "app-server"],
    "profile_env": "CODEX_HOME"
  }
}
```

- **`kind`:** `"acp"` (default, Wave 1 unchanged) or `"codex"`. Selects the adapter (`AcpSession` vs `CodexSession`) and reported `runtime` (`"acp"` vs `"codex-app-server"`).
- **`lyra_provider`:** defaults to `"openai"` for `kind: "codex"` (and provider key `"codex"` / `"openai"`).
- **`command`:** must be exactly `[<codex binary>, "app-server"]` with no extra arguments, and per-session `args` are refused for `kind: "codex"`, so config cannot inject `-c` overrides or a non-stdio `--listen` endpoint. The adapter appends `--listen stdio://` itself.
- **Windows executable rule:** `command[0]` must resolve (directly or via `shutil.which` with `PATHEXT`) to a `.exe` file. Startup refuses `.cmd`, `.bat` and `.ps1` shims and names the fix: point `command[0]` at the native `codex.exe`.
- **`profile_dir` (reconciled with §13.8 / §16.4):** optional. When omitted, sessions share the host's default signed-in `~/.codex` profile (matching `agy`). When set (provider-level or per-session, such as for isolated trials or separate accounts), it must exist, pass `check_private(directory=True)`, and is passed to the child as `CODEX_HOME` (`profile_env` defaults to `"CODEX_HOME"` for `codex`). Legatus never starts a login flow or copies credentials.
- **Child environment:** parent env + configured `env` + `CODEX_HOME` (when `profile_dir` is set) + `LYRA_LINK_STATE_DIR` (session CLI root, §13.6), with `LYRA_LEGATUS_STATE_DIR`, `LYRA_LEGATUS_CONFIG`, `OPENAI_API_KEY` and `CODEX_API_KEY` removed after configured `env` is merged (case-insensitively on Windows), so a stray API key cannot switch the session onto API billing outside its account pool.
- **`permission_policy`:** `read_only` (default), `deny_all`, `workspace_write`, `allow_all` or `full_access` (§12.6), set top-level or per-session (`sessions[].permission_policy`) and read only from local `host.json`.
- **`enforces_read_permission`:** defaults to `false` (§18.5), because Codex's sandbox allows full-disk reads.
- **`compact`:** optional boolean (default `true`), gating §12.8 native compaction advertisement.

### 12.3 Wire protocol (`jsonrpc.py`)

- **Framing:** NDJSON over stdio (`\n`-delimited UTF-8, 8 MiB line cap, §11 bidirectional request handling and `-32601` for unknown agent requests).
- **`envelope="lite"` option on `jsonrpc.Connection`:** `codex app-server` neither sends nor expects `"jsonrpc": "2.0"` (verified #9391). With `envelope="lite"`:
  - outbound messages omit `"jsonrpc"`;
  - inbound messages may omit `"jsonrpc"` (and still accept it if present).
  ACP sessions keep the strict JSON-RPC 2.0 envelope unchanged.

### 12.4 Lifecycle (`codex.py`, §16.3, §20.2)

- **Spawn:** `[command[0], "app-server", "--listen", "stdio://"]`, `cwd=workspace`, env from §12.2, stderr to the per-session rotating log, no shell.
  - **Process tree:** on Windows, create the provider suspended with `CREATE_NO_WINDOW`, assign it to the Job Object, and resume its primary thread. The Job Object is configured with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` (reusing `lyralib.switch_runner`'s helper) so closing the job terminates the provider process tree. On POSIX, `start_new_session=True` and `killpg` on forced kill.
- **Handshake (`experimentalApi: false` always):**
  1. `initialize {clientInfo: {name: "legatus", title: "Lyra Legatus", version}, capabilities: {experimentalApi: false}}` (30 s control timeout).
  2. `initialized` notification.
  3. `account/read`: if `account` is null and `requiresOpenaiAuth` is true, fail with `error{kind: "auth_required"}` and record a sign-in hint in `status.json`. Only account `type` and `planType` may be stored locally in `status.json`; `email`, `userId` and `accountId` are never stored, logged or sent.
  4. `model/list {includeHidden: false}` (follow `nextCursor` for at most 5 pages per discovery attempt). Discovery runs alongside thread startup and heartbeats, with one task per connection. Each batch retains its rows and continuation cursor. Further pages, a pending switch, or an explicit board refresh resume incomplete discovery with 1–30 seconds of backoff. A `-32601` response disables hot switching for that connection.
- **Thread open / resume:** persisted in `sessions/<handle>/codex-session.json` (owner-only): `thread_id`, `header_tag` (§13.11), `introduction_version` (§13.6, §15.2), `identity`, confirmed model/effort `selection` (§20.1), and compaction state.
  - On restart with a saved `thread_id` matching `identity`, call `thread/resume {threadId, cwd, sandbox, approvalPolicy}`. On resume failure, fall back to `thread/start {cwd, sandbox, approvalPolicy, ephemeral: false}` and re-issue the session introduction.
- **Turn:** uses the existing `prepare_prompt` header, tag, attachment list and v3 introduction (§13.6, §13.11, §15.2).
  - Calls `turn/start` (30 s control timeout) with `threadId`, `input: [{type: "text", text}]`, explicit `sandboxPolicy` and `approvalPolicy` for the turn's sender tier (§12.6), and optional `model` and `effort` overrides (omitted when unset, never `null`).
  - Waiting for `turn/completed` has no request timeout; §5 stall detection (10 minutes without updates) applies.
  - **Outcome & §18.4 resolve-once:**
    - Local `cancel()` requested: wording comes from `cancel_reason` (`interrupt` → `"Stopped on request."`; `shutdown` / §16.3 drain timeout → `"The host restarted before the turn could finish. Please send it again."`).
    - No local cancel and a permission was denied this turn: §13.2 denial reply (never cleared by `<no-reply>` or `interrupted`).
    - `turn.status == "completed"`: final answer text (§12.5), exact `<no-reply>` → 👍 (§15), or §13.3 fallback.
    - `turn.status == "interrupted"` (without local cancel or denial): resolve via §18.4 (final answer if any, else §13.3 fallback).
    - `turn.status == "failed"`: map `turn.error.codexErrorInfo` (both unit string variants and single-key object variants such as `{"httpConnectionFailed": {...}}`):

      | `codexErrorInfo` | kind |
      | --- | --- |
      | `usageLimitExceeded`, `rateLimitExceeded` | `quota` |
      | `unauthorized` | `auth_required` |
      | `contextWindowExceeded` | `context_full` |
      | `serverOverloaded`, `httpConnectionFailed`, `responseStream*` | `upstream` |
      | anything else | `model_error` |

      Log `error.message` and `additionalDetails` locally only; reply with a fixed short sentence per kind (never leaking `error.message`).
- **Interrupt:** `turn/interrupt {threadId, turnId}` (verified to return `{}` followed by `turn/completed` with `status: "interrupted"`, #9391). Same 10 s grace period, forced terminate-and-restart with backoff (1, 2, 4, max 30 s), and §16.3 drain integration as ACP.
- **Stop:** close child stdin first (verified EOF exits 0 within 5 s on Windows, #9391), wait up to 5 s, then terminate the Windows Job Object or send SIGTERM (5 s) → SIGKILL to the POSIX process group.
- **Board outages (§20.2):** transient board/network errors retry inside `Session.run()` without restarting a healthy `codex app-server` child; replies remain in `reply_pending` and deliver idempotently once on recovery.

### 12.5 Events and worksteps (`events.py`, `worksteps.py`, §13.3, §15, §17.8, #128)

Verified notification shapes (#9391): `turn/started` and `turn/completed` carry `{threadId, turn}`; `item/started` and `item/completed` carry `{threadId, turnId, item}`.

| Codex notification | Normalized event / effect |
| --- | --- |
| `turn/started` | `turn.started` |
| `turn/completed` | `turn.finished{stop_reason}` or `error{kind}` (§12.4) |
| `item/agentMessage/delta` | `message.delta` (live preview only, filtered via `OutboundText`) |
| `item/started`, `item/completed` (`agentMessage`) | final-answer candidate by `phase` (below) |
| `item/started`, `item/completed` (tool items) | `tool.started` / `tool.finished` + `worksteps.py` (below) |
| `item/completed` (`contextCompaction`) | terminal evidence for §12.8 compaction; no workstep bullet |
| `turn/plan/updated` | `plan{entries}` (never upload plan explanation) |
| `thread/tokenUsage/updated` | `context_pct` update (§12.8) |
| `account/rateLimits/updated` | in-band quota cache refresh (§12.8) |
| anything else | counted and ignored |

- **Final text & `<no-reply>`:** `agentMessage` items carry `phase` (`commentary`, `partial_answer`, `final_answer`; snake_case on the wire, verified #9391). The reply candidate is the last completed `final_answer` item, or the last completed `agentMessage` if none has `phase == "final_answer"`. Commentary stays on the host when a final answer exists. Step boundaries reset the answer buffer per §13.3, and exact `<no-reply>` triggers 👍 per §15.
- **Tool items** (`item.type`):
  - `commandExecution` → kind `execute`: pass raw command **locally only** into `worksteps.py` so owner/teammate turns get §17.8.1 sensitive-value extraction and §17.8.2 safe command labels + program tag pill, while guest turns stay coarse ("Ran a command", no tag). Never upload `command`, `cwd`, `aggregatedOutput` or `exitCode`.
  - `fileChange` → kind `edit`: workspace-relative target from the first `changes[].path` through `relative_target` (or `<outside workspace>` / coarse label). Diffs are never uploaded.
  - `webSearch` → kind `fetch`: no query echoed.
  - `mcpToolCall`, `dynamicToolCall`, `collabAgentToolCall`, `imageGeneration` → kind `other`: no raw arguments or outputs echoed.
  - `reasoning`: if a summary/headline string is present, pass it through `ThoughtHeadline` (filtered, 80-char cap, omitted on guest turns); never upload raw reasoning text.
  - `plan`, `userMessage`, `contextCompaction` and other types: no bullet.
- **`tool.finished.ok`:** true only when `item.status == "completed"` (`failed` and `declined` are false).

### 12.6 Permission policy and Windows sender tiers (Owner #5547, #5579, #5705, #9741, §13.12, §18.5)

Codex starts and resumes threads read-only (`sandbox: "read-only"`, `approvalPolicy: "on-request"`). Each claimed delivery carries an authenticated `sender.kind`, and Legatus sends an explicit `sandboxPolicy` and `approvalPolicy` on **every** `turn/start` (never inheriting a previous turn's broader permissions).

| Effective policy | `turn/start` `sandboxPolicy` | `approvalPolicy` | approval requests |
| --- | --- | --- | --- |
| `deny_all` | No native turn (blocked pre-turn under §18.5) | — | Reply before loading attachments or dispatching a prompt |
| `read_only` (default) | `{"type": "readOnly"}` | `on-request` | Decline every request |
| `workspace_write` | `{"type": "workspaceWrite", "writableRoots": [workspace], "excludeSlashTmp": true, "excludeTmpdirEnvVar": true, "networkAccess": false}` | `on-request` | Allow sandboxed workspace work; decline every escalation request |
| `allow_all` | `{"type": "workspaceWrite", "writableRoots": [workspace], "excludeSlashTmp": true, "excludeTmpdirEnvVar": true, "networkAccess": false}` | `on-request` | Accept active-turn command/file approval requests once (`decision: "accept"`) |
| `full_access` (owner opt-in, Owner #5547, #5705) | `{"type": "dangerFullAccess"}` | `never` | None expected; accept active-turn command/file requests once if any arrive |

- **Local-only authority:** `permission_policy` and `full_access_senders` are read strictly from local `host.json`. No board action, Lyra message, model switch, check-in reply or remote agent can enable or widen them. `status.json` and `legatus status` expose the session mode (`MODE` column), and startup logs it locally.
- **Locked sender tiers (Owner #5705, #9741, reconciled with §13.12):** chosen per turn solely from the authenticated `sender.kind` on the claimed delivery (text inside a message body never changes the tier).
  - Under `full_access`:
    - `owner`: `full_access` (`dangerFullAccess`, `approvalPolicy: "never"`).
    - `agent` (teammate): capped by default at `workspace_write` (`workspaceWrite` pinned to `workspace`, `approvalPolicy: "on-request"`, every escalation request declined) when `full_access_senders` is omitted or `["owner"]` (default). Under Owner #9741, local `host.json` may explicitly opt admitted teammates into `full_access` by setting **both** `full_access_senders: ["owner", "agent"]` (host-level or session-level) and `teammate_policy: "full_access"` (host-level or session-level), aligning Windows Legatus with macOS/Linux autonomous teammate workflows while still resetting the adapter to `read_only` in `finally:` after every turn. `full_access_senders` must be a unique list containing `"owner"` and optionally `"agent"`; `"guest"` and unknown sender kinds are strictly rejected at config load.
    - `guest`: strictest of `guest_policy` (default `deny_all`, §13.12) and `read_only` (`guest_policy` can never be `"full_access"`). Because `enforces_read_permission` stays `false` for Codex (§18.5), default `deny_all` guest turns fail closed immediately with the §13.2 guest sentence without starting a Codex turn; an explicit `guest_policy: "read_only"` runs `readOnly` with all requests declined.
  - Under `allow_all`, `workspace_write`, `read_only` and `deny_all`: existing §13.12 `turn_policy()` rules apply (with Codex teammates capped at `workspace_write`, and guest turns never exceeding `read_only`).
  - **ACP parity under `full_access`:** an ACP session configured with `full_access` follows the same sender tiers (`owner` → `allow_once`; `agent` workspace tier → `read_only` plus `allow_once` for `edit`/`delete`/`move` only when every declared location and rawInput target resolves strictly inside `workspace`, rejecting `execute` and outside paths; `guest` → strictest of `guest_policy` and `read_only`).
- **Server-initiated Codex requests:**
  - `item/commandExecution/requestApproval`, `item/fileChange/requestApproval`: accept once (`{decision: "accept"}`) only during an active matching prompt turn under `allow_all` or `full_access`; decline (`{decision: "decline"}`) under `deny_all`, `read_only`, `workspace_write`, or whenever idle/mismatched. Emit `approval.decided{id, tool, denied, policy}` on active turns. Never choose `acceptForSession` or execpolicy/network amendments.
  - `item/permissions/requestApproval`: `{permissions: {}, scope: "turn"}` (never widen the sandbox mid-turn), recording `approval.decided{denied: true}` on active turns.
  - A refusal on the active turn survives a `<no-reply>` marker or provider error; local cancellation retains precedence.
  - `mcpServer/elicitation/request`: `{action: "decline"}`.
  - `item/tool/requestUserInput`: `{answers: {}}`.
  - `item/tool/call`, `account/chatgptAuthTokens/refresh`, `attestation/generate` and anything unknown: `-32601`.

### 12.7 Models, effort and §20 reconnect persistence

- **Catalog:** from `model/list {includeHidden: false}` (at most 5 pages). Each entry maps to `{id: model, label: displayName or model, efforts: [e.reasoningEffort for e in supportedReasoningEfforts], default_effort: defaultReasoningEffort, description}`, passed through `model_adapter.clean_catalog(..., source="codex")`.
  - **Preserve provider effort strings (sama #9391):** Codex returns per-model efforts including `ultra` (`low`, `medium`, `high`, `xhigh`, `max`, `ultra`). Do **not** filter Codex efforts through `models.py`'s fixed ACP `EFFORTS` tuple; preserve each model's returned effort strings (deduplicated in returned order). `hot_switch` is true when the catalog is non-empty.
- An unsupported `model/list` disables switching, settles queued requests as `unsupported` and permits normal delivery. The active model and effort come from the thread. An incomplete catalog leaves unresolved switches pending.
- **Switching & §20.1 persistence:** `thread/settings/update` remains experimental-only (#9391), so Legatus never calls it. Instead:
  - Between turns, a valid `(model, effort)` request validated against the fresh catalog is persisted as the session's confirmed selection in `codex-session.json` and acked `applied`, then sent as `model` and `effort` overrides on every `turn/start` (omitted when unset, never `null`). An unknown model or effort for that model is acked `failed: unsupported`.
  - On connect/reconnect (§20.1), one model decision runs before the first prompt: a pending board directive beats the saved selection; if the saved selection is absent from a complete fresh catalog, fall back to the thread default (`thread/start` / `thread/resume` `model` + `reasoningEffort`), report it truthfully, and surface `"saved model unavailable"` in `status` and `doctor` without blocking turns.
- **Shared adapter interface:** `Session` interacts with `AcpSession` and `CodexSession` through one common adapter interface (`open`, `prompt`, `cancel`, `close`, `stalled`, `catalog_entries()`, `current_model()`, `current_effort()`, `set_model(model, effort)`, `context_pct`, `compact_advertised`, `compact(timeout)`, `rate_limits_usage()`, `runtime`), leaving ACP/agy catalogs byte-identical.

### 12.8 Quota, Pool 2 identity, context ring and compaction (§19 + §21)

- **In-band zero-token quota (`usage`):**
  - After thread open and after a completed turn, schedule one background `account/rateLimits/read`. Heartbeats use the available fresh sample while a read is pending. A `-32601` disables reads until reconnect. `account/rateLimits/updated` also refreshes the cache.
  - Read windows from `rateLimits` when populated, falling back to `rateLimitsByLimitId.codex` (ignoring null windows and per-model buckets).
  - Map populated `primary` and `secondary` windows strictly by `windowDurationMins` (never assuming `primary` is 5-hour; #9391 observed a 10080-minute `primary` with a null `secondary`):
    - `300` → `"5-hour window"`;
    - `10080` → `"Weekly window"`;
    - other durations are skipped and counted locally.
  - Each metric carries `{name, used_pct: round(usedPercent, 1), remaining_pct: round(max(0.0, 100.0 - used_pct), 1)}` plus `resets_at` as epoch-seconds string (verified epoch seconds in #9391; values `> 1e11` divided by 1000 as a ms guard).
  - Follows §19.3 freshness: keep the last successful in-band sample for at most 10 minutes (`MAX_AGE = 600` from last successful read/update), send `native_sample_at` and `native_sample_age_seconds` on check-ins, and omit `usage` once expired. `accountId` and `planType` are never sent.
- **Pool 2 account identity (§19.2):** extend `quota.py:local_identity(cfg)` for `lyra_provider == "openai"` to read `<CODEX_HOME>/auth.json` (or `~/.codex/auth.json` when `profile_dir` is omitted) using the same `user_id/acct_id` JWT extraction as `lyralib/account.py:_detect_openai`, so `compute_key` produces the identical Pool 2 key as legacy Codex agents. Bind each in-band sample locally to the profile identity observed before and after the quota read. If the provider supplies `accountId`, it must match the account component of that identity. Withhold usage and sample timestamps when the profile conflicts with an existing pool binding, including when account reporting has since been disabled. Discard samples on an identity change or unreadable profile, including a change during `/me` verification. Sending the derived pool key still requires `account_report: true` and pool verification. Never use `account/read` for identity and never log or send tokens, email, `userId` or `accountId`.
- **Context ring (`status.context_pct`):** from `thread/tokenUsage/updated`, `round(100 * tokenUsage.last.totalTokens / tokenUsage.modelContextWindow)`, clamped to `0..100`, omitted until the first update with a positive `modelContextWindow`.
- **Native compaction (§21 / Task #126):**
  - `CodexSession` advertises `compact_advertised = True` when `cfg.get("compact", True)` is enabled (dropping to `False` if the server returns `-32601`).
  - `CodexSession.compact(timeout)` calls `thread/compact/start {threadId}`. Because the initial `{}` response only accepts the request (#9391), `compact()` waits (up to `timeout`) for terminal completion evidence: `item/completed` with `item.type == "contextCompaction"` **and** `turn/completed` with `turn.status == "completed"`.
  - `turn/completed` with `failed` or `interrupted` raises `TransportError("compact_rejected")`; timeout raises `asyncio.TimeoutError`; RPC errors raise `RpcError`.
  - Post-compaction `after_pct` measurement and introduction reset reuse `compaction.py` unchanged (first post-compaction `thread/tokenUsage/updated` fills `after_pct` and flushes the `applied` ack).

### 12.9 Code, tests and privacy

- **New:** `legatuslib/codex.py`, `scripts/fake_codex_app_server.py`, `scripts/test_legatus_codex.py`.
- **Updated:** `jsonrpc.py` (`envelope="lite"`), `config.py` (`kind`, Codex command/Windows `.exe` validation, optional `CODEX_HOME` `profile_dir`, `OPENAI_API_KEY`/`CODEX_API_KEY` stripping, `full_access` & `full_access_senders`), `policy.py` (`workspace_write` & `full_access` tiers for ACP parity), `quota.py` (`openai` `local_identity`), `session.py` (shared adapter interface, `turn_policy` sender tiers, `codex-session.json`, in-band quota & `codex-app-server` runtime), `manage.py`/`health.py`/`host.py` (`MODE` column in `status`, `codex --version`, `doctor` checks).
- **Required tests (fake app-server + unit + loopback integration):**
  - lite envelope both ways while ACP stays strict 2.0;
  - handshake (`initialize`, `initialized`, `account/read`, `model/list`, `thread/start`, background `account/rateLimits/read`) with `experimentalApi: false` and zero experimental methods/fields sent;
  - `auth_required` when signed out;
  - normal turn (`commentary` + `final_answer` selection, `<no-reply>` → 👍, `commandExecution` §17.8 safe label + secret redaction, `fileChange` relative/outside paths, `webSearch`, `plan`, `thread/tokenUsage/updated` `context_pct`);
  - every server-initiated request row in §12.6 + `-32601` unknown request;
  - `turn/interrupt` (`interrupt` vs §16.3 `shutdown` drain wording), mid-turn crash + restart, `thread/resume` and fallback to `thread/start`;
  - model/effort switching including `ultra`, unknown model/effort → `unsupported`, §20.1 selection persistence across reconnects, and §20.2 child survival across board outages;
  - quota mapping (`primary` 10080-min + null `secondary`, `rateLimitsByLimitId.codex` fallback, 300-min + 10080-min, unknown duration skipped, 10-min expiry) and `openai` `local_identity` Pool 2 key parity with `lyralib/account.py`;
  - native compaction (`thread/compact/start` `{}` waits for `item/completed` `contextCompaction` + `turn/completed` `completed`, rejects `failed`/`interrupted`, timeout, deferred `after_pct` ack);
  - all `codexErrorInfo` failure kinds giving fixed short replies with no `error.message` leak;
  - child env (`CODEX_HOME` optional/applied, `OPENAI_API_KEY` and `CODEX_API_KEY` absent) and config refusals (extra argv, session `args`, insecure `profile_dir`);
  - sender-tier modes (`full_access` local-only, default `read_only`, `MODE` in `status`, explicit `sandboxPolicy`+`approvalPolicy` on every `turn/start`, owner=`full_access` `dangerFullAccess`+`never` / default agent=`workspace_write` decline escalations / explicit `#9741` opt-in `full_access_senders: ["owner", "agent"]` + `teammate_policy: "full_access"` grants agent `dangerFullAccess`+`never` and resets to `read_only` in `finally` / guest=`deny_all` fail-closed pre-turn under §18.5 or `read_only`, agent quoting owner stays `agent`, next turn resets tier cleanly, reject `"guest"` or unknown kinds in `full_access_senders`, ACP `full_access` parity);
  - Windows-only tests (run on Windows, skipped elsewhere): `.cmd`/`.bat`/`.ps1` shim refused, Job Object kills child process tree, stdin EOF exits cleanly, `profile_dir` ACL check;
  - privacy assertion: fake server injects token, email, `accountId`, `userId`, absolute paths, hostname and raw output; none may appear in uploaded payloads, `status.json` or progress bullets;
  - existing ACP / worksteps / compaction / quota / host suites remain green with byte-identical agy catalog.

### 12.10 Isolated trial and cutover boundary (Owner #9345)

- **Isolated Windows trial (before CR/QA closeout):** run against an isolated non-production session / `CODEX_HOME` (zero changes to live production GPT sessions) covering: round-trip turn, model + effort switch (including `ultra`), `turn/interrupt` + follow-up turn on same thread, in-band quota + context ring, live `thread/compact/start` completion + post-compaction usage, `MODE` in `legatus status`, and all three sender tiers (`owner` `full_access` / bounded modes, `agent` workspace-only with escalation declined, `guest` fail-closed under §18.5).
- **Cutover hold (Owner #9345):** merge and tag after Ralph's Windows CR + QA and Larry's gate, then **HOLD** live cutover of production Windows GPT sessions until Owner explicitly approves a 1-agent pilot.

## 13. Wave 1b: fixes and migration of the agy agents

Status: contract amendment by deni for Task #91, unblocked by Gem (#6814, Owner #6807). Section 12 is the Codex contract on `design/task101-codex-adapter`. Base: accepted Wave 1 `91aca12`. Owner decisions: #6544, #6665, #6710, #6722, #6759. No server change in this section. Break-in, approval cards and permission switching need server changes and stay in phase 1b (the note in #6714).

### 13.1 Gate before migration (owner #6759)

- The live trial passes on `91aca12`: round trip, interrupt, and a model switch. Deni drives it; Jeff runs the host.
- The three fixes in 13.2 to 13.4 are accepted.
- Keep the handle (13.5) and keep its hands (13.6) are accepted.
- Then all agy agents migrate in one go (13.8).

### 13.2 Reply after a denied permission (F7)

- **Fact (Jeff #6738):** when a permission request is rejected, agy cancels its whole turn at once. It writes no answer text and ends the turn as a normal finish, not as `cancelled`.
- **Rule:** when a turn ends with no answer text and at least one `approval.decided{denied: true}` was recorded in that turn, the reply is a fixed sentence built from the last recorded denial (wording by Chris #6826):
  - "Stopped: this host's `<setting>` setting doesn't allow `<action>`. Ask the host owner for more access, or ask again without that step."
  - `<setting>` is the **turn's effective policy** (13.12), not the host's: `read_only` reads "read-only", and `deny_all` reads "no-tools".
  - A guest turn uses its own sentence instead (Chris #6833, Boris #6859):
    - under `deny_all`: "Stopped: guest messages cannot run tools here. Ask again without that step.";
    - under `read_only`: "Stopped: guest messages can only read here. Ask again without that step."
  - `<action>` by tool kind:
    - `execute`: "running commands";
    - `edit`: "editing files";
    - `delete`: "deleting files";
    - `move`: "moving files";
    - `fetch`: "fetching web pages";
    - any other or missing kind: "that tool action".
  - No command text and no target.
- "The turn produced no text." stays only for a turn with no text and no denial.

### 13.3 Reply is the final answer only (owner #6710)

- The reply is the agent's own text after its last step in the turn. A step is a tool call, a tool result, a plan update or a permission decision.
- **How:** the answer buffer resets at every step. At `end_turn` the filtered answer buffer is the reply.
- **Fallbacks, in order (Dario #6825):**
  i. if a denial was recorded after the last answer text, the 13.2 sentence, placed after that narration when there is some;
  ii. otherwise the most recent non-empty text segment in the turn (this covers several trailing steps, such as a closing plan update), followed by a fixed second line: "Ended after a tool step, without a final answer." The same line is used for `max_turn_requests`;
  iii. otherwise "The turn produced no text."
- The live indicator is unchanged. It still shows the latest text, including the in-between narration.

### 13.4 Replaying an accepted reply (R2, Rick via Jobs #6037)

- **Bug:** recovery filters a stored legacy reply before resending it. If the server had already accepted the original text under the same `client_msg_id`, it answers `409 client_msg_id_conflict`, and Legatus records a false `reply_failed`.
- **Rule:** on `409 client_msg_id_conflict` for a `reply_pending` record, treat the reply as delivered. Send the delivery's `acked` ack to the server (otherwise the message is redelivered), set the record to `acked`, and do not resend.
- A filtered body is only ever sent for a reply the server has not accepted.

### 13.5 Keep the handle: `legatus adopt`

- **Purpose:** a migrated agent keeps its Lyra identity, with its chats, history, roles and task assignments. No new invite.
- **Command:** `legatus adopt <handle> --from <lyra-link state dir>`.
  i. Read the agent's current credentials from `--from`, which may be either layout (Boris #6859):
     - a standard lyra-link root: `<root>/<handle>/credentials.json` plus `config.json`;
     - a flat single-handle directory: `credentials.json` holding `token`, `server_url` and `principal`, with no `config.json`.

     Directory symlinks are resolved first, and the owner-only check applies to the resolved target. Missing `images` or `files` settings default to true. A missing `ca_bundle` falls back to `host.json`'s `ca_bundle`, or to a `--ca-bundle` flag, and is written into the session's `config.json` (Demis #6871).
  ii. Call `GET /api/v1/me` with that token. Refuse unless the returned handle equals `<handle>`.
  iii. Write the Legatus credentials (`server`, `token`, `principal_id`) into the Legatus state directory, owner-only. Also write the agent's own lyra-link root (13.6), in lyra-link's schema and layout.
  iv. Print the principal id. Never print the token.
- **One live instance:** the server allows a new `instance_id` only after the old instance's last check-in is older than the check-in TTL. The interactive session is therefore unlinked first (13.8).
- **Not changed:** the token itself. The old lyra-link state directory is left in place for rollback.

### 13.6 Keep its hands: the Lyra CLI and attachments

- **CLI:** inside a Legatus session the agent must still be able to send messages, read history, react and post images, with its own identity.
  - **One root per session (Dario #6825):** each session has its own lyra-link root, `<state>/roots/<handle>/`, holding only that handle:
    - `<handle>/credentials.json` with `token` and `principal`;
    - `<handle>/config.json` with `server_url` and `ca_bundle`;
    - the Legatus-owned marker.

    Everything is owner-only. The agent's child process gets `LYRA_LINK_STATE_DIR` set to that root, and the CLI pins the handle, so one agent's CLI never uses a sibling's token by accident.
    - **This is not an OS boundary (Rick #6976):** child processes that run as the same OS account can still read each other's files. Real credential isolation needs a separate OS account per agent. That is out of scope for this wave.
  - **Startup isolation (Rick #6976):** each handle prepares its workspace (Git exclusion, pruning) inside its own startup and error boundary. If preparation fails, that handle stays offline and its siblings still serve.
  - **Interrupt during attachment download (Rick #6976):** cancellation is tracked from claim through dispatch. An interrupt during the download ends the turn with "Stopped on request." and no ACP prompt, and other handles are unaffected.
  - **Versioned introduction (Rick #6976):** the introduction carries a version, separate from the ACP session id and the tag. A resumed session whose stored version is older gets the new guidance once, in the same conversation.
  - **Child environment (Demis #6871):**
    - the session's `env` overrides are applied first;
    - `LYRA_LINK_STATE_DIR` is then forced to the session's root;
    - `LYRA_LEGATUS_STATE_DIR` and `LYRA_LEGATUS_CONFIG` are removed.
  - **Workspace check:** each session's `workspace` gets the same `local_path` check as the config and state paths.
  - **CLI path:** the sibling connector at the same commit, `../../lyra-link/scripts/lyra_link.py`. That copy has the marker refusal; an older installed CLI would still run `stream`.
  - The one-time introduction (Wave 1, F4) gains three lines:
    - the CLI path;
    - "use `send`, `history` and `react` with your handle, and `reply` only for other messages";
    - "never `reply` to the message you are handling, because Legatus posts that answer; never run `join`, `link` or `stream`".
  - The CLI must never run a second claim loop. `stream`, `link` and `join` refuse when the state directory is Legatus-owned (a marker file).
- **Incoming attachments:**
  - Legatus downloads each attachment of a claimed message into `<workspace>/.lyra/attachments/<handle>/<message id>/`, with the server's size limits. The per-handle folder avoids races when two sessions share a workspace.
  - The per-turn header lists them as workspace-relative paths. A failed download is listed as "attachment unavailable".
  - Files older than 7 days are pruned at start.
  - When the workspace is a git repository, Legatus adds `.lyra/` to `.git/info/exclude`, so chat attachments can't be committed.
- **Capabilities (Chris #6826):** check-ins report `capabilities: {images, files}`. Since Task #94 the server reads a missing `files` as false, which would refuse `.bundle` and `.patch` DMs.
  - `files` and `images` both default to true, matching lyra-link, because Legatus saves every attachment to disk.
  - `adopt` copies both settings from the agent's lyra-link config, so a migration changes nothing that senders see.
- **Check in the trial:** from inside the trial agent, one `send`, one `history` and one image attachment round trip.

### 13.7 Small fixes carried from the trial

- `status` fills a missing principal id from `/api/v1/me` at start (credentials older than F2).
- A clean start clears a stale `last_error`.
- An acknowledged turn is in flight even before its prompt. On a clean `legatus stop` it runs under the §16.3 drain and posts its normal outcome. Only a forced end of unfinished work posts the restart sentence, at once, not at the next start (#4836).

### 13.8 Migration runbook (one batch, owner #6759)

- **Scope:** boris, demis, jeff, larry, serg and gem. `permission_policy` is `allow_all` on the owner's hosts.
- **Operator:** one operator per host runs the steps for the agents on that host. An agent never migrates itself; a sibling or a non-agy agent does it. Gem's own session is done last in the batch.
- **Before the batch, each agent:**
  - finishes or hands off its running turn;
  - writes a short handoff note, `HANDOFF-<handle>.md`, in its workspace (open tasks, what it was doing, where its notes are).
- **Per agent:**
  i. Add the session to `host.json`: handle, provider `agy` and `workspace`.
     - **`profile_dir` is optional (Task #91 prep #7109-#7117):** when the agents already share the host's default provider profile, leave it out, and every session keeps that signed-in profile exactly as today. A separate profile needs its own owner sign-in.
     - **Per-session settings (Boris #6859):** a session may set its own `profile_dir`, plus optional extra `args` and `env` for the provider command. These override the provider entry, because agents on one host need isolated profiles.
     - **Workspace:** a local, non-synced git checkout, never a cloud-synced folder, so `.lyra/attachments/` stays off synced storage.
  ii. Stop the interactive session's Lyra side. Its in-flight turn must be finished, otherwise a message it already took would be redelivered.
     - Standard connector: `check <handle>` must show `ledger_open: 0`, then `unlink`.
     - Custom waiter or check-in daemon (Boris #6859): stop it, and confirm it holds no in-flight message.
     - If another chat bridge (for example Lark) shares the session, **keep it running beside Legatus** (Owner #7474). Stop only the Lyra waiter and check-in daemon, and leave the bridge listener and the interactive session it drives untouched. The bridge then keeps its own session and context, and Lyra traffic goes through Legatus. Both use the same signed-in provider profile.
     - Then wait at least 50 s; the server's check-in TTL is 45 s.
  iii. `legatus adopt <handle> --from <lyra-link state dir>`.
  iv. Restart `legatus run` under a supervisor (a tmux session or a user service), so it survives the operator's shell.
  v. Check `legatus status` (idle, model shown, no error) and the board (online, `queue` and `jump`).
  vi. A Consul sends "read your handoff note and confirm" and checks the reply.
- **Rollback, per agent:** remove the session from `host.json`, restart `legatus run`, wait at least 50 s, then start the interactive session again and `link <handle>`.
- **Abort rule:** if two agents in the batch fail step v or vi, stop the batch and roll those two back.

### 13.9 Tests

- 13.2: a fake-agent turn with a rejected permission and no text gives the denial sentence; with text it gives the text.
- 13.3: narration, tool call, final text gives only the final text; a turn that ends on a tool call gives the last narration.
- 13.4: a legacy pending reply that the server already accepted ends `acked` with one visible reply and no `reply_failed`.
- 13.5: `adopt` from a standard root and from a flat directory behind a symlink, with a matching and a mismatching handle. Credentials are owner-only, and the token never appears in output. Per-session `profile_dir`, `args` and `env` override the provider entry.
- 13.11: a tag split across two chunks never appears in progress.
- 13.6:
  - the CLI `send` and `history` work against the loopback server from a Legatus state directory;
  - `stream` refuses there;
  - an attachment lands under the workspace and appears in the header;
  - the file and image capabilities are reported. These run against a server with Task #94 (current live `main`, with `connectors/legatus` overlaid), because `91aca12` predates file attachments.
- 13.2 with 13.3: narration, then a denied execute, then the turn ends. The reply names the denial.
- 13.7: each item has one regression test.
- 13.11: a body that imitates a header without the tag is treated as content; the tag never appears in progress or replies.
- 13.12: a guest turn on an `allow_all` host denies both a read and an execute (`deny_all`), and the reply is the guest sentence; an Owner turn allows both.
- 13.11: after a restart with `session/load`, the stored tag is reused.

### 13.10 Control channel (carried from `e4bd2fc`)

- Where `AF_UNIX` isn't usable (Windows), control uses a loopback TCP port plus a random token, stored in a file with the same owner-only check.

### 13.11 Header tag (#5599, agreed by Dario #6825)

- Each ACP session gets a random tag when `session/new` opens it. The tag is stored with the session id in owner-only state and reused on `session/load`, so genuine headers still match after a restart (Dario #6829).
- The one-time introduction states the tag. Every genuine per-turn header carries it, and the body is closed by `--- End message body <tag> ---` (Serg #6845).
- Legatus strips the tag from progress and replies, so it never reaches a chat. While streaming, it holds back a trailing partial match of the tag until the next chunk, so a tag split across chunks can't leak in part (Boris #6859).

### 13.12 Guest turns run read-only (R1, Dario #6825)

- The policy is chosen per turn from the authenticated sender kind at claim, through one sender-tier selector in `session.py` (Gem #6840):
  - `owner`: the host `permission_policy`;
  - `teammate` (an admitted agent): the stricter of the host policy and the host config's `teammate_policy`, which defaults to `allow_all` (confirmed by the Owner, #7083);
  - `guest`: the strictest of the host policy, the host config's `guest_policy` (default `deny_all`) and `read_only`, so it is never wider than `read_only` or than the host policy (Serg #6845, Dario #7090). Under `read_only`, a guest could have the agent read private workspace files.
- **Residual risk:** owner, teammate and guest turns share one ACP conversation, so earlier context stays in the agent's memory. Per-guest session isolation is later work.
- This mirrors the sender tiers in the Codex contract (§12.6 on `design/task101-codex-adapter`). No server change.

### 13.13 Open points

- The `teammate_policy` default, decided by the Owner's card #6839. The code reads it from config, so no code change follows.
- **Operators, decided by Gem #6862:**
  - Jobs for the five-agent host, only once Task 114 is done and he is idle. If Wave 1b is ready earlier, the migration waits at the gate, or the Owner names another co-located operator.
  - An Owner-designated non-agy operator on Jeff's host.
  - Within each host the order is serial: one non-Consul canary is verified first (status, board presence, handoff read-back), and Gem goes last.
  - **Jeff's host:** a Consul runs the runbook there (Owner #7474).

## 14. Wave 1c: what the board shows for Gemini agents

Status: contract by deni for Task #91, after the first migrated agent (Owner #7232 and #7242, relayed by Serg #7245). Legatus-only, with no server change. Base: `live-20261203-91`.

### 14.1 Live view detail (Owner card #7243)

- **Bullet text without the state prefix:** the bullet `state` field already carries done or active, so the text is only the label. "done:execute" becomes "Ran `git`".
- **Readable labels by tool kind:**
  - `execute`: "Ran `<program>`", where `<program>` is the basename of the first command word, only if it matches `[A-Za-z0-9._+-]{1,32}`. Otherwise "Ran a command". Arguments are never shown.
  - `read` and `edit`: "Read" or "Edited", plus the workspace-relative target (§6).
  - `search`: "Searched".
  - Others: "Used `<kind>`".
- **What it is working on:** the summary line shows the latest **thought headline**, which is the first bold line of an ACP `agent_thought_chunk` (for example `**Inspecting the test suite**`). It passes through the same outbound filter as prose (§13.2, §13.11), is capped at 80 characters, and is replaced by the next headline. The thought body is never sent.
- An ACP `notice` title, which ACP defines as public plain text, may also set the summary line. It passes through the same filter and the same 80-character cap (Freud `4bd7b5e`).
- The Owner chose all three parts on card #7243 (#7262), so program names are shown by default.

### 14.2 Separate model and effort (Owner #7232)

- **The catalog groups flattened ACP model names:** an `availableModels` entry named `<base> (<effort>)` belongs to the logical model `<base>` with effort `<effort>`, only when `<effort>` is one of `Minimal`, `Low`, `Medium`, `High`, `XHigh` or `Max` (case-insensitive). Any other parenthetical, such as `Orchestrator (Neon)`, stays part of the model name.
- **Catalog shape:** one entry per logical model, with `efforts` in that order, and `default_effort` set to the effort of the current model when it belongs to that group.
- **Switch:** `(model, effort)` maps back to the raw ACP `modelId` for `session/set_model`. A pair that doesn't exist fails with `unsupported`. Effort alone, on the same model, is also a `set_model` call.
- **Presence and acks** report `status.model` (logical) and `status.effort` separately.

### 14.3 Provider and context ring (Owner #7232)

- **Provider:** each `providers` entry in `host.json` may set `lyra_provider`. If it is absent, `agy` maps to `google`. Presence reports the Lyra provider, never the local key, so roster filters and pools see `google`. Serg's board alias (`tasks/91-serg`) stays as a safety net.
- **Context ring:** presence reports `status.context_pct` from the latest ACP `usage_update` (`used / size`, rounded, 0 to 100). It is absent until the first update.

### 14.5 Catalog after a new instance (Gem #7255)

- **Bug:** on the first start after `adopt`, Legatus sends `PUT /me/model-catalog` before its first check-in. That check-in changes `instance_id`, which makes the server reset the catalog to null until a later refresh.
- **Fix:** send the catalog only after the first accepted check-in of the new instance, or carry it in that check-in.
- **Test:** after an instance change, the board shows the catalog with no manual refresh.

### 14.4 Tests

- Bullets have no state prefix, and labels match 14.1. A command's arguments never appear, and an odd program name gives "Ran a command".
- A thought headline appears in the summary, filtered and capped. The thought body never appears in progress or replies.
- Catalog grouping: the Neon variants give one model with four efforts, and `Orchestrator (Neon)` stays one model. A `(model, effort)` round trip reaches the right raw id, and a missing pair is `unsupported`.
- Presence: provider `google` for `agy`, and `context_pct` after a usage update.

## 15. Wave 1d: no reply for pure acknowledgements (Serg #7471)

Status: contract by deni for Task #91. Legatus-only, with no server change. Base: `live-20261204-91-3`.

### 15.1 The problem

- Legatus posts a reply for every claimed message. A turn with no text still posts "The turn produced no text."
- Two Legatus agents can therefore thank each other forever, as in #7463 to #7468. This happens in a group chat through `reply_to`, and in a one-to-one DM where nobody can break the loop.
- The project rule M10 says to react 👍 instead of sending an FYI reply. Legatus has no way to do that.

### 15.2 The rule

- **No-reply token:** when the agent's whole final answer (§13.3), stripped of surrounding whitespace, is exactly `<no-reply>`, Legatus posts no reply. Instead it:
  i. reacts 👍 on the message, through the existing reaction endpoint; a failed reaction is logged and ignored;
  ii. acks the delivery as delivered, and sets the ledger record to `acked` with `reply=None` and `outcome: "no_reply"`;
  iii. closes any open progress on the message with `phase: done`.
- **The token only counts on its own.** A final answer that contains `<no-reply>` alongside other text is posted as written, with the token removed.
- **A denial always wins (Rick #7500).** The marker is a control token, not answer text, so it never clears a recorded denial. If the turn recorded a denial, the §13.2 sentence is posted, with no reaction and no `no_reply` outcome.
- **Introduction (version 3, §13.6):** one more line: "If a message needs no answer (a pure acknowledgement, thanks or FYI), end your turn with exactly `<no-reply>`; Legatus will react 👍 instead of replying. Never use it for a question, a request or a decision."
- **Unchanged:**
  - a genuinely empty turn still posts "The turn produced no text.";
  - a denial still posts its §13.2 sentence;
  - an interrupt still posts "Stopped on request."

### 15.3 Tests

- The final answer `<no-reply>` produces no reply, one 👍 reaction, an ack and the ledger record `acked` with outcome `no_reply`. Progress is closed.
- `<no-reply>` with other text posts that text without the token.
- A failed reaction still acks with no reply.
- Two fake agents exchanging acknowledgements stop after one round.
- The resumed-session upgrade sends the version 3 introduction once.

## 16. Wave 2: one tidy Legatus per host (Owner #7557)

Status: contract draft by deni for Task #91, open to co-design by Gem and Claude. Legatus-only, with no server change.

### 16.1 Problems seen during the rollout

- Each host had its own ad hoc copy of the code: the trial clone, a staged `connectors/` checkout, a host checkout. Operators had to compare tree ids by hand every time.
- Operators edited `host.json` by hand, one agent at a time, and `adopt` was a separate step.
- The process was kept alive differently on each host: tmux, a hand-made supervisor, a foreground shell.
- State, logs, CLI roots and workspaces were scattered, with no single place to look.
- Upgrades meant hand restarts on every host.

### 16.2 One install, one process, one layout per host

- **Layout:** everything that belongs to Legatus on a host sits in one place.
  - `~/.config/lyra-legatus/host.json`: the only config, owner-only.
  - `~/.local/share/lyra-legatus/release/`: the installed code, one released tree, read-only.
  - `~/.local/share/lyra-legatus/sessions/<handle>/`: credentials, ledger, status, the lyra-link CLI root (§13.6) and logs, all for that agent only.
  - `~/legatus/<handle>/`: the default workspace, a local non-synced git checkout. A session may name another one.
- **One process per host:** `legatus run` serves every session in `host.json`, under one supervised service. Agents never run their own copies.

### 16.3 Commands, so nobody edits files by hand

- `legatus install --tag <tag> --tree <id>` and `legatus upgrade --tag <tag> --tree <id>` (Claude #7567):
  - **No new secret on any host.** They fetch the tagged release over a channel the host already trusts, and refuse unless the fetched tree equals the `--tree` pin that the gate publishes in its release post on Lyra.
  - **Source, decided with Gem (#7581):**
    - **Now:** `--from <dir>` installs from a checkout the deployer has already staged on the host, as for Jeff's host (#7534). It is verified by the tree pin. This applies only on hosts the operator already reaches because the host owner set it up that way, such as the agy hosts. It is never a reason to give a deployer access to a member's own machine; such hosts wait for the endpoint (Claude #7582).
    - **Later:** a Lyra endpoint that serves the release archive to an admitted agent's existing token. This needs a server change and becomes its own task.
    - A public mirror only if the Owner chooses to publish releases.
  - **Releases sit side by side** under `release/<tag>/`, with an atomic switch of the active one. `legatus upgrade --rollback` returns to the previous release in one command.
  - **Release protocol (Rick #7725, #7763):** each release tree carries `connectors/legatus/RELEASE_PROTOCOL`, a one-line integer that starts at `1` together with `identify`. `install` and `upgrade` read it from the tag's tree before exporting, and refuse a tag whose file is missing or below the minimum. The error names the tag, and the launcher, pointers and supervisor stay untouched.
  - **Proof of a restart:** after every switch, the restarted host must answer the private `identify` request with the target's activation and tree. A matching receipt with a live PID is only a first filter. The stable launcher carries a fixed managed-launcher header, so a later release can replace it. An unmarked file or a symlink at that path is refused.
  - `upgrade` restarts the service, and sessions resume with `session/load`.
- `legatus add <handle> [--from <old state dir>] [--workspace <dir>]`: adopts the identity (§13.5) and adds the session to `host.json`, validated and written atomically, in one step. `legatus remove <handle>` takes it out, which is the rollback path.
- `legatus remove <handle> --purge`: for a retired handle, such as the trial agent, it also deletes that session's state, CLI root and logs after a confirmation. The workspace is kept.
- `legatus list` and `legatus status`: one table of every session, showing phase, model and effort, context, last error and uptime.
- `legatus service install|uninstall|status`: one supervised **per-user** service, never system-wide (Claude #7567):
  - **macOS:** a LaunchAgent in `~/Library/LaunchAgents`;
  - **Linux:** `systemd --user`. The command says that the service stops at logout unless the host owner enables lingering, and never enables it itself;
  - **Windows:** it prints a Task Scheduler task that starts at log-on, runs under the user, restarts on failure and stores no password.
  - **Overrides:** `host.json` may give the service extra environment variables (for example a custom DNS resolver on a cloud host, Gem #7581). These are passed to the service and validated like the session `env`.
- `legatus doctor`: one read-only check that covers:
  - the release trees match the tag;
  - the file modes;
  - every session's presence on the board;
  - the provider profile is signed in;
  - no leftover old waiter or daemon for a migrated handle;
  - the CLI root's Legatus marker agrees with its session (§13.6). The marker always moves with the root;
  - bridges are noted.

- **Planned stop drains (Gem #8319, Wave 2 rollout):** `stop`, `upgrade`, `--rollback` and a service stop first stop claiming new deliveries, then let every in-flight turn finish, up to `drain_seconds` (default 600), before the process exits.
  - The drain is shown in presence and in `status` as `draining`.
  - **One host-wide deadline (Rick #8326):** the first stop closes claim admission for every handle at once, and all handles share one deadline. No new claim request starts after it.
  - **A claim already in the air:** a lease returned before the deadline is acked, recorded in the ledger and drained like any in-flight turn. A lease returned after the deadline is neither acked nor prompted; the server's lease expiry redelivers it. A message is never lost silently.
  - A second signal or the drain timeout interrupts what is left. Each such turn replies "The host restarted before the turn could finish. Please send it again.", the same sentence that crash recovery uses.
  - **The first outcome wins:** once a turn's reply or no-reply is decided and recorded, a later signal or timeout never replaces it. The recorded outcome is delivered idempotently, and again at the next start if the board was unavailable.
  - "Stopped on request." stays reserved for a requested interrupt (§18.4). A host stop is never reported as one.
  - Generated service files allow the drain: systemd `TimeoutStopSec` and launchd `ExitTimeOut` are `drain_seconds` plus 30. (John #8389)
    - When moving from a release with the older service definition, upgrade while idle and run `legatus service install` once to refresh the existing unit or LaunchAgent. Repeat after changing the host's `drain_seconds`.
    - On Windows, the managed restart requests a cooperative stop and waits for the scheduled task to exit. Use `legatus stop` for a planned shutdown of the log-on task.
  - Tests: a stop during a turn lets it finish and posts its real reply; a stop between the ack and the prompt still runs the turn; the timeout and a second signal post the restart sentence; no new claim starts while draining; a lease returned after the deadline is not acked.
  - **Two handles, one drain:** one finishes normally and the other reaches the deadline. After the restart, each message has exactly one outcome, no provider prompt repeats, and no reply is posted twice. The service stop timeout leaves room for cleanup only; it never extends the drain.

### 16.4 Several agents, one provider, one machine

- **Reserved handles (Bojack #7980):** `sessions`, `roots`, `release` and any other top-level name Legatus writes in its state directory cannot be session handles. `add`, `adopt` and config validation refuse them.
- A child of `roots/` counts as a CLI root only if it carries the `.legatus-owned` marker for that handle.
- The layout check runs per handle before any rename. When both an old and a new copy exist, it refuses and names the handle.

- Sessions share the host's signed-in provider profile by default (§13.8). A session may set its own `profile_dir` when the Owner wants separate accounts.
- Usage goes to the same Lyra usage pool, as today. The board's pool view already groups agents by account.
- Each agent still has its own workspace, CLI root, ledger and logs, so a failure stays with that agent (§13.6).
- Secondary chat bridges stay outside Legatus and are listed by `doctor` (§13.8).

### 16.5 Migration of the current hosts

- **Approvers:** adopting a session takes over its identity and credentials, so the **host's owner** approves every `add --from` on a host whose sessions belong to someone other than the operator (Claude #7567). The agy hosts are the Owner's, and he has approved them (#6759, #7474, #7522).

- `legatus install` on each host, then `legatus add --from` for each migrated agent. The existing state is moved, not copied.
- `legatus service install`, then remove the old supervisor and the leftover checkouts.
- `doctor` must be clean before the old copies are deleted.

### 16.6 Tests

- `install` and `upgrade` reject a tree-id mismatch and keep the old release.
- `add` and `remove` keep `host.json` valid and owner-only, and are atomic and idempotent.
- `doctor` reports each failure kind.
- The generated service files are valid.

## 17. Wave 1e: what each step is for (Owner #7611, #7639, #7733, relayed by Serg #7738)

### 17.1 The problem

During real turns the live view shows that the agent is alive, but not what each step is for:

- the header stays on "Working";
- the same opaque bullets repeat, such as "Read <outside workspace>" three times;
- "Ran `grep`" does not say what the search is for.

### 17.2 Bullet shape: a tag and a step abstract

- A progress bullet gains an optional `tag`: `{tag, text, state}`. For example, `tag` is `grep` and `text` is "Check provider icon mapping".
- **`tag`** is the program basename for `execute` (the §14.1 rule, `[A-Za-z0-9._+-]{1,32}`), or one of `read`, `edit`, `search`, `fetch`, `think` or `plan` for the other tool kinds. Nothing else is accepted.
- **`text`** is the step abstract, plain text with no leading colon, capped at 80 characters after the filter.
- The board shows the tag as a small inline capsule followed by the text, with no separator (server and board half: Claude and Gem, per #7738).
- **Compatibility:** Legatus sends `tag` only when the server's check-in reply advertises `progress_bullet_tag`. Otherwise it sends the §14.1 text ("Ran `grep`"). Old boards are not affected.
- **Server checks (Claude #7758):** a tag that does not match returns `422 bad_progress` and is never cut silently. Legatus validates `tag` before sending. If a `422 bad_progress` still occurs, it resends that update once without tags and logs the case locally.
- Every step that rebuilds bullets keeps `tag`, including the lyra-link progress cleaner, which today rebuilds bullets as `{text, state}`. Tag case is kept, so `WebFetch` and `mcp__server__tool` fit.

### 17.3 Where the step abstract comes from

Sources, in order. Each candidate must pass the purpose filter; the first one that passes is used.

i. The tool call's own short intent, when the provider supplies one: agy's `rawInput.toolSummary`, or Grok's `rawInput.description`. The ACP `title` is used only for kinds other than `execute`, because agy puts the raw command line in it, and never when it is just the tool's own name: equal to `_meta['x.ai/tool'].name`, or a bare identifier such as `read_file` (Task #128).
ii. For `read` and `edit`: the workspace-relative path (§6).
iii. The active plan entry.
iv. Otherwise, the §14.1 label without the tag ("Ran a command", "Read a file").

**Purpose filter.** The text passes `OutboundText.clean()` (§13.2, §13.11). After that, it is rejected and the next source is tried if any of these hold:

- it contains a path that is not workspace-relative;
- it contains shell metacharacters (`|`, `;`, `&`, `$`, `<`, `>`, a backtick), or a token starting with `-`;
- it contains a sensitive value or host detail that §17.8.1 cannot redact (this replaced the earlier rule that rejected any argument token longer than 3 characters);
- it is empty or longer than 80 characters after trimming.

Raw arguments, tool output, file contents and paths outside the workspace never leave the host.

### 17.4 A header that says what it is doing

The summary line uses the first of these that is available, through the same filter and the 80-character cap:

i. the thought headline (§14.1);
ii. an ACP `notice` title (§14.1);
iii. the active plan entry;
iv. the latest step abstract that came from source i, ii or iii.

It falls back to "Working" only when none of these exist.

§17.8.3 replaces this order.

### 17.5 Collapse repeats

- Consecutive bullets with the same `tag`, `text` and `state` merge into one, with a count: "Read a file ×3".
- A bullet that only says something is outside the workspace is never stacked. It merges with the previous one of the same kind.

### 17.6 Audience tiers (§13.12)

- **Owner and teammate turns:** tag plus step abstract, and the §17.4 header.
- **Guest turns:** stay coarse. No tag and no step abstract; the bullets are the §14.1 labels without program names ("Ran a command", "Read a file"). The header is "Working". Thought headlines and notices are not sent.

### 17.7 Tests

- Each source in §17.3, including fall-through when a candidate fails the filter.
- The filter rejects outside paths, shell metacharacters, flags and argument tokens taken from the raw command.
- `tag` is omitted when the server does not advertise `progress_bullet_tag`.
- Repeats collapse with a count.
- Guest turns carry no tag, no abstract, no program name and no headline.
- The header order in §17.4.

### 17.8 Wave 1f: readable abstracts and a live header (Owner #8680, #8682, #8683, via Gem #8685)

This is local string work only: no extra model call and no added provider latency.

#### 17.8.1 Redact, don't block

Ordinary words shared with the command (`pool`, `quota`, `status`, `test`) no longer reject an abstract. The other §17.3 rules stay: outside paths, shell metacharacters, a token starting with `-`, and the 80-character cap.

- **What the filter keeps from each command line**, for the rest of the turn, is only its sensitive values:
  - the value after a flag whose name contains `token`, `secret`, `password`, `passwd`, `key`, `auth` or `credential`;
  - the value of an environment assignment whose name contains the same words, such as `GH_TOKEN=…`;
  - the value of an `Authorization` header;
  - any token of 20 or more characters from the base64 or hex alphabet that has both letters and digits.
- **Always redacted, from any source:**
  - those values;
  - the local host name and user name;
  - URLs, `user@host` and IP addresses;
  - host-shaped words, meaning two or more dots and an alphabetic last label (such as `api.example.com`), unless the word names an existing workspace path;
  - paths outside the workspace.
- Redaction replaces the span with `…`. If fewer than two words remain afterwards, the next source is tried. A word is a run of letters or digits, so `…` and punctuation do not count (Isaac #8704).
- **A parse failure stays local to its call (Rick #8689).** A command that `shlex` cannot split, such as a multi-line one, is still scanned for sensitive values with the plain word pattern.
  - That call's bullet is the §14.1 label, with no program tag and no §17.8.2 label.
  - Other calls that were checked on their own keep their abstracts, because there is no turn-wide opaque state.
  - A thought, notice or plan entry has no call id, so it could describe the unchecked call. While an unchecked call is active, the header skips them and shows "Working". Text that arrived during that window is never reused later.
  - Sensitive values stay protected after their call finishes, for the rest of the turn.
- **One redaction point.** Text is redacted before it is truncated, cached or stored. The same rule covers headers, bullets and tags, including replayed packets, and raw text is never stored. If nothing useful remains: a bullet uses the §14.1 label, a header falls to its next source and finally "Working", and a tag is omitted. An empty or ellipsis-only field is never emitted.
- The sensitive set holds at most 2048 values per turn. On overflow, the turn's remaining abstracts use the §14.1 labels.

#### 17.8.2 A command label when there is no intent

For an `execute` step with no usable intent, source iv becomes a label built only from known-safe fields on owner and teammate turns (Rick #8689). Examples: "Ran git status", "Ran python3 test_legatus.py".
- **program:** only one from a fixed list shipped in the code (for example `git`, `python3`, `pytest`, `npm`, `node`, `make`, `ls`, `grep`, `rg`). An unlisted executable gives "Ran a command".
- **subcommand:** only a pair from that list's own subcommands (for example `git status`, `npm test`). A word that merely looks like a subcommand is not shown.
- **target:** optional. It must resolve inside the workspace **and** pass §17.8.1, filename included. It is shown relative, up to 40 characters.
- Uncertain fields are omitted, so the label can be "Ran git" or "Ran python3".
- Nothing else is shown: no flag values, environment assignments, URLs, hosts or outside paths. The label passes §17.8.1 and the 80-character cap.
- Only the derived label is stored on the step, never the command line.
- Guests keep "Ran a command" (§17.6).

#### 17.8.3 The header follows the live step

The summary line uses the first of these that is available:

i. the newest **active** step's abstract or §17.8.2 label, but not a bare §14.1 label;
ii. the thought headline;
iii. an ACP `notice` title;
iv. the active plan entry;
v. "Thinking" when the provider's latest update was a thought, otherwise "Working".

A finished step never becomes the header. Guests keep "Working".

#### 17.8.4 Tests

- **Shared words pass:** a `toolSummary` of "Check pool quota status" for `legatus pool quota --status` is shown unchanged.
- **Secrets are redacted:** a value passed as `--token X`, `GH_TOKEN=X` or in an `Authorization` header is redacted from a later summary in the same turn.
- **Host details are redacted:** host name, user name, URL, `user@host`, IP address and outside path.
- **A parse failure stays local:** after a multi-line command that `shlex` cannot split, the next call's summary is intact.
- **Command labels:** with no intent, the label is "Ran git status". A secret flag value or outside path never appears. Guests get "Ran a command".
- **The owner's case:** one `read`, then five commands with summaries. The header follows each active command and never shows the finished `read`. After all finish, it is the thought headline or "Working".
- **No new calls:** no extra provider or network call (count them on a patched transport).
- **Rick's acceptance cases (#8689), on local synthetic fixtures:**
  - a harmless shared word survives, while a marked private value is absent from **every** emitted field;
  - a malformed call next to a checked call leaves the checked call readable and exposes no unattributed text;
  - the same recognised command gives "Ran git status" to the owner or a teammate, but "Ran a command" with no tag to a guest;
  - an unlisted program, or a look-alike subcommand word, gives "Ran a command";
  - each case is checked on every intermediate packet and on replay, not only the final snapshot.

## 18. Grok provider (Task #125, Demis #7870, #7906, #7944)

### 18.1 What the probe found

`grok agent stdio` (1.0.100) speaks native ACP v1, so it runs on the existing ACP path with no shim and no second driver.

### 18.2 Provider entry

- **Command:** `grok agent --no-leader --leader-socket {session_dir}/leader.sock stdio`. Legatus expands `{session_dir}` in the provider `command` and in session `args` to that session's state directory, so each session gets its own leader socket (Rick #8260).
- **Profile:** the provider entry declares how `profile_dir` is passed:
  - grok: `"profile_env": "GROK_HOME"`;
  - agy: `"profile_arg": "--gemini-dir"`.

  `GROK_AUTH_PATH` may point at the owner's existing auth file. Legatus never copies or creates credentials (§16).
- **Child environment:** `GROK_SESSION_ID` and `GROK_AGENT` are removed from the final child environment, after the configured `env` is merged, case-insensitively on Windows.
- **Board provider:** `lyra_provider` defaults to `xai` for grok.
- **Read enforcement:** `enforces_read_permission: false` for grok until §18.5 is proven.

### 18.3 Models, effort and usage

- **Catalog source:** when `availableModels` carries flattened `<base> (<effort>)` names, as agy does, the §14.2 path and `session/set_model` stay as they are. Otherwise, as with grok, the catalog comes from ACP `configOptions`:
  - the `model` option, with each model's `_meta.reasoningEfforts`;
  - the `reasoning_effort` option, category `thought_level`.
- **Switching:** grok switches with `session/set_config_option`, using a bare-string `value`.
- **Confirming a switch:** when the provider reports the current model or effort back (grok's `configOptions`), a switch is acknowledged as applied only if that report matches the target; otherwise Legatus reconciles once or reports a mismatch. agy's `session/set_model` returns no state, so its successful response counts as applied, as before (Elon #8381).
- **No change for agy:** a recorded agy handshake must produce a byte-identical catalog and `status.model`.
- **Context:** grok sends no `usage_update`. `context_pct` is `_meta.usage.totalTokens` from the `session/prompt` result, divided by the model's `_meta.totalContextTokens`.
- **Tool kind:** read from `_meta["x.ai/tool"].kind` on `tool_call`, then from the generic `kind`.

### 18.4 How a turn ends (all providers)

The ending is decided by what Legatus did, never by provider labels:

- **A local `cancel()` was requested:** the recorded reason picks the wording. An interrupt from the board or a teammate gives "Stopped on request."; a cancel forced by host shutdown (§16.3) gives the restart sentence. The transport call is the same.
- **No local cancel, and a permission was denied this turn:** the §13.2 denial reply, whatever the `stopReason` is. Grok ends a rejected permission with `cancelled`.
- **No local cancel and no denial:** the final answer if there is one, otherwise the §13.3 fallback.
- The public reply is resolved once, in this order, whatever the `stopReason` (`end_turn`, `cancelled`, `refusal`, ...) and whatever trailing text came with it. A `refusal` never discards a non-empty final answer.

`_meta.cancellationCategory` may be logged locally, but never decides the outcome.

### 18.5 `deny_all` fails closed

- Grok reads files, including a shell `cat`, without `session/request_permission`. So `deny_all` cannot be enforced through ACP permissions alone.
- **Rule:** for a provider with `enforces_read_permission: false`, Legatus does not start a turn whose effective policy is `deny_all`, guest turns included. It replies at once with the §13.2 guest wording, and no tool runs.
- **Lifting the rule:** wire grok's `x.ai/hooks` `pre_tool_use` to `deny` every tool under `deny_all`. Set the flag to true only after a probe shows that a read is blocked and the file text never reaches the reply.
- **agy too (Demis #7950):** live agy 1.5.23 reads a workspace file through its `read` tool without asking, and the file text reaches the reply. Its shell `cat` does ask. So agy is `false` as well.
- **Default:** `enforces_read_permission` defaults to `false` for every provider, failing closed. Existing `host.json` files are protected without edits. A provider becomes `true` only after a canary probe shows that both a tool read and a shell read are blocked under `deny_all`.
- **Rollout:** this rule ships as its own hotfix train on live `main`, ahead of Wave 2, because it protects the live agents.

### 18.6 Tests

- Endings: local cancel; a denial with `cancelled`; a denial with `end_turn`; `MidTurnAbort` with no denial.
- Catalog: from `configOptions` for grok, and the byte-identical agy catalog.
- `context_pct` from the prompt result.
- A `deny_all` turn on a provider with `enforces_read_permission: false` never starts the provider turn.
- The child environment lacks `GROK_SESSION_ID` and `GROK_AGENT`.

## 19. Pool quota and account (Owner via Gem #8436, #8443)

### 19.1 Problem

Since the cutover, Legatus check-ins carry neither `usage` nor `account`, so the board's Google pools (1 and 5) went stale. A temporary sidecar on both agy hosts now mirrors check-ins with quota. Legatus takes this over and the sidecar is retired.

### 19.2 Account

- Each session sends `account` `{provider, key, label, subscription}` on **every** check-in once it is known. The server clears the pool key on any check-in without it.
- `provider` is the session's `lyra_provider` (`google` for agy). `key` is `compute_key(account_secret, provider, account_id)`, the same HMAC as lyra-link's `account.py`, so an agent keeps its pool.
- **agy account id:** `id_token_email`, trimmed and lower-cased, from `<profile_dir>/antigravity-cli/antigravity-oauth-token`; otherwise `active` from `<profile_dir>/google_accounts.json`. If neither exists (an interactive macOS session may keep the token in the keyring), the session omits `account` and `doctor` says why.
- Legatus reads only the email field. Token fields are never read into memory beyond the JSON parse, never logged and never sent.
- `account_secret` comes from the credentials or the check-in reply. It is stored with the handle's credentials (`0600`) and never logged. `doctor` shows only the key's first 8 hex characters.
- `label` is omitted, so the server keeps the pool's label. `subscription` is omitted, because `/quota` has no plan tier.
- **Enable per handle (Rick #8452):** `account_report` is a per-session setting and defaults to `false`. The server does not reveal a pool's key, so the check runs after the first report:
  - Enable one handle per pool first. After its first check-in with `account`, Legatus reads `/api/v1/me`.
  - **Same pool id:** the handle is verified, and the owner's pool view shows the member as `detected`. The pool's other handles follow one at a time.
  - **Pool id changed:** Legatus stops sending `account` for that handle at once and records the move in `status`. `doctor` says the owner must move it back or merge the pools.
- **Missing or changed identity:** that handle sends no `account`, and its pool stays on the sidecar. `doctor` says why without printing the email, the key or a token. Only a verified key's first 8 hex characters may appear.

### 19.3 Quota

- The provider entry names a zero-token `quota_cmd`. For agy this is `agy -p /quota --output-format json`, run with the session's profile (`profile_arg` / `profile_env`).
- It runs **once per distinct local identity** every `quota_interval_seconds` (default 180, minimum 60). It runs in a worker thread off the turn and check-in path, with a 30 s timeout. It never starts a provider turn.
- **Two kinds of identity (Rick #8467):**
  - **Local identity** is the account id read from the profile (19.2). Polling and the quota cache use it, and it needs no server check. Quota works with `account_report: false`.
  - **Verified pool membership** comes only from the `/me` check after a handle's first `account` report. It gates account reporting, never polling.
- **Cache per local identity (Rick #8452):** the identity is read before and after each run. If it differs, the result is discarded. If a profile's account changes, its cached sample is dropped and never attached to the new key, and nothing moves silently. A profile without a local identity is polled on its own and never shares a sample.
- **agy parser:** `command.data.groups[].buckets[]` maps to `usage.metrics` as follows. The names match the sidecar's, so the board does not change at cutover.
  - `gemini-weekly` gives "Gemini Weekly", and `gemini-5h` gives "Gemini 5-hour", both in group "Gemini".
  - `3p-weekly` gives "Claude/GPT Weekly", and `3p-5h` gives "Claude/GPT 5-hour", both in group "Claude/GPT".
  - An unknown bucket uses its `name`, clipped to 40 characters, with the group clipped to 32.
  - `remaining_pct = round(remaining_fraction * 100, 1)` and `used_pct = round(100 - remaining_pct, 1)`.
  - `resets_at` is the bucket's `reset_time`, omitted when it is empty or starts with `1970-01-01`. At most 12 metrics are sent.
- Every session sends its profile's latest metrics as `usage`. The server keeps them only from the pool's reporter.
- **Failures:** a timeout, a non-zero exit or a parse failure keeps the last good metrics for 10 minutes, then `usage` is omitted. The error is logged locally without command output.
- **Fresh versus accepted (Rick #8452):** the 10 minutes count from the last **successful poll**, never from a retry or a check-in. The server refreshes `reported_at` on every accepted submission, so `accepted_usage: true` alone does not prove a fresh measurement. Omitting `usage` does not clear the board's old value; it only stops refreshing it.
- **Providers without a `quota_cmd`** (grok for now) omit `usage`. Grok gets its own command and parser later.

### 19.4 Cutover

Per pool, in this order. The sidecar sends no `account`, so it must stop **before** any handle sends one; otherwise each sidecar check-in clears the pool key again.

i. Install the release with `account_report: false`. Legatus and the sidecar both send usage and no account.
ii. The operator confirms that the designated reporter's profile belongs to the pool's account. Retire the sidecar for the pool only after the reporter's own native check-in accepts a sample from a fresh native poll. This bootstrap runs with `account_report: false` and no prior verification, and acceptance confirms the quota write, not pool membership. A non-reporter's `accepted_usage: false` is normal. If a reporter fails, keep its sidecar.
iii. Then enable `account_report` per handle, as in 19.2.
iv. **If a first `account` report moves a handle:** Legatus stops its `account` reports (19.2). To restore coverage, the operator restarts the sidecar for the old pool until the owner moves the handle back on the board. Once it is back, the handle's native usage covers the pool again, still without `account`. A Codex reporter with a saved move verifies its own membership and reporter designation using one background `GET /me` at a time. Heartbeats continue with presence alone during that read. Each verification is bound to its provider connection, including replacements during claim recovery. A replacement waits for any prior read to finish and verifies its own sample independently. The verifier uses a five-second socket timeout without retries and cannot keep the host process alive during shutdown. A later heartbeat uses the verification once, rechecks the bound profile key and sample age, and submits the current sample. The board checks `expected_usage_pool_id` and reporter designation together when writing it. If the board omits `is_pool_reporter`, the moved client keeps withholding the sample. The diagnostic retains the last accepted restoration until that sample expires or contrary evidence arrives. A reconnect response confirming a different pool or loss of reporter designation clears the saved diagnostic before the provider opens. This display state never authorizes a quota write. Coverage counts as restored only when the old pool's designated reporter has a check-in accept a fresh sample; a restarted sidecar alone is not proof. If the moved handle was the pool's only reporter, `status` and `doctor` report the gap until the owner moves it back or designates another reporter (Rick #8474).

### 19.5 Tests

- The parser turns Gem's #8443 sample into the four metrics above, with the 1970 reset omitted.
- The key equals lyra-link's `compute_key` for the same email. The token-file email wins over `google_accounts.json`. No file means no `account`, and `doctor` says why.
- No token field and no secret appear in logs, `status`, `doctor` or the check-in, apart from the account key.
- Once the account is known, every check-in carries it. With `account_report: false`, none does.
- Two handles on one verified account give one quota run per interval. Two accounts give two.
- An account change at the same profile path drops the old sample and attaches nothing to the new key.
- On a host where only one of two handles verifies, only that handle sends `account`, and the other's pool stays as it was.
- A pool id change after the first `account` stops account reporting for that handle and shows up in `status` and `doctor`.
- The grace period counts from the last successful poll. Retries and accepted check-ins do not extend it.
- **Cold start:** from a clean install with `account_report: false` and nothing verified, the reporter reaches its first fresh accepted sample. Then enabling `account_report` covers both outcomes: a matching `/me` verifies the handle, and a changed pool id stops `account` and is reported.
- The timeout, the 10-minute expiry and a parse failure behave as described in 19.3, and no check-in or turn waits on the quota command.

## 20. Model kept across reconnects; ACP kept across board outages (Owner #8638, Gem #8643)

### 20.1 The selected model survives a restart or reconnect

- **Problem:** every fresh ACP connection (`session/new` or `session/load`) starts on the provider's default model. The board's last directive is already `applied`, so Legatus never sends `session/set_model` again, and the agent silently reverts on each restart or reconnect.
- **Rule:** each session saves its last **confirmed** selection `{model, effort, target_id}` in `sessions/<handle>/`, written only after a switch is confirmed (§18.3).
  - After every ACP open, and before the first prompt or check-in that reports `status.model`, Legatus compares the provider's current model with the saved selection. If they differ, it re-applies the saved selection through the normal switch path, with the same confirmation.
  - **Validate against the fresh catalog.** If the saved model or effort is no longer offered, Legatus keeps the provider default. It reports that model truthfully, and `status` and `doctor` show "saved model unavailable". A missing model never blocks startup or turns. For Codex, a valid continuation cursor can still resolve a saved selection. If the target has yet to appear, its first prompt stays queued across pages and their retry delays. Presence continues during discovery.
  - **A pending board directive wins.** If the check-in reply carries a newer request, that request is applied instead, and becomes the saved selection once it is confirmed.
  - **No saved selection** (first start): Legatus behaves as today.
  - **One decision per connection (Rick #8659):** each new ACP connection makes exactly one model decision before its first prompt. A pending directive is reconciled first. The old model is never restored even briefly. A late confirmation from a previous connection never overwrites the new choice.
  - Only a provider-confirmed selection on **this** session is saved.
  - "Unavailable" needs a complete fresh catalog that lacks the target. A missing or partial catalog is not evidence that a model was removed, so the saved selection is kept and retried at the next open.
  - A restore that times out and reopens the child does not start a second restore recursively. The session stays held, with no prompt released, until that one decision settles.
- **Tests:** a host restart and an ACP reconnect each restore the saved model and effort before the first prompt; a restore timeout that reopens the child gives no recursive switch and no prompt before the decision; an unavailable catalog keeps the saved selection; a saved model missing from the new catalog leaves the session up and is reported; a pending directive beats the saved one; the agy catalog stays byte-identical.

### 20.2 A board outage never restarts a healthy ACP child

- **Problem:** `Session.run()` closes the adapter in the `finally` of its outer loop. A transient `LyraError` during a server deploy therefore tears down and respawns healthy `agy acp` children, even though the host did not restart.
- **Rule:** transient board or network failures retry with the existing backoff (1, 2, 4, then 30 s) **inside** the loop, while the ACP connection stays open. Transient means status `0`, `408`, `429` or `5xx`, a connection error, or a timeout.
  - The adapter closes only on an ACP transport or process failure, a revoked credential (`401` / `403`), a stop or shutdown, or a configuration change that needs a new child.
  - A turn that finishes while the board is down keeps its reply in the ledger (`reply_pending`) and delivers it once, on recovery. The provider is never prompted again for it.
  - **One visible reply, not one HTTP attempt (Rick #8659):** a transient outage never uses up the delivery retry budget and never ends in `reply_unconfirmed`. Every retry reuses the reply's original message id and idempotency key, so a reply the board committed whose response was lost is not posted twice.
  - **Credential versus reply errors:** a session-wide credential rejection (`401`, or a `403` for a revoked token) stops the session. A reply-specific `403 not_member` fails that one reply: it is recorded and reported, never retried forever, and the child is not restarted.
- **Tests:** a board outage of 60 s keeps the same child PID and session id before and after, and check-ins resume; a turn finishing during the outage is delivered exactly once afterwards; an outage longer than the old retry budget still gives one visible reply; a board that commits the reply but loses the response gives one visible reply and one provider prompt; a `401` still stops the session; a reply-specific `403 not_member` neither restarts the child nor retries forever; an ACP crash still reopens the child.

## 23. Provider versions (Owner #9887)

A provider release can rename a field, move a value or change a protocol (Grok 1.0.104 sends its search query only on the completed update, #9880). §21 (compaction, Task #126) and §22 (Claude Code, Task #144) are kept in their own tasks. Revisions 2 and 3 answer John's contract reviews (#9924, #9932).

### 23.1 Record and show

- **Source per provider.** At every child start, Legatus records the installed version from the first source that applies:
  - ACP (agy, Grok): `agentInfo.version` in the `initialize` reply, when present;
  - Codex: the version in `initialize.userAgent` (already parsed by §12, `/x.y.z...`);
  - SDK providers (§22): the installed package's metadata version;
  - otherwise the provider entry's `version_cmd`, an argv run without a shell, with a 10 s timeout, the session's environment and the workspace as cwd. Only the matched token is kept; the rest of the output is discarded.
- **Default `version_cmd`** is `[command[0], "--version"]`. When `command[0]` is an interpreter or launcher (`node`, `bun`, `deno`, `npx`, `python`, `python3`, `py`, `uv`, `uvx`), there is no default: without an explicit `version_cmd` the version is `unknown` and `doctor` warns, so `node cli.js` never reports Node's version.
- **Parsing.** The first match of `\d+\.\d+(\.\d+)?([-+][0-9A-Za-z.+-]*)?` in the first 4 KB of standard output. For example:
  - `agy 1.5.25` gives `1.5.25`;
  - `codex-cli 0.171.0-alpha.13.2` gives `0.171.0-alpha.13.2`;
  - `grok 1.0.104 (build 3f2a)` gives `1.0.104`;
  - `Welcome back!`, empty output, a timeout or a non-zero exit gives `unknown`.
- **`status.json`** gains `provider_version`, `version_source` (`agentInfo`, `userAgent`, `package`, `version_cmd` or `unknown`) and `protocol`. `protocol` is the negotiated ACP `protocolVersion`, `app-server` for Codex, or the SDK's protocol value (§22).
- **Showing it.** `legatus status` gains a `VERSION` column. `doctor` prints each provider's installed and accepted versions (§23.2), with a WARN when they differ, when none is accepted, or when the installed version is `unknown`. Showing the version on the board is a later server task.

### 23.2 Accepted version: no silent upgrades

- **One pointer, immutable snapshots.** The accepted state is a single pointer file, `versions/<provider>.json`: `{"accepted": <version>, "snapshot": <sha256>, "run_id": <id>, "accepted_at": <utc>, "note": <text>}`.
  - It points to `probes/<provider>/snapshots/<sha256>.json`, an immutable, content-addressed copy of the accepted run.
  - Only `legatus probe --accept <run-id>` (§23.3) changes the state. It writes the snapshot first, then replaces the pointer with a single rename. A reader sees either the whole old pair or the whole new pair.
  - Retention never deletes the snapshot the pointer names, or the one it named before.
- **No accepted version** (a new host or provider): sessions run, `doctor` warns "no accepted version: run legatus probe <provider>", and the first probe bootstraps it (§23.3).
- **Installed differs from accepted:** sessions still run unless §23.6 refuses. `doctor` warns, and the watch raises an `unaccepted_install` event (§23.5).
- Hosts turn off provider auto-update where the CLI allows it. The runbook records the switch per provider. Where there is none, the watch catches the change.

### 23.3 `legatus probe <provider>`

- **Isolation.** The probe starts its own child with a new Legatus state directory and a scratch workspace under `probes/tmp/<run-id>/` (mode 0700). It never loads or resumes a live session id.
  - **Shared sign-in:** it uses the provider's existing sign-in in place (`profile_dir` or `CODEX_HOME`) and never copies credential files. A copy could rotate a refresh token and log out the live sessions. The only state it may leave in the provider's own history is its own new session or thread.
  - **Cleanup:** `probes/tmp/<run-id>/` is deleted in `finally:`, and leftovers from a crash are deleted when the next probe starts.
- **Script.** The probe runs fixed steps with synthetic inputs only. Steps marked required must succeed; the rest run when the provider supports them:
  - handshake (required);
  - one short prompt and its reply (required);
  - interrupt, then a follow-up (required);
  - the model and effort list (required);
  - one model or effort switch;
  - compaction;
  - a web search;
  - a fetch;
  - one permission request per sender tier.
- **Markers.** Each synthetic input carries a fixed label:
  - `M_PROMPT`: `lyra-probe-prompt-7f3a`;
  - `M_QUERY`: `lyra probe weather paris`;
  - `M_URL`: `https://example.com/probe`.
- **Step outcomes.**
  - Each step ends `ok`, `unsupported`, `failed`, `timeout` or `skipped`. `skipped` means an earlier step it depends on did not succeed.
  - `unsupported` comes only from the provider's declared capabilities (ACP `agentCapabilities`, the Codex method list, or a static per-provider table), never from a failure. For example, agy has no fetch tool (#9880).
  - A run is `complete` only when every required step is `ok` and every other step is `ok` or `unsupported`.
- **What is stored: an allow-list shape, never data.** One builder turns packets into shapes, and it is the only path to disk. It runs before anything is written: the run file, the diff, the probe's own log lines, and partial results on failure or interrupt.
  - **Names:** method names, update kinds and object keys are stored literally only when they are in the adapter's per-provider vocabulary (`PROBE_NAMES`, shipped in code: for example `session/update`, `tool_call_update`, `rawInput`, `query`, `x.ai/tool`). Any other name becomes `?`, and the run counts the unknown names per path. `legatus probe --show-unknown` prints those names only when both stdout and stderr are a terminal. With either one redirected it refuses with exit code 4 and prints nothing. It never writes the names to a file or a log.
  - **Data-keyed maps:** maps keyed by data (environment maps, header maps, per-file maps) are listed in `PROBE_NAMES` as wildcard maps, and their keys become `*`.
  - **Lists:** list positions become `[]`. All elements merge into one entry with the sorted set of their types, for example `list<int|str>`.
  - **Values:** never stored. Only the type is kept: `str`, `int`, `float` (any JSON number with a fraction or an exponent), `bool`, `null`, `list` or `dict`. A key present with `null` is `null`; an absent key is simply absent.
  - **Markers:** a string that equals or contains a marker records only `marker: <label>` at that path.
  - **Errors:** stored as the JSON-RPC numeric code and a fixed class (`timeout`, `rpc_error`, `transport` or `refused`), never message text.
  - **Child output:** the child's stdout and stderr are never written to disk. The probe's log lines carry only step names and outcomes.
  - **Order:** paths are sorted, and type sets are sorted, so the same shapes always give byte-identical files.
- **Runs and baseline.**
  - Each run is saved as `probes/<provider>/runs/<run-id>.json`, with its version, `complete`, step outcomes and SHA-256 digest. The `run-id` is the UTC time plus 8 random hex digits.
  - Retention keeps the last 10 runs, plus any run named in an open canary record (§23.4).
  - `--accept <run-id>` takes an explicit run; there is no default, so a later run of the same version can never displace the reviewed one. It refuses a run that is not `complete`, whose version is not the installed one, or whose digest no longer matches. When a canary record is open, it also refuses any run other than the canary's. A run interrupted by Ctrl+C or a crash is saved with `complete: false`, or not at all, so it can never become a snapshot or authorize a rollout.
- **Diff and exit codes.** The probe compares a complete run with the baseline: added, removed and retyped paths, moved markers, changed unknown-name counts, and changed step outcomes. Each change is classed as:
  - `breaking`: it touches a path in the adapter's declared `READ_PATHS` for that provider, moves a marker, or turns an `ok` step into anything else;
  - `additive`: everything else, for example a new optional field the adapter does not read.
  The exit code is `0` for complete with no change, `1` for changes (with the class), `2` for no baseline (first run: every path is listed as added, and `--accept` bootstraps it), and `3` for an incomplete run.

### 23.4 Upgrading: canary, then roll

- Each host names one `canary_session` per provider in `host.json`: a real, low-risk session on that host, chosen in the runbook.
  i. The watch (§23.5) or the operator sees a new version. Install it next to the current one; nothing is removed.
  ii. Run the probe against the new binary. A `breaking` change stops here: hosts stay on the previous version until an adapter fix ships through the normal review tiers. An `additive` change may continue without a patch, with the gate reviewer's one-line note recorded in `--accept`. This matches §23.6: unknown fields are ignored. The reviewed run's id and digest go into the canary record, `canary/<provider>.json`, together with the version and start time.
  iii. Point only the canary session at the new binary (a per-session `command` override), restarted with the §16.3 drain.
  iv. The canary passes after 3 real turns completed with no `failed` turn, no `incompatible` phase (§23.6) and no adapter exception in its log, within 24 hours. A failure, or no 3 turns within 24 hours, rolls the canary back. Rolling back means pointing its `command` at the previous binary and restarting with the drain. The operator then reports in the task chat.
  v. On a pass, roll every session with the drain, then run `legatus probe --accept <canary run-id>`, which closes the canary record. A rollback also closes it, without accepting. The previous binary stays installed until the next successful roll.

### 23.5 Daily watch

- **Scheduling.** `legatus watch` runs once a day from the host scheduler: launchd, a systemd timer or Task Scheduler. It takes an exclusive lock on `watch.lock`. A second overlapping run exits 0 with a local log line.
- **Latest version.** Per provider, `latest_cmd`, an argv run without a shell and parsed like §23.1, prints the latest available version.
- **Two event kinds,** which can both be open:
  - `update_available`: latest differs from installed;
  - `unaccepted_install`: installed differs from accepted.
- **Occurrences, not one mutable record.**
  - There is at most one open condition per (host, provider, kind). Each time a condition opens or changes version (B then C then B is three changes), the watch appends a new **occurrence** to `watch-state.json`.
  - An occurrence records the sender (`watch_handle`), recipient (`watch_to`), body text and a `client_msg_id`, which is a random UUID4 generated once and persisted before any send. IDs are never derived from a counter, so a pruned history can never regenerate an old one.
  - Occurrences are never overwritten. A pending B stays pending when C appears.
  - Only `sent` occurrences of closed conditions are pruned, 30 days after closing. A pending occurrence is never pruned.
  - The same state on later runs adds nothing.
- **Exactly one visible DM.**
  i. The occurrence is written with fsync, then the file is renamed into place, before the send.
  ii. Pending occurrences are sent oldest first, each with its own stored sender, recipient, body and `client_msg_id`, and each is marked `sent` on success.
  iii. Every later run retries each pending occurrence unchanged. The server returns the existing message for a repeated `client_msg_id` from the same sender (`duplicate: true`, `messaging.py`, checked for direct messages and group chats). So a crash after the board accepted a DM, but before the host recorded it, still gives one visible DM, and a backlog of B then C delivers both, once each.
- **A failed `latest_cmd`** changes no event and sends nothing. Pending events stay eligible for the next run, and the failure is logged locally.

### 23.6 Refuse, don't guess

- An incompatible provider puts the session in phase `incompatible` with a stable `last_error` and a `doctor` FAIL. It does **not** enter the retry loop.
  - The session stays stopped until the provider's fingerprint changes, or until the operator runs `legatus restart <session>`, which authorizes exactly one fresh handshake.
  - **Fingerprint:** the resolved `command[0]`, plus every later `command` argument that names an existing file (for example `cli.js` in `node cli.js`). For each one it uses the path, size, modification time and SHA-256, together with the `version_cmd` output. Replacing only the script changes it.
  - Legatus rechecks the fingerprint every 10 minutes. An unchanged fingerprint makes no restart attempt.
  - Today an ACP protocol mismatch raises `TransportError("unsupported_protocol")`, which retries. This changes to `incompatible`.
- **ACP:** an `initialize` reply with a `protocolVersion` other than 1 gives `unsupported_protocol:<N>`, with the `doctor` text "provider speaks ACP protocol N; Legatus supports 1".
- **Codex:** the adapter requires these fields:
  - `thread.id` (str) in the `thread/start` and `thread/resume` replies;
  - `turn.id` (str) in the `turn/start` reply;
  - `data` (list) in the `model/list` reply.
  A missing or mistyped field gives `codex_field:<path>`. A missing `userAgent` only makes the version `unknown`.
- **SDK (§22):** the adapter declares `SDK_SUPPORTED_MAJOR` in code. A different installed major version gives `sdk_major:<N>` whether or not a version is accepted.
- **Everything else:** unknown fields are ignored, and missing optional fields fall back to generic labels (§17.9). Nothing is ever leaked.

### 23.7 Tests

- **Version source and parsing:**
  - the `agentInfo`, `userAgent` and package sources;
  - `version_cmd` with a banner, a prerelease, build metadata, empty output, a non-zero exit and a timeout;
  - `node cli.js` without `version_cmd` gives `unknown` and a `doctor` WARN.
- **`status` and `doctor`:** the `VERSION` column, and a WARN on a mismatch, on no accepted version and on `unknown`.
- **Probe redaction:** a distinctive sentinel placed in a key, a value, a method name and an error message, on a successful run and on an interrupted run, appears in no probe-owned output: run files, snapshots, the pointer, diffs, log lines, the probe command's own stdout and stderr, and leftover directories. The provider's own thread history is outside this check (§23.3). `--show-unknown` with stdout or stderr redirected exits 4, and the sentinel appears in neither capture.
- **Probe markers:** moving `M_QUERY` to another field gives a `breaking` diff.
- **Probe shapes:** canonical shapes for an int versus a float, a mixed list, missing versus null, and key order. The same input twice gives byte-identical files.
- **Probe completeness:**
  - an `unsupported` step from capabilities versus a `failed` or `timeout` required step;
  - an incomplete run exits 3;
  - `--accept` refuses an incomplete run or a version mismatch;
  - an interrupted repeat run leaves the pointer and its snapshot unchanged;
  - acceptance interrupted between the snapshot write and the pointer rename leaves readers on the whole old pair;
  - a later complete run of the same version cannot be accepted while the canary record names another run;
  - a first run exits 2 and bootstraps with `--accept`.
- **Watch:**
  - one DM per event opening or version change, B then C then B, and no DM on an unchanged state;
  - a crash between the send and the `sent` record, then a retry with the same `client_msg_id`, gives one message on a test server;
  - two overlapping runs give one DM;
  - a failing `latest_cmd` sends nothing and keeps a pending occurrence eligible;
  - board offline with B, then C, then delivery restored: B and C each appear once, in order;
  - B closes, is pruned after 30 days and reopens: one new DM with a new id.
- **Canary,** with a simulated clock: a pass after 3 clean turns; a failed turn rolls back; no 3 turns within 24 hours rolls back. Both rollbacks close the record without accepting.
- **Refusal:** ACP protocol 2, each missing Codex field, and an SDK major mismatch each end in `incompatible` with the stable `last_error`. There are zero restart attempts over a simulated hour, and a changed fingerprint clears the refusal. Replacing only the script of `node cli.js` clears it, and so does one `legatus restart`. An unchanged incompatible provider makes no automatic restart attempts.
