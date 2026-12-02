"""Normalize ACP updates locally and construct the narrow Lyra progress payload."""

from collections import OrderedDict
from pathlib import Path, PureWindowsPath
import getpass
import os
import re
import socket
import time
import unicodedata

try:
  import pwd
except ImportError:  # Windows has no Unix account database.
  pwd = None


TOOL_KINDS = frozenset(('read', 'edit', 'delete', 'move', 'search', 'execute',
                        'think', 'fetch', 'switch_mode', 'other'))


def _local_identities():
  host = socket.gethostname()
  names = [os.environ.get('USER'), os.environ.get('USERNAME'), host, host.partition('.')[0]]
  try:
    names.append(getpass.getuser())
  except (ImportError, KeyError, OSError):
    pass
  if pwd is not None:
    try:
      names.append(pwd.getpwuid(os.getuid()).pw_name)
    except (KeyError, OSError):
      pass
  return {name.casefold() for name in names if name and len(name) >= 3}


def relative_target(raw, workspace):
  if not isinstance(raw, str) or not raw or '://' in raw:
    return ''
  # A tool location is a structured path. Discard command-like input even if a
  # provider mislabels it as a location. Normal paths may contain spaces.
  if raw.startswith(('~', '$', '`')) or re.search(r'\s(?:/|--?\w|[A-Za-z]:)|[|;&<>`]', raw):
    return ''
  if any(unicodedata.category(c).startswith('C') for c in raw):
    return ''
  if '@' in raw or re.match(r'^[^/\\:]{2,}:', raw):
    return ''
  root = Path(workspace).resolve()
  try:
    path = Path(raw)
    windows = PureWindowsPath(raw)
    if (windows.drive or windows.root) and not path.is_absolute():
      return '<outside workspace>'
    if path.is_absolute() and os.path.normcase(path.anchor) != os.path.normcase(root.anchor):
      return '<outside workspace>'
    relative = (root / path).resolve().relative_to(root)
    private = _local_identities()
    if any(name in part for part in map(str.casefold, relative.parts) for name in private):
      return ''
    target = relative.as_posix()
  except (ValueError, OSError, RuntimeError):
    return '<outside workspace>'
  return target if len(target) <= 80 else target[:79] + '…'


def normalize(update, workspace):
  """Return zero or more events; a tool may arrive already completed."""
  kind = update.get('sessionUpdate')
  if kind == 'agent_message_chunk':
    content = update.get('content')
    if isinstance(content, dict) and content.get('type') == 'text' and isinstance(content.get('text'), str):
      return [{'kind': 'message.delta', 'text': content['text']}]
  if kind in ('tool_call', 'tool_call_update'):
    ident = update.get('toolCallId')
    if not isinstance(ident, str) or not ident:
      return []
    events = []
    if kind == 'tool_call':
      tool = update.get('kind')
      if not isinstance(tool, str) or tool not in TOOL_KINDS:
        tool = 'other'
      locations = update.get('locations')
      first = locations[0] if isinstance(locations, list) and locations else {}
      target = ''
      if tool in ('read', 'edit', 'delete', 'move', 'search') and isinstance(first, dict):
        raw = first.get('path')
        if isinstance(raw, str):
          ambiguous = tool == 'search' and not Path(raw).is_absolute() and any(c.isspace() for c in raw)
          if not ambiguous:
            target = relative_target(raw, workspace)
      # Free-form titles may contain shell commands, paths or output.
      events.append({'kind': 'tool.started', 'id': ident, 'name': tool, 'tool_kind': tool, 'target': target})
    if update.get('status') in ('completed', 'failed'):
      events.append({'kind': 'tool.finished', 'id': ident, 'ok': update['status'] == 'completed'})
    return events
  if kind == 'plan':
    entries = update.get('entries')
    return [{'kind': 'plan', 'entries': entries if isinstance(entries, list) else []}]
  if kind == 'usage_update':
    usage = {k: update[k] for k in ('used', 'size') if type(update.get(k)) is int}
    return [{'kind': 'usage', 'usage': usage}]
  return []


class Summary:
  """Per-turn filter. Only progress() and reply are intended for transmission."""

  def __init__(self, clock=time.monotonic):
    self.clock = clock
    self.tools = OrderedDict()
    self.reply = None
    self._last = None
    self._dirty = False

  def consume(self, event):
    kind = event['kind']
    if kind == 'turn.started':
      self.tools.clear()
      self.reply = self._last = None
      self._dirty = False
    elif kind == 'tool.started':
      tool = event['tool_kind']
      name = tool if tool in TOOL_KINDS else 'other'
      self.tools[event['id']] = ('active', (name + ' ' + event['target']).strip())
      self.tools.move_to_end(event['id'])
      if len(self.tools) > 12:
        self.tools.popitem(last=False)
      self._dirty = True
    elif kind == 'tool.finished' and event['id'] in self.tools:
      _, label = self.tools[event['id']]
      self.tools[event['id']] = ('done' if event['ok'] else 'failed', label)
      self._dirty = True
    elif kind == 'message.final':
      self.reply = event['text']
    elif kind == 'error':
      self.reply = 'The agent could not complete this turn.'
    elif kind == 'turn.finished' and event['stop_reason'] == 'refusal':
      self.reply = 'The agent declined this request.'

  def progress(self):
    now = self.clock()
    if not self._dirty or (self._last is not None and now - self._last < 3):
      return None
    self._dirty = False
    self._last = now
    # Lyra has no failed bullet state. Preserve failure in the text.
    return {'phase': 'working', 'bullets': [
      {'state': 'active' if status == 'active' else 'done', 'text': status + ':' + label}
      for status, label in self.tools.values()]}
