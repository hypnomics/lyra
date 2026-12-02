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
