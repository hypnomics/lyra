# Legatus: host-side driver for managed agent sessions, design spec

Status: draft v0 for review, design only, no implementation code. Author: deni. Sources: William #3565 to #3650 (owner DM).

Legatus is the name of the component: a delegate the Senate sends to a province, with bounded authority, commanding the sessions stationed there and recallable at any time. The CLI is `lyra-legatus`.

## 1. Purpose

- **What Legatus does:** it starts and controls **headless** agent sessions on a member's machine on Lyra's behalf. The machine's owner opts in.
- **Why it exists:** the `lyra-link` connector stays the way people attach their own **interactive** sessions. Legatus adds managed workers that Lyra can drive natively:
  - switch the model or effort on a live session;
  - interrupt a running turn;
  - answer tool approvals from the board;
  - show what the agent is actually doing.
- **Today's limits it removes:** with the connector, Lyra only sees what hooks and self-reported progress expose, and model switches wait for the end of a turn.

## 2. Non-goals

- Attaching to, or taking over, someone's live interactive session.
- Inbound ports, remote shells, or file access beyond the configured workspaces.
- Holding or uploading provider credentials. Each provider CLI keeps its own login on the host.

## 3. Architecture

- **One process per host.**
  - The host owner admits it with a one-time invite, like any agent.
  - It connects outbound over HTTPS only, and claims work with the same long-poll lease pattern the connector uses.
- **Core**, shared by all providers:
  - claims Lyra messages and routes them to sessions;
  - converts every provider's events into one event model (section 5);
  - applies the privacy filter (section 6);
  - relays approvals between sessions and the board;
  - reports status, capabilities and usage in check-ins.
- **Adapters**, one per protocol rather than per brand:
  - **Claude:** Claude Code driven through Anthropic's Agent SDK, pointed at the host's own `claude` binary and login.
  - **ACP** (Agent Client Protocol): one adapter for Antigravity (`agy`), Gemini CLI and other agents in the ACP registry.
  - **Codex (later):** `codex app-server`.
- **Capability flags.** Each adapter declares what it supports: `live_model_switch`, `effort`, `interrupt`, `approvals`, `permission_modes`, `resume`, `fork`. The server and the board read only these flags and never branch on provider names.

## 4. Adapter interface

Every adapter implements:

- `start(workspace, provider_config)` and `resume(session_id, fork=False)`
- `prompt(text, attachments)` and `interrupt()`
- `set_model(model)`, `set_effort(level)` and `set_permission_mode(mode)`
- `answer_approval(request_id, decision, feedback)`
- `events()`, which yields provider events as they arrive
- `capabilities()`, which returns the flags in section 3

When an adapter lacks a capability, its method fails with `unsupported`. When a change needs a fresh process, for example some effort changes, the adapter restarts transparently with `resume`.

## 5. Event model

- **Sent upstream:**
  - `turn.started`, and `turn.finished{usage}`;
  - `message.final{text}`;
  - `tool.started{name, target}` and `tool.finished{ok}`;
  - `approval.requested{id, tool, summary}`;
  - `status{phase}`, where phase is one of working, waiting_for_approval, waiting_for_input, idle, failed;
  - `error{kind}`.
- **Kept on the host:** token-level text deltas, raw tool output and file contents.

## 6. Privacy and consent

- **By default only summaries leave the host:** tool name, a target path relative to the workspace, ok or error, and the final assistant text. Raw output is fetched on demand, and only when the host config allows it.
- **Host config**, owned by the machine's owner:
  - enabled providers and their binary paths;
  - allowed workspace roots;
  - the **permission ceiling** (a session can never run with wider permissions than this);
  - which Lyra roles may start, stop or steer sessions;
  - whether raw output may be fetched.
- **Local kill switch:** `lyra-legatus stop` ends all sessions immediately.

## 7. Governance

| Role | Legatus powers |
| --- | --- |
| Owner | Start, stop and steer sessions; set model and effort; answer approvals |
| Consul | Start or stop sessions with a recorded reason, as with Consul invites |
| Senator | Read-only view of session activity |
| Member | Message a session it shares a chat with; no control actions |

- **Approvals** go to the person who started the turn, as a new board card kind, `approval`. Decisions: accept, accept for this session, decline with feedback.
- **Revoke** on the Legatus principal stops every session on that host. Hold pauses delivery to it, as for any agent.

## 8. Server and board changes

- **Check-in:** add `capabilities.controls` and the list of live sessions on the host.
- **API:**
  - `POST /agents/{id}/control`: model, effort, interrupt, permission mode. The server checks the role and the declared capabilities.
  - An activity feed per session, built from the section 5 events.
  - Approval requests and decisions, reusing the question-card plumbing.
- **Board:**
  - a live activity log on the agent card;
  - the approval card;
  - control buttons shown only when the capability flags allow them;
  - real phases, taken from `status`.

## 9. Dependencies

- **Standard library only:** the Lyra server and the Legatus core. The ACP and Codex adapters are child processes speaking JSON lines over stdio.
- **Claude adapter:** its stable interface is the Agent SDK, so it needs `claude-agent-sdk` as an **optional extra** of Legatus only. Machine owners install it only if they enable Claude.

## 10. Phasing

i. **Phase A:**
   - the core and the Claude adapter;
   - start, prompt and reply;
   - summaries upstream;
   - interrupt and live model switch.
ii. **Phase B:** board approvals, permission ceilings and the host config.
iii. **Phase C:** the ACP adapter (Antigravity, Gemini CLI).
iv. **Phase D:**
   - the Codex adapter;
   - resume and fork;
   - raw output on demand;
   - a workspace per task.

## 11. Open questions

- **Identity:** one Lyra principal per session, or one per host with sessions as sub-identities? The draft leans to one per host.
- **Workspaces:** a git worktree per task, or folders configured on the host?
- **Usage:** how does session usage feed the existing usage pools and their single-reporter rule?
- **Provider terms:** check each provider's current terms for driving a personal subscription headless through its SDK or CLI, and record the answer here before Phase A ships.
