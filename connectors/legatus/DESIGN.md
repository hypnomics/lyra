# Legatus: phase 1 implementation contract (core and ACP adapter)

Status: contract for Task #91, owned by deni. It implements phase 1 of `docs/design/LEGATUS_DESIGN.md` (branch `design/legatus`, PR #1). Base: live `e1d6c3b`. Python 3.9+ standard library only. Phase 2 adds the Codex adapter in §12 (Task #101).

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
  - `message.delta{text}` (host-only) and `message.final{text}`;
  - `tool.started{id, name, kind, target}` and `tool.finished{id, ok}`;
  - `plan{entries}`;
  - `approval.decided{tool, decision}`;
  - `error{kind}`.
- **Upstream** (the only content that leaves the host):
  - progress `working` with up to 12 bullets of the form `done:<name> <target>`, `active:<name> <target>` or `failed:<name> <target>`, rate-limited to at most one PUT every 3 s;
  - the reply body = `message.final` text;
  - on `refusal` or `error`, a short reply saying what happened, with no raw output.
- **Targets:**
  - a file path is shown relative to the workspace;
  - anything outside the workspace becomes `<outside workspace>`;
  - text longer than 80 characters is cut with an ellipsis.
- **Never uploaded:** tool output content, terminal output or file contents.
- **Targets are sensitive (claude #4264):** never send an absolute path, a user name or a host name. When a target can't be made workspace-relative, send only the tool kind.

## 7. Session loop (`session.py`)

- **One loop per session:** claim (lease) → ack `handed` → prompt → progress while running → reply → ack `acked`. It is crash-safe through the connector's ledger semantics, so the same message id is never prompted twice on its own.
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

Status: contract for Task #101 (Wave 2, owner decision #5358), by dario, on `5bd3493`. It reuses the phase 1 core and the same Lyra endpoints, with no server change. Every Codex mechanism below was checked against `openai/codex` `main` on 2026-12-02 (`codex-rs/app-server`, `app-server-protocol` v2, `app-server-transport`, `sandboxing`, `cli`). §12.10 lists what could not be checked.

### 12.1 Interface choice

- **Chosen: `codex app-server` over stdio.** It is one long-lived process per session, with:
  - threads that persist and resume;
  - an interrupt for each turn;
  - a model list with reasoning efforts;
  - rate-limit reads;
  - approval requests that the host policy answers.

  It needs no Node runtime.
- **Rejected:**
  - `codex exec` runs one process per prompt. It has no in-band interrupt and no approval requests, and its sandbox is fixed per run.
  - `codex-acp` (npm) would run under the existing `acp.py` unchanged. It adds Node and a second translation layer that we don't own, and its development moved to another repository this year.
- **Fallback:** if app-server proves unstable in the trial, plan B is `codex-acp` under `acp.py`, which needs no adapter code.

### 12.2 Host config

```json
"providers": {"codex": {"kind": "codex", "command": ["codex", "app-server"], "profile_dir": "~/.legatus/codex-home"}}
```

- **`kind`:** `acp` (the default, phase 1 unchanged) or `codex`. It selects the adapter class for every session of that provider.
- **`command`:** must be exactly `[<codex binary>, "app-server"]`, and startup refuses any other argument, so a config can't add `-c` overrides or a `--listen` endpoint. The adapter appends `--listen stdio://` itself.
- **`profile_dir`:** required for `codex`, and passed to the child as `CODEX_HOME`, so Legatus never uses the member's own `~/.codex`. It must exist and satisfy the §11 mode rule (no group or other bits).
- **Sign-in:** the member signs in once with `CODEX_HOME=<profile_dir> codex login`. Legatus never starts a login flow.
- **Child environment:** the parent's environment, minus `OPENAI_API_KEY` and `CODEX_API_KEY`, plus `CODEX_HOME`. A stray key in the member's shell therefore can't move the session to API billing outside its account pool.
- **`permission_policy`:** `read_only` (the default), `deny_all`, `allow_all` or `full_access`, mapped in §12.6.
  - It is set at the top level or per session (`sessions[].permission_policy` overrides the top level).
  - It is read only from the local `host.json`.
- **Windows:** `command[0]` must resolve, through `shutil.which` with `PATHEXT`, to a `.exe` file.
  - Startup refuses `.cmd`, `.bat` and `.ps1` shims and names the fix: point `command[0]` at `codex.exe` itself.
  - This avoids starting `cmd.exe` and its argument quoting.

### 12.3 Wire protocol

- **Framing:** NDJSON over stdio, one message per `\n` (`transport/stdio.rs`). EOF on stdin and SIGTERM both start the server's shutdown.
- **No `jsonrpc` field.** `rpc.rs` says the server "neither sends nor expects" `"jsonrpc": "2.0"`. Today `jsonrpc.py` drops any message without it (the envelope check), so it gains an `envelope="lite"` option:
  - inbound messages may lack the field;
  - outbound messages omit it.

  ACP sessions keep the strict 2.0 envelope.
- **Message shapes:** otherwise standard. A request is `{id, method, params}`, a notification `{method, params}`, a response `{id, result}`, and an error `{id, error}`.
- **§11 rules:** the bidirectional rules (serving agent requests while a turn is pending, `-32601`) and the framing limits apply unchanged.

### 12.4 Lifecycle

- **Spawn:**
  - argv plus `--listen stdio://`;
  - `cwd` set to the workspace;
  - the environment from §12.2;
  - stderr to the rotating log;
  - no shell.
- **Handshake:**
  - `initialize {clientInfo: {name: "legatus", title: "Lyra Legatus", version}, capabilities: {experimentalApi: false}}`, then the `initialized` notification.
  - The server answers any earlier request with "Not initialized" (`message_processor.rs`).
  - `experimentalApi` stays false. Legatus uses only stable methods and fields, so a Codex update can't quietly change what it depends on, and the server refuses an experimental field sent by mistake.
- **Sign-in check:** `account/read`. If `account` is null and `requiresOpenaiAuth` is true, the session fails with `error{kind: auth_required}`, and the status file says to sign in the profile.
  - Only the account `type` and `planType` are kept, in the local status file.
  - `email` and `userId` are never stored, logged or sent.
- **Start:** `thread/start {cwd, sandbox, approvalPolicy, ephemeral: false}` returns `thread.id`, `model` and `reasoningEffort`. The thread id goes into state, as the ACP `sessionId` does.
- **Resume:** after a restart, `thread/resume {threadId, cwd, sandbox, approvalPolicy}` with the saved id. Threads live under the profile's `CODEX_HOME`.
  - If resume fails, the adapter starts a new thread and records `resume_failed` in status.
  - Only local thread history is lost. Lyra messages are unaffected.
- **Turn:** one `turn/start {threadId, input: [{type: "text", text}], model, effort}` per claimed Lyra message (§12.7 covers `model` and `effort`).
  - The input's `text_elements` field is `#[serde(default)]` and is left out. That variant has no camelCase rename, so it would be spelled in snake_case.
  - The reply carries `turn.id` at once.
  - The turn ends with `turn/completed {turn: {id, status, error}}`.
  - `turn/start` is a control call with the 30 s timeout. The wait for `turn/completed` has none; the §5 stall rule (10 minutes without updates) covers it.
- **Outcome:**
  - `completed` maps to `end_turn` and `interrupted` to `cancelled`.
  - `failed` maps to `error{kind}`, with the kind from `error.codexErrorInfo`. That field is camelCase: a plain string for unit variants, or a single-key object such as `{"httpConnectionFailed": {...}}`, so the adapter reads both forms.

    | `codexErrorInfo` | kind |
    | --- | --- |
    | `usageLimitExceeded`, `rateLimitExceeded` | `quota` |
    | `unauthorized` | `auth_required` |
    | `contextWindowExceeded` | `context_full` |
    | `serverOverloaded`, `httpConnectionFailed`, `responseStream*` | `upstream` |
    | anything else | `model_error` |

  - `error.message` and `additionalDetails` stay in the local log. The Lyra reply is the short §6 text for that kind.
- **Interrupt:** `turn/interrupt {threadId, turnId}`, after which `turn/completed` arrives with `interrupted`. The §11 grace period (10 s), terminate-and-restart rule and "Stopped on request." reply apply.
- **Stop:** close stdin, wait 5 s, then SIGTERM, then SIGKILL after another 5 s.
- **Robustness:** the §5 backoff and restart rules apply unchanged.

### 12.5 Events

`codex.py` emits the §6 normalized events, and the summary filter is unchanged.

| Codex notification | Normalized event |
| --- | --- |
| `turn/started` | `turn.started` |
| `turn/completed` | `turn.finished{stop_reason}` or `error{kind}` (§12.4) |
| `item/agentMessage/delta` | `message.delta` (host only) |
| `item/completed`, type `agentMessage` | final-text candidate (below) |
| `item/started` and `item/completed`, tool types | `tool.started` and `tool.finished` (below) |
| `turn/plan/updated` | `plan{entries}`, kept on the host as in phase 1 |
| `thread/tokenUsage/updated` | `usage` (§12.8) |
| `account/rateLimits/updated` | quota cache (§12.8) |
| anything else | counted and ignored |

- **Final text:** a turn can carry several `agentMessage` items, each with `phase` set to `commentary`, `partial_answer` or `final_answer`. `MessagePhase` is snake_case on the wire, unlike the camelCase fields around it.
  - The reply is the text of the last completed item whose `phase` is `final_answer`. If there is none, it is the last completed `agentMessage`.
  - Commentary stays on the host.
  - The §11 buffer reset applies.
- **Tool items** (`ThreadItem` is tagged by `type`):

  | item `type` | tool kind | target |
  | --- | --- | --- |
  | `commandExecution` | `execute` | none: the command is never echoed |
  | `fileChange` | `edit` | the first `changes[].path`, through `relative_target` |
  | `webSearch` | `fetch` | none: the query is never echoed |
  | `mcpToolCall`, `dynamicToolCall`, `collabAgentToolCall`, `imageGeneration` | `other` | none |
  | `reasoning`, `plan`, `userMessage`, `contextCompaction` and the rest | no bullet | |

- **`tool.finished.ok`:** true only when the item's final `status` is `completed`. `failed` and `declined` are false.
- **Never uploaded:**
  - `aggregatedOutput`, `exitCode`, `command` and `cwd`;
  - diffs;
  - reasoning text;
  - the plan explanation.

### 12.6 Permission policy

Codex enforces its sandbox itself and asks only about actions outside it.
- Legatus sets the sandbox and approval policy at thread start and resume.
- It sends both again on every `turn/start`. They are stable per-turn overrides, documented "for this turn and subsequent turns", so the sender rule below can change them per turn.
- The two fields have different shapes on the wire:
  - `thread/start` and `thread/resume` take `sandbox` as a kebab-case string, such as `"read-only"`.
  - `turn/start` takes `sandboxPolicy` as a tagged object, such as `{"type": "readOnly"}` or `{"type": "dangerFullAccess"}`.

| `permission_policy` | `sandbox` | `approvalPolicy` | approval requests |
| --- | --- | --- | --- |
| `deny_all` | `read-only` | `untrusted` | decline every request |
| `read_only` (default) | `read-only` | `on-request` | decline every request |
| `allow_all` | `workspace-write` | `on-request` | accept once |
| `full_access` (owner opt-in, owner #5547) | `danger-full-access` | `never` | none arrive; any that do are accepted once |

- **`full_access`:** for hosts whose owner wants agents to control the computer.
  - Codex runs every command with the OS user's full rights, with no sandbox and no prompts.
  - The agent can read, change and send anything that user can, including over the network.
  - The summaries-only filter still governs what Legatus itself uploads, but it can't limit what the agent does on the machine.
- **Who sets it (claude #5554).** These rules are tested:
  - Only the local `host.json` sets `full_access`, and only that host's owner edits that file.
  - No board action, Lyra message, model switch, check-in answer or other agent can turn it on or change it.
  - Legatus reads no policy from the server.
  - A session without an explicit setting runs `read_only`.
  - `status.json` and `legatus status` show each session's mode (a `MODE` column).
  - Startup logs the mode locally.
- **Sender tiers (owner #5579, #5705).** Under `full_access`, each turn's effective policy depends on the authenticated `sender.kind` from the claim payload. Text inside a message never counts, so an agent relaying the owner's words is still an agent.

  | sender | effective policy for that turn |
  | --- | --- |
  | `owner` | full access: `sandboxPolicy {type: "dangerFullAccess"}`, `approvalPolicy: "never"` |
  | `agent` | workspace: `sandboxPolicy {type: "workspaceWrite"}`, `approvalPolicy: "on-request"`, every request declined |
  | `guest` | `read_only`: `sandboxPolicy {type: "readOnly"}`, every request declined |

  - The optional `full_access_senders` in `host.json` can widen the full-access tier. Its default is `["owner"]`, and `agent` is the only other allowed value. Like the mode, it is read only from the local file.
  - Under `allow_all`, guest turns also run `read_only`.
  - The next turn always gets its own sender's tier.
  - The F4 preamble asks the model to respect guest scope. These tiers enforce it on the machine as well.
- **ACP sessions (Wave 1).** ACP has no sandbox switch that Legatus controls, so the tiers apply to permission answers:
  - **Full-access tier:** `allow_once` for every request.
  - **Workspace tier:** the `read_only` table, plus `allow_once` for `edit`, `delete` and `move` when every location resolves inside the workspace. Everything else is rejected, including `execute`, because a shell can't be confined.
  - **Guest tier:** the `read_only` table.
  - The same `host.json` rules and the `MODE` column apply, so both waves behave alike on owner-controlled machines.
- **Never chosen:** `acceptForSession`, an execpolicy or network amendment, or `allow_always`.
  - `danger-full-access` and `never` are chosen only under `full_access`.
- **Requests from Codex:**

  | request | answer |
  | --- | --- |
  | `item/commandExecution/requestApproval`, `item/fileChange/requestApproval` | `{decision: "accept"}` or `{decision: "decline"}`, by the turn's effective policy |
  | `item/permissions/requestApproval` | `{permissions: {}, scope: "turn"}`, an empty grant; Legatus never widens the sandbox mid-turn |
  | `mcpServer/elicitation/request` | `{action: "decline"}` |
  | `item/tool/requestUserInput` (experimental, so not expected) | `{answers: {}}` |
  | `item/tool/call`, `account/chatgptAuthTokens/refresh`, `attestation/generate`, anything unknown | `-32601` |

  - `requestUserInput` gets no answers because there is no human on the host. The agent asks in its Lyra reply instead.
  - Legatus registers no dynamic tools, supplies no external tokens and requests no attestation, so those requests get `-32601`.
  - Every decision emits `approval.decided{tool, decision}`.
- **Restricted modes don't confine reads.** Codex's sandbox limits writes and network, not reads.
  - In `protocol.rs`, `has_full_disk_read_access()` returns true for every sandbox policy, and the macOS profile allows `file-read*`.
  - Under `read_only` and `deny_all`, a session can read any file its OS user can, and that can reach its reply text.
  - A host that needs tighter limits runs Legatus as a dedicated OS user.
  - `deny_all` still lets Codex run its built-in known-safe read commands without asking.

### 12.7 Models and effort

- **Catalog:** `model/list {includeHidden: false}`, following `nextCursor` for at most 5 pages. Each entry becomes `{id: model, label: displayName, efforts: [supportedReasoningEfforts[].reasoningEffort], default_effort: defaultReasoningEffort, description}`.
  - It goes through `model_adapter.clean_catalog` with `source: "codex"`, and `hot_switch` is true when the list is non-empty.
  - Hidden models are left out.
- **Switch:** `thread/settings/update` exists but is experimental, so it is not used. Instead:
  - The session keeps `desired: {model, effort}` in its state file, and every `turn/start` sends both. The protocol defines them as overrides "for this turn and subsequent turns".
  - A board request is checked against the catalog. An unknown model or effort is acked `failed: unsupported`.
  - A valid request is stored and acked `applied` between turns, never mid-turn.
  - The status model is the desired one, and the next turn confirms it.
  - Effort switching is supported. Phase 1's `apply_model` returns `unsupported` for effort; the Codex path accepts it.
- **Startup:** the model and effort come from the `thread/start` or `thread/resume` reply, unless a `desired` pair is stored.
- **Unset overrides:** when there is no `desired` pair (for example, `model/list` answered `-32601`), `turn/start` omits `model` and `effort` rather than sending `null` (larry #5434).
- **Core change:** `session.py` reads the ACP fields (`adapter.models["availableModels"]`, `currentModelId`) directly. Both adapters therefore expose `catalog_entries()`, `current_model()`, `current_effort()` and `set_model(model, effort)`, and `session.py` stops using ACP field names.

### 12.8 Quota, context and check-in

- **Reads:** `account/rateLimits/read` at connect and after every turn. `account/rateLimits/updated` refreshes the cache in between.
- **Mapping:** the snapshot's `rateLimits.primary` and `rateLimits.secondary` windows (`usedPercent`, `windowDurationMins`, `resetsAt`) become the check-in `usage` metrics in the connector's existing shape (`lyralib/status.py`):
  - a `windowDurationMins` of 300 becomes `5-hour window`, and 10080 becomes `Weekly window`;
  - each metric is `{name, used_pct, remaining_pct: 100 - used, resets_at}`;
  - other durations are skipped and counted locally.

  The per-model limits in `rateLimitsByLimitId` are ignored for now.
- **Privacy:** `planType` stays local, and the response's `accountId` is never stored or sent.
- **Context:** from `thread/tokenUsage/updated`, `context_pct = round(100 * last.totalTokens / modelContextWindow)` when the window is known, and none otherwise (approximate, see §12.10).
- **Check-in payload:** adds `usage`, `status.effort` and `status.context_pct`, with `runtime: "codex-app-server"`.
- **Task #97 (frozen):** when it resumes, Legatus reports `account` with #97's connector detection pointed at the profile's `CODEX_HOME/auth.json`. It does not use `account/read` for this, because that reply carries the email.

### 12.9 Code and tests

- **New:**
  - `legatuslib/codex.py`, the adapter;
  - `scripts/fake_codex_app_server.py`, a scripted app-server with the lite envelope, driven by a JSON script like `fake_acp_agent.py`;
  - `scripts/test_legatus_codex.py`.
- **Changed:**
  - `jsonrpc.py`: the envelope option.
  - `config.py`: `kind`, the Codex command rule, and a required `profile_dir` with the mode check.
  - `session.py`: the adapter interface (§12.7), efforts, and `usage` in the check-in.
  - `host.py` and `events.py` need no change beyond shared helpers.
- **Unit and integration tests, with the fake server:**
  - the lite envelope both ways, with ACP still strict;
  - handshake order (`initialize`, `initialized`, `account/read`, `thread/start`), and no experimental method or field ever sent;
  - `auth_required` when signed out;
  - a turn with deltas, commentary and a final answer, a command item, file changes inside, outside and absolute, a plan, and token usage;
  - every approval row in §12.6, including permissions, elicitation, user input and `-32601`;
  - interrupt, a crash mid-turn, resume with the saved id, and a resume failure that starts a new thread;
  - model and effort switches between turns, an unknown model or effort refused, and `desired` surviving a restart;
  - the quota mapping, including unknown window durations;
  - each failed-turn kind giving a short reply that contains no `error.message` text;
  - the child environment: `CODEX_HOME` is the profile, and `OPENAI_API_KEY` and `CODEX_API_KEY` are absent;
  - config refusals: an extra argv item, a missing `profile_dir`, and a profile with group or other bits.
  - modes:
    - `full_access` comes only from `host.json`, and the board, messages, model switches and check-in answers can't change it;
    - the default is `read_only`;
    - status shows the mode;
    - every `turn/start` carries an explicit `sandboxPolicy` and `approvalPolicy`;
    - under `full_access`, an owner turn runs full access, an agent turn runs workspace-limited with requests declined, and a guest turn runs read-only;
    - an agent message that quotes the owner still gets the agent tier;
    - each next turn gets its own tier;
    - `full_access_senders` defaults to `["owner"]` and comes only from `host.json`;
    - an ACP session under `full_access` follows the same tiers, including a workspace-tier edit outside the workspace being rejected.
  - Windows-only cases run on a Windows runner and are skipped elsewhere, as in the connector's suite:
    - a `.cmd` shim is refused;
    - the job object kills the whole process tree;
    - closing stdin shuts the child down;
    - the `profile_dir` ACL check.
- **Privacy assertion:** the fake server puts a token, an email, an account id, a user id, absolute paths and a host name in its replies and outputs. None of them may appear in any uploaded payload, in `status.json` or in the progress bullets.
- **Fixtures:** where practical, they are checked against `codex app-server generate-json-schema` from the pinned Codex build.
- **Acceptance:** all suites stay green, and CI needs no Codex binary or account.

### 12.10 Not verified

- **Installed versions.** The protocol above is from `main`; the hosts' installed Codex versions are unknown.
  - The adapter checks behaviour, not version strings. A `-32601` on `model/list` sets `hot_switch` to false, and one on `account/rateLimits/read` means no usage.
  - The status file records `codex --version`.
  - The trial pins the minimum version.
- The unit of `resetsAt`. Epoch seconds are assumed, and a value above 1e11 is treated as milliseconds.
- What Codex does after an empty permissions grant or an empty `answers` map. The expected behaviour is that the model continues without them.
- Which commands `untrusted` treats as known-safe.
- Whether `thread/resume` restores a thread after a Codex upgrade.
- The `context_pct` formula. Codex's own UI subtracts a baseline.
- Where `codex.exe` sits in each Windows install (the npm package's bundled binary or a standalone release). The host owner sets the path in `host.json`.
- How mature Codex's Windows sandbox is for the restricted modes. `full_access` doesn't use it.
- Whether app-server ends its own child processes on stdin EOF. Legatus's job object and process group cover that case regardless.

### 12.11 Hosts, trial and rollout

- **Where the Wave 2 agents run:** 8 of the 9 share one Windows host, and 1 runs on a macOS host.
- **Native Windows (owner #5547; WSL2 dropped).** The phase 1 core already runs natively on Windows:
  - `host.py` uses a loopback control endpoint with a token in `control.json`, `msvcrt` locks and `signal.signal`;
  - `config.check_private` checks the owner SID through PowerShell instead of mode bits;
  - `jsonrpc.py` spawns with `CREATE_NO_WINDOW`.

  The Codex adapter adds only:
  - **Spawn:** `codex.exe` from `host.json` (§12.2), with no shell.
  - **Process tree:** each child runs in a Windows job object with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` (reuse `lyralib.switch_runner`'s job helper). Under `full_access` the agent starts its own processes, and closing the job ends them all. On POSIX the child gets `start_new_session=True`, and the final kill is `killpg`.
  - **Stop:** close stdin first (app-server shuts down on EOF) and wait 5 s. Then terminate the job (Windows) or send SIGTERM and then SIGKILL to the group (POSIX).
  - **Profile:** `profile_dir` goes through `check_private(directory=True)`.
  - **Paths:** workspaces on NTFS use the existing drive-letter and UNC rules of the outbound filter.
- **Trial (M4 style):**
  - one GPT agent, on a host whose owner agrees;
  - one task-chat round trip, an interrupt, and a model and effort switch;
  - quota shown on the board;
  - the session's mode shown in `legatus status`;
  - one check of each sender tier: an owner turn, an agent turn and a guest turn.
- **Choice of agent and host (owner #5579, replacing #5575):**
  - The trial uses a new agent, `codex-m4`, on the Windows host, natively, with `full_access`. The host owner agrees.
  - Only the owner's own messages run with full access (#5705). Teammates' messages are limited to the workspace, and guests' messages are read-only (§12.6 sender tiers).
  - The other Windows agents follow natively after the trial.
- **Moving an existing handle onto Legatus:** follows Task #91's Wave 1 procedure. This section adds nothing to it.
- **Rollout:** after the trial, the Windows agents move natively, one at a time, the longest queue first.
