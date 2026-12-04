"""Bidirectional newline-delimited JSON-RPC 2.0 for an ACP child process."""

import asyncio
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import subprocess


MAX_LINE = 8 * 1024 * 1024
_LOG = logging.getLogger(__name__)


async def _frames(stream):
  pending = bytearray()
  skipping = False
  while True:
    chunk = await stream.read(65536)
    if not chunk:
      if pending:
        _LOG.warning('Dropped unterminated ACP frame')
      return
    pieces = chunk.split(b'\n')
    for index, piece in enumerate(pieces):
      complete = index < len(pieces) - 1
      if not skipping:
        if len(pending) + len(piece) > MAX_LINE:
          _LOG.warning('Dropped oversized ACP frame')
          pending.clear()
          skipping = True
        else:
          pending.extend(piece)
      if complete:
        if not skipping and pending.strip():
          yield bytes(pending)
        pending.clear()
        skipping = False


class RpcError(Exception):
  def __init__(self, code):
    self.code = code
    super().__init__('RPC error ' + str(code))


class TransportError(Exception):
  def __init__(self, kind):
    self.kind = kind
    super().__init__(kind)


class Connection:
  def __init__(self, process, log, on_notification, on_request):
    self.process = process
    self.on_notification = on_notification
    self.on_request = on_request
    self._pending = {}
    self._next_id = 1
    self._error = None
    self._reader = asyncio.create_task(self._read())
    self._stderr = asyncio.create_task(self._drain_stderr(log))

  @classmethod
  async def open(cls, argv, cwd, log_path, on_notification, on_request, *, env=None):
    if isinstance(argv, (str, bytes)) or not argv:
      raise ValueError('expected a nonempty command argument list')
    path = Path(log_path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    def private_opener(name, flags):
      return os.open(name, flags, 0o600)
    class PrivateLog(RotatingFileHandler):
      def _open(self):
        return open(self.baseFilename, self.mode, encoding='utf-8', opener=private_opener)
    log = PrivateLog(path, maxBytes=1024 * 1024, backupCount=2, encoding='utf-8')
    try:
      child = await asyncio.create_subprocess_exec(
        *argv, cwd=cwd, env=env, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE, limit=8 * 1024 * 1024,
        start_new_session=os.name != 'nt',
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except BaseException:
      log.close()
      raise
    return cls(child, log, on_notification, on_request)

  async def _drain_stderr(self, log):
    try:
      while True:
        data = await self.process.stderr.read(8192)
        if not data:
          break
        log.emit(logging.LogRecord('acp', logging.INFO, '', 0, data.decode('utf-8', 'replace').rstrip(), (), None))
    finally:
      log.close()

  async def _write(self, message):
    if self._error:
      raise TransportError(self._error)
    frame = json.dumps(dict(jsonrpc='2.0', **message), ensure_ascii=False, allow_nan=False)
    try:
      self.process.stdin.write(frame.encode('utf-8') + b'\n')
      await self.process.stdin.drain()
    except (BrokenPipeError, ConnectionResetError):
      raise TransportError('agent_exited') from None

  async def request(self, method, params, timeout=30):
    ident = self._next_id
    self._next_id += 1
    future = asyncio.get_running_loop().create_future()
    self._pending[ident] = future
    try:
      async def exchange():
        await self._write({'id': ident, 'method': method, 'params': params})
        return await future
      return await asyncio.wait_for(exchange(), timeout)
    finally:
      self._pending.pop(ident, None)
      if not future.done():
        future.cancel()
      elif not future.cancelled():
        future.exception()

  async def notify(self, method, params):
    await self._write({'method': method, 'params': params})

  async def _dispatch(self, msg):
    if not isinstance(msg, dict) or msg.get('jsonrpc') != '2.0':
      raise ValueError('invalid JSON-RPC envelope')
    ident = msg.get('id')
    if 'id' in msg and type(ident) not in (int, str):
      raise ValueError('invalid RPC id')
    if 'method' in msg:
      method = msg['method']
      params = msg.get('params', {})
      if not isinstance(method, str) or not isinstance(params, dict):
        raise ValueError('invalid ACP call')
      if 'id' not in msg:
        self.on_notification(method, params)
        return
      try:
        result = self.on_request(method, params)
        response = {'result': result}
      except RpcError as exc:
        response = {'error': {'code': exc.code, 'message': 'Method not found' if exc.code == -32601 else 'Request rejected'}}
      await self._write(dict(id=ident, **response))
      return
    if 'id' not in msg or ('result' in msg) == ('error' in msg):
      raise ValueError('invalid RPC response')
    future = self._pending.get(ident)
    if future is None or future.done():
      return  # Late response after a timeout or cancellation.
    if 'error' in msg:
      err = msg['error']
      future.set_exception(RpcError(err.get('code') if isinstance(err, dict) else -32603))
    else:
      future.set_result(msg['result'])

  async def _read(self):
    reason = 'agent_exited'
    try:
      async for frame in _frames(self.process.stdout):
        try:
          await self._dispatch(json.loads(frame.decode('utf-8')))
        except (ValueError, RecursionError):
          _LOG.warning('Dropped malformed ACP frame')
    except Exception:
      reason = 'protocol_error'
    finally:
      self._error = reason
      for pending in self._pending.values():
        if not pending.done():
          pending.set_exception(TransportError(reason))
      if self.process.returncode is None:
        try:
          self.process.kill()
        except ProcessLookupError:
          pass

  @property
  def closed(self):
    return self._error is not None or self.process.returncode is not None

  async def terminate(self, grace=5):
    if self.process.returncode is None:
      try:
        self.process.terminate()
      except ProcessLookupError:
        pass
    try:
      await asyncio.wait_for(self.process.wait(), grace)
    except asyncio.TimeoutError:
      try:
        self.process.kill()
      except ProcessLookupError:
        pass
      await self.process.wait()

  async def close(self):
    self.process.stdin.close()
    try:
      await asyncio.wait_for(self.process.wait(), 2)
    except asyncio.TimeoutError:
      try:
        self.process.kill()
      except ProcessLookupError:
        pass
      await self.process.wait()
    await asyncio.gather(self._reader, self._stderr)
