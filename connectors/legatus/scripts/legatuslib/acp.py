"""One ACP v1 session. The host persists its id and supplies each new turn."""

import asyncio
from collections import Counter
from pathlib import Path
import time

from .events import DEFAULT_SHOW_PROGRAM_NAMES, ThoughtHeadline, normalize
from .jsonrpc import Connection, RpcError, TransportError
from .policy import permission_choice


STOP_REASONS = {'end_turn', 'max_tokens', 'max_turn_requests', 'refusal', 'cancelled'}
KNOWN_UPDATES = {'notice', 'agent_thought_chunk', 'agent_message_chunk', 'tool_call', 'tool_call_update', 'plan', 'usage_update'}


class AcpSession:
  CANCEL_GRACE = 10
  TERMINATE_GRACE = 5

  def __init__(self, workspace, on_event, policy='read_only', control_timeout=30, prepare_prompt=None,
               hide_tag=None, env=None, show_program_names=DEFAULT_SHOW_PROGRAM_NAMES, work_steps=None):
    self.workspace = Path(workspace).resolve()
    self.prepare_prompt = prepare_prompt
    self.hide_tag = hide_tag
    self.show_program_names = show_program_names
    self.work_steps = work_steps
    self._thought = ThoughtHeadline()
    self.env = env
    self.on_event = on_event
    if policy not in ('read_only', 'deny_all', 'allow_all'):
      raise ValueError('unknown permission policy')
    self.policy = policy
    self.control_timeout = control_timeout
    self.connection = None
    self.session_id = None
    self.capabilities = {}
    self.auth_methods = []
    self.models = {}
    self.modes = {}
    self.unknown_updates = Counter()
    self.last_update = None
    self._chunks = None
    self._usage = {}
    self._launch = None
    self._failures = 0
    self._active = False
    self._turn_done = None
    self._local_stop = None

  async def open(self, argv, *, log_path, profile_dir=None, resume_id=None):
    if self.connection is not None:
      raise RuntimeError('session already open')
    if not isinstance(argv, (list, tuple)) or not argv or not all(isinstance(arg, str) for arg in argv):
      raise ValueError('command must be a nonempty argv')
    command = list(argv)
    if profile_dir is not None:
      command += ['--gemini-dir', str(Path(profile_dir).expanduser())]
    self._launch = (command, log_path)
    try:
      return await self._connect(resume_id)
    except BaseException:
      self._launch = None
      raise

  async def _connect(self, resume_id):
    if self._launch is None:
      raise TransportError('session_closed')
    command, log_path = self._launch
    self.connection = await Connection.open(command, self.workspace, log_path, self._notification, self._request,
                                            env=self.env)
    try:
      init = await self._control('initialize', {
        'protocolVersion': 1, 'clientCapabilities': {
          'fs': {'readTextFile': False, 'writeTextFile': False}, 'terminal': False, 'session': {'notices': {}}}})
      if init.get('protocolVersion') != 1:
        raise TransportError('unsupported_protocol')
      self.capabilities = init.get('agentCapabilities') or {}
      self.auth_methods = init.get('authMethods') or []
      params = {'cwd': str(self.workspace), 'mcpServers': []}
      resumed = resume_id is not None and self.capabilities.get('loadSession') is True
      if resumed:
        info = await self._control('session/load', dict(params, sessionId=resume_id))
        self.session_id = resume_id
      else:
        info = await self._control('session/new', params)
        self.session_id = info['sessionId']
      if not isinstance(self.session_id, str) or not self.session_id:
        raise TransportError('protocol_error')
      self.models = info.get('models') or {}
      self.modes = info.get('modes') or {}
      self.on_event({'kind': 'session.opened', 'resumed': resumed})
      return self.session_id
    except BaseException:
      await self._disconnect()
      raise

  async def _control(self, method, params):
    return await self.connection.request(method, params, timeout=self.control_timeout)

  @property
  def can_set_model(self):
    return bool(self.models.get('availableModels'))

  async def set_model(self, model_id):
    if not self.can_set_model:
      raise TransportError('unsupported')
    if self._chunks is not None:
      raise RuntimeError('model switching requires an idle session')
    connection = self.connection
    await self._control('session/set_model', {'sessionId': self.session_id, 'modelId': model_id})
    if self.connection is not connection or connection.closed:
      raise TransportError('model_connection_changed')
    self.models['currentModelId'] = model_id

  def _request(self, method, params):
    if method != 'session/request_permission':
      raise RpcError(-32601)
    if not self._active or params.get('sessionId') != self.session_id:
      return {'outcome': {'outcome': 'cancelled'}}
    call = params.get('toolCall', {})
    reply, granted = permission_choice(call, params.get('options'), self.policy)
    kind = call.get('kind') if isinstance(call, dict) else None
    ident = call.get('toolCallId') if isinstance(call, dict) else None
    if isinstance(ident, str) and ident:
      self.on_event({'kind': 'approval.decided', 'id': ident, 'tool': kind,
                     'denied': not granted, 'policy': self.policy})
    return reply

  def _notification(self, method, params):
    if method != 'session/update' or not self.session_id or params.get('sessionId') != self.session_id:
      return
    update = params.get('update')
    if not isinstance(update, dict):
      return
    kind = update.get('sessionUpdate')
    if not isinstance(kind, str):
      return
    if kind not in KNOWN_UPDATES:
      self.unknown_updates[kind] += 1
      return
    if not self._active:
      return  # History replayed during session/load belongs to an earlier turn.
    self.last_update = time.monotonic()
    for event in normalize(update, self.workspace, hide_tag=self.hide_tag, thought=self._thought,
                           show_program_names=self.show_program_names,
                           steps=self.work_steps() if self.work_steps else None):
      if event['kind'] == 'message.delta':
        self._chunks.append(event['text'])
      if event['kind'] == 'usage':
        self._usage = event['usage']
      self.on_event(event)

  def _finish(self, reason):
    if reason == 'refusal':
      reply = 'The agent declined this request.'
    elif reason == 'cancelled' and self._local_stop.is_set():
      reply = 'Stopped on request.'
    else:
      reply = ''.join(self._chunks)
    self.on_event({'kind': 'message.final', 'text': reply})
    self.on_event({'kind': 'turn.finished', 'stop_reason': reason, 'usage': self._usage})

  async def prompt(self, text):
    if self._launch is None or self._turn_done is not None:
      raise RuntimeError('prompt requires an open idle session')
    done = self._turn_done = asyncio.Event()
    self._chunks = []
    self._thought = ThoughtHeadline()
    self._usage = {}
    stop = self._local_stop = asyncio.Event()
    try:
      self.on_event({'kind': 'turn.started'})
      # Recover before a *new* turn. A prompt that may have run is never replayed.
      if self.connection is None or self.connection.closed:
        resume = self.session_id
        await self._disconnect()
        delay = min(30, 2 ** min(self._failures, 5))
        try:
          await asyncio.wait_for(stop.wait(), delay)
        except asyncio.TimeoutError:
          if not stop.is_set():
            self._failures += 1
            await self._connect(resume)
      # A stop during backoff or the replacement handshake belongs to this
      # turn. Check immediately before dispatching any user text.
      if stop.is_set():
        return self._stopped()
      self._active = True
      self.last_update = time.monotonic()
      if self.prepare_prompt is not None:
        text = self.prepare_prompt(text)
      result = await self.connection.request('session/prompt', {
        'sessionId': self.session_id, 'prompt': [{'type': 'text', 'text': text}]}, timeout=None)
      reason = result.get('stopReason') if isinstance(result, dict) else None
      if reason not in STOP_REASONS:
        raise TransportError('protocol_error')
      self._finish(reason)
      self._failures = 0
      return result
    except (RpcError, TransportError, OSError, asyncio.TimeoutError) as exc:
      if stop.is_set():
        return self._stopped()
      self.on_event({'kind': 'error', 'error_kind': getattr(exc, 'kind', 'rpc_error')})
      raise
    except asyncio.CancelledError:
      # A locally abandoned request cannot safely share the next turn's stream.
      await self._disconnect()
      raise
    finally:
      self._active = False
      self._chunks = None
      self._turn_done = self._local_stop = None
      done.set()

  def _stopped(self):
    self._finish('cancelled')
    return {'stopReason': 'cancelled'}

  async def cancel(self):
    done = self._turn_done
    if done is None:
      return
    conn = self.connection if self._active else None
    stop = self._local_stop
    stop.set()

    async def notify_and_wait():
      if conn is not None and self._turn_done is done:
        try:
          await conn.notify('session/cancel', {'sessionId': self.session_id})
        except Exception:
          # A failed notification is not evidence that the turn has stopped.
          # Keep its deadline and treat a subsequent disconnect as cancellation.
          stop.set()
      await done.wait()

    # One grace period covers both pipe backpressure and the turn's response.
    graceful = asyncio.create_task(notify_and_wait())
    try:
      finished, _ = await asyncio.wait((graceful,), timeout=self.CANCEL_GRACE)
      if finished:
        await graceful
      elif self._turn_done is done:
        stop.set()
        if self.connection is not None:
          await self.connection.terminate(self.TERMINATE_GRACE)
        await done.wait()
    finally:
      graceful.cancel()
      await asyncio.gather(graceful, return_exceptions=True)

  @property
  def stalled(self):
    return self._active and time.monotonic() - self.last_update >= 600

  async def _disconnect(self):
    if self.connection is not None:
      await self.connection.close()
    self.connection = None

  async def close(self):
    self._launch = None
    await self._disconnect()
    self.session_id = None
