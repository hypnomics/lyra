"""Scripted stdio ACP peer for offline connector tests (no model or account)."""

import argparse
import json
import os
import signal
from pathlib import Path
import sys


class FakeAgent:
  def __init__(self, script, trace=None):
    self.script = script
    self.trace = trace
    self.sid = 'fake-session'
    self.prompt_id = None
    self.permission_id = None
    self.sequence = 0
    self.steps = iter(())
    session = script.get('session') or {}
    stored = session.get('configOptions')
    if not isinstance(stored, list):
      stored = script.get('configOptions')
    self.options = [dict(option) for option in stored] if isinstance(stored, list) else []

  def send(self, msg, split=False):
    data = (json.dumps(dict(jsonrpc='2.0', **msg)) + '\n').encode('utf-8')
    if split:
      sys.stdout.buffer.write(data[:8])
      sys.stdout.buffer.flush()
      data = data[8:]
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()

  def result(self, ident, payload):
    self.send({'id': ident, 'result': payload})

  def finish(self, reason):
    payload = {'stopReason': reason}
    meta = self.script.get('promptMeta')
    if isinstance(meta, dict):
      payload['_meta'] = meta
    self.result(self.prompt_id, payload)
    self.prompt_id = self.permission_id = None
    self.steps = iter(())

  def advance(self):
    for step in self.steps:
      if 'update' in step:
        self.send({'method': 'session/update', 'params': {
          'sessionId': self.sid, 'update': step['update']}}, split=step.get('split', False))
      elif 'permission' in step:
        self.sequence += 1
        self.permission_id = 'permission-' + str(self.sequence)
        self.send({'id': self.permission_id, 'method': 'session/request_permission',
                   'params': dict(step['permission'], sessionId=self.sid)})
        return
      elif step.get('wait_cancel'):
        return
      elif 'stderr' in step:
        print(step['stderr'], file=sys.stderr, flush=True)
      elif step.get('crash'):
        os._exit(17)
      elif 'stop' in step:
        self.finish(step['stop'])
        return
    self.finish('end_turn')

  def handle(self, msg):
    if self.trace:
      with open(self.trace, 'a', encoding='utf-8') as f:
        f.write(json.dumps(msg) + '\n')
    method = msg.get('method')
    ident = msg.get('id')
    params = msg.get('params', {})
    if method is None and self.permission_id is not None and ident == self.permission_id:
      self.permission_id = None
      self.advance()
    elif method == 'initialize':
      self.result(ident, {'protocolVersion': self.script.get('protocolVersion', 1),
                          'agentCapabilities': self.script.get('agentCapabilities', {'loadSession': True}),
                          'authMethods': self.script.get('authMethods', [])})
    elif method in ('session/new', 'session/load'):
      self.sid = params.get('sessionId', 'fake-session')
      session = dict(self.script.get('session', {}), sessionId=self.sid)
      if self.options:
        session['configOptions'] = self.options
      self.result(ident, session)
    elif method == 'session/set_config_option':
      value = params.get('value')
      if not isinstance(value, str):
        self.send({'id': ident, 'error': {'code': -32602, 'message': 'value must be a string'}})
        return
      config_id = params.get('configId')
      updated = []
      for option in self.options:
        option = dict(option)
        if not self.script.get('ignore_config_option') and option.get('id') == config_id:
          option['currentValue'] = value
        updated.append(option)
      self.options = updated
      self.result(ident, {'configOptions': updated})
      self.send({'method': 'session/update', 'params': {
        'sessionId': self.sid,
        'update': {'sessionUpdate': 'config_option_update', 'configOptions': updated}}})
    elif method == 'session/prompt' and self.prompt_id is None:
      self.prompt_id = ident
      self.steps = iter(self.script.get('steps', []))
      self.advance()
    elif method == 'session/cancel' and self.prompt_id is not None:
      if not self.script.get('ignore_cancel'):
        self.finish('cancelled')
    elif method == 'session/set_model':
      self.result(ident, {})
    elif ident is not None and method is not None:
      self.send({'id': ident, 'error': {'code': -32601, 'message': 'Unknown method'}})


def main():
  parser = argparse.ArgumentParser()
  parser.add_argument('--script', type=Path, required=True)
  parser.add_argument('--trace', type=Path)
  parser.add_argument('--gemini-dir')  # Accepted for parity; deliberately never opened.
  parser.add_argument('--leader-socket')  # Accepted for parity; deliberately never opened.
  args = parser.parse_args()
  agent = FakeAgent(json.loads(args.script.read_text(encoding='utf-8')), args.trace)
  if os.name == 'posix' and agent.script.get('ignore_term'):
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
  for line in sys.stdin.buffer:
    agent.handle(json.loads(line.decode('utf-8')))


if __name__ == '__main__':
  main()
