"""Normalize ACP updates locally and construct the narrow Lyra progress payload."""

from collections import OrderedDict
from pathlib import Path, PureWindowsPath
import getpass
import os
import re
import socket
import time
import unicodedata
from .worksteps import POLICY_LABELS, PROGRAM, TOOL_KINDS, WorkSteps

try:
  import pwd
except ImportError:  # Windows has no Unix account database.
  pwd = None


TAG_REDACTION = '<redacted>'
NO_TEXT = 'The turn produced no text.'
NO_REPLY = '<no-reply>'
STEP_END = 'Ended after a tool step, without a final answer.'
CANCEL_REPLIES = {
  'interrupt': 'Stopped on request.',
  'shutdown': 'The host restarted before the turn could finish. Please send it again.',
}


def cancel_reply(cause):
  if cause not in CANCEL_REPLIES:
    raise ValueError('unknown cancel cause')
  return CANCEL_REPLIES[cause]
DENIED_ACTIONS = {'execute': 'running commands', 'edit': 'editing files', 'delete': 'deleting files',
                  'move': 'moving files', 'fetch': 'fetching web pages'}


GENERIC_ACCOUNTS = frozenset(('root', 'admin', 'administrator', 'user', 'ubuntu', 'debian', 'pi', 'guest', 'default'))
UNIX_ROOTS = frozenset(('applications', 'bin', 'boot', 'cores', 'dev', 'etc', 'home', 'lib', 'lib32', 'lib64',
                        'library', 'media', 'mnt', 'nix', 'opt', 'private', 'proc', 'root', 'run', 'sbin',
                        'snap', 'srv', 'sys', 'system', 'tmp', 'users', 'usr', 'var', 'volumes'))


def guest_denial(policy):
  allowed = 'cannot run tools' if policy == 'deny_all' else 'can only read'
  return f'Stopped: guest messages {allowed} here. Ask again without that step.'


def _posix_roots():
  if os.name == 'posix':
    try:
      return {entry.casefold() for entry in os.listdir('/')}
    except OSError:
      pass
  return UNIX_ROOTS


def _local_identities(*, prose=False):
  host = socket.gethostname()
  names = [os.environ.get(key) for key in ('USER', 'USERNAME', 'LOGNAME')]
  names.append(Path.home().name)
  try:
    names.append(getpass.getuser())
  except (ImportError, KeyError, OSError):
    pass
  if pwd is not None:
    try:
      names.append(pwd.getpwuid(os.getuid()).pw_name)
    except (KeyError, OSError):
      pass
  accounts = {name.casefold() for name in names if name}
  if prose:
    accounts.difference_update(GENERIC_ACCOUNTS)
  return accounts | {name.casefold() for name in (host, host.partition('.')[0]) if name}


class OutboundText:
  """Render agent-authored prose without local absolute paths or machine identities."""

  def __init__(self, workspace):
    self.root = Path(workspace).resolve()
    self.header_tag = None
    # A known root may contain whitespace even when the agent did not quote it.
    roots = {str(self.root), str(Path(workspace).absolute()), str(Path.home())}
    prefixes = [re.escape(p) for p in sorted(roots, key=len, reverse=True) if len(p) > 1]
    # A bare slash is punctuation and a single slash token can be a command. Local roots,
    # drive/UNC paths, file URIs and home paths are unambiguous without another segment.
    explicit = [*prefixes, r'(?i:file://)', r'~(?:[\w.-]+)?[/\\]', r'[A-Za-z]:[/\\]', r'\\\\', r'//(?=[^/])']
    word = r"""[^\s"'`<>()\[\]{},;!?]"""
    known = '|'.join(explicit)
    quoted = '|'.join([rf'(?P<quoted_known>{known})', r"""/(?=[^/\s"'`][^/"'`\r\n]*/)"""])
    self.paths = re.compile(
      rf"""(?P<quote>["'`])(?P<quoted>(?:{quoted})[^\r\n]*?)(?P=quote)"""
      rf"""|(?P<url>\b(?:https?|ftp)://{word}+)"""
      rf"""|(?<![A-Za-z0-9_./\\])(?P<bare>(?:(?P<known>{known})|/(?={word})){word}*)""",
      re.IGNORECASE if os.name == 'nt' else 0)
    self.next_word = re.compile(rf"""[ \t]+(?![/\\~]|[A-Za-z]:|[A-Za-z]+://)({word}+)""")
    self._names = self._roots = None

  def _path(self, raw):
    if raw.lower().startswith('file://'):
      from urllib.parse import unquote, urlsplit
      try:
        uri = urlsplit(raw)
      except ValueError:
        return '<outside workspace>'
      if uri.netloc and uri.netloc.lower() != 'localhost':
        return '<outside workspace>'
      raw = unquote(uri.path)
      if os.name == 'nt' and re.match(r'^/[A-Za-z]:/', raw):
        raw = raw[1:]
    path = Path(raw)
    if raw.startswith('~') or not path.is_absolute() or os.path.normcase(path.anchor) != os.path.normcase(self.root.anchor):
      return '<outside workspace>'
    try:
      relative = path.resolve().relative_to(self.root)
    except (ValueError, OSError, RuntimeError):
      return '<outside workspace>'
    return relative.as_posix() if relative.parts else '<workspace>'

  def _render_path(self, raw, *, explicit):
    if not explicit:
      if self._roots is None:
        self._roots = _posix_roots()
      # An unknown top-level component is commonly an API route or a regular expression.
      if raw[1:].partition('/')[0].casefold() not in self._roots:
        return raw
    return self._path(raw)

  def hide_tag(self, text):
    return text.replace(self.header_tag, TAG_REDACTION) if self.header_tag else text

  def redact_turn(self, transcript, step_offsets):
    redacted = self.hide_tag(transcript)
    if redacted == transcript or len(step_offsets) == 1:
      return redacted, step_offsets

    # Map step boundaries into the redacted transcript. A tag is indivisible:
    # a step inside it puts the whole placeholder in the segment where the tag ends.
    tag = self.header_tag
    matches = re.finditer(re.escape(tag), transcript)
    match = next(matches, None)
    removed = 0
    mapped = []
    for offset in step_offsets:
      while match is not None and match.end() <= offset:
        removed += len(tag) - len(TAG_REDACTION)
        match = next(matches, None)
      if match is not None and match.start() < offset:
        offset = match.start()
      mapped.append(offset - removed)
    return redacted, mapped

  def clean(self, text, *, partial=False):
    if not text:
      return ''
    text = self.hide_tag(text)
    if self._names is None:
      self._names = sorted(_local_identities(prose=True), key=len, reverse=True)
    if partial:
      # The last token can be half a path, account name or hex header tag. Wait for its delimiter.
      # Also hold prefixes of multiword identities when a chunk ends at an internal space.
      end = len(text)
      while end and not text[end - 1].isspace() and text[end - 1] not in '。！？；，':
        end -= 1
      text = text[:end]
      folded = text.casefold()
      for name in self._names:
        for space in re.finditer(r'\s+', name):
          if folded.endswith(name[:space.end()]):
            text = text[:-space.end()]
            folded = text.casefold()

    parts = []
    cursor = 0
    for match in self.paths.finditer(text):
      if match.start() < cursor or match['url']:
        continue
      parts.append(text[cursor:match.start()])
      cursor = match.end()
      if match['quote']:
        path = self._render_path(match['quoted'], explicit=bool(match['quoted_known']))
        parts.append(match['quote'] + path + match['quote'])
        continue
      raw = match['bare']
      if not match['known'] and raw.rstrip('.:') in ('/plan', '/status', '/compact'):
        parts.append(raw)
        continue
      # Unquoted filesystem names may span several words. Extend up to the last new separator
      # or filename, stopping at punctuation or the start of a separate absolute path.
      scanned = cursor
      token = raw
      while not token.endswith(('.', ':')):
        following = self.next_word.match(text, scanned)
        if not following:
          break
        token = following[1]
        scanned = following.end()
        component = token.rstrip('.:')
        if '/' in component or '\\' in component or re.search(r'\.\w+$', component):
          cursor = scanned
      raw = text[match.start():cursor]
      path = raw.rstrip('.:')
      known_path = match['known'] or '/' in path[1:]
      # A one-segment slash token can still become a multiword absolute path in the next chunk.
      unfinished = partial and not text[scanned:].strip() and not token.endswith(('.', ':'))
      if known_path:
        parts.append(self._render_path(path or raw, explicit=bool(match['known'])) + raw[len(path or raw):])
      elif not unfinished:
        parts.append(raw)
      if unfinished:
        cursor = len(text)
        break
    parts.append(text[cursor:])
    text = ''.join(parts)
    for name in self._names:
      pattern = r'(?<![A-Za-z0-9])' + re.escape(name) + r'(?![A-Za-z0-9])'
      text = re.sub(pattern, '<redacted>', text, flags=re.IGNORECASE)
    return text


def relative_target(raw, workspace, *, hide_tag=None):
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
    if any((name in part if len(name) >= 3 else name == part)
           for part in map(str.casefold, relative.parts) for name in private):
      return ''
    target = relative.as_posix()
  except (ValueError, OSError, RuntimeError):
    return '<outside workspace>'
  if hide_tag is not None:
    target = hide_tag(target)
  # The cache keeps the validated path whole. Emission clips a separate copy.
  return target


DEFAULT_SHOW_PROGRAM_NAMES = True
GENERIC_COMMAND = 'Ran a command'
FIRST_WORD = re.compile(r'''[ \t]*(?:"([^"\r\n]+)"|'([^'\r\n]+)'|([^\s'"]+))(?=\s|$)''')
HEADLINE = re.compile(r'\*\*([^*\r\n]+)\*\*')


def command_program(raw):
  """Read only the executable token from a structured execute call."""
  if not isinstance(raw, dict):
    return ''
  command = raw.get('command', raw.get('CommandLine', raw.get('argv')))
  if isinstance(command, list) and command and isinstance(command[0], str):
    word = command[0]
    literal = True
  elif isinstance(command, str):
    match = FIRST_WORD.match(command)
    if not match:
      return ''
    word = next(part for part in match.groups() if part is not None)
    literal = match[1] is not None or match[2] is not None
  else:
    return ''
  # A shell expression with a slash is not an executable path.
  if not literal and re.search(r'[(){}\[\];&|<>]', word):
    return ''
  if re.search(r"[$`=*?!%\x00-\x1f]", word) or '://' in word:
    return ''
  name = re.split(r'[/\\]', word)[-1]
  return name if PROGRAM.fullmatch(name) and name not in ('.', '..') else ''


HEADLINE_LIMIT = 4096
LINE_END = re.compile(r'[\r\n]')
LEADING_NEWLINES = re.compile(r'[\r\n]*')


def safe_title(value):
  if not isinstance(value, str) or len(value) > HEADLINE_LIMIT:
    return ''
  if any(unicodedata.category(c) in ('Cc', 'Cf', 'Cs', 'Zl', 'Zp') for c in value):
    return ''
  return value.strip()


class ThoughtHeadline:
  """Only the opening, newline-terminated bold line of an ACP thought may be its label."""
  def __init__(self):
    self.seen = set()
    self.sealed = set()
    self.current = None
    self.ambiguous = False
    self.line = None

  def discard_partial(self):
    """Drop a headline that has not yet reached its closing newline."""
    if self.line is not None:
      self.sealed.add(self.current)
      self.line = None

  def suppress(self, update):
    """A thought inside an unchecked window is not buffered and cannot resume."""
    ident = update.get('messageId')
    valid = ident is None or (isinstance(ident, str) and 0 < len(ident) <= 256)
    mixed = self.seen and ((ident is None) != (self.current is None))
    if not valid or mixed or (ident not in self.seen and len(self.seen) >= 256):
      self.ambiguous = True
      self.line = None
      return
    if self.line is not None:
      self.sealed.add(self.current)
      self.line = None
    self.seen.add(ident)
    self.sealed.add(ident)
    self.current = ident

  def feed(self, update):
    # None preserves the summary; '' selects Working. Once framing is lost,
    # subsequent chunks cannot restore it. ACP notices remain independently public.
    if self.ambiguous:
      return None
    ident = update.get('messageId')
    if (ident is None or isinstance(ident, str)) and ident in self.sealed:
      return None
    valid = ident is None or (isinstance(ident, str) and 0 < len(ident) <= 256)
    mixed = self.seen and ((ident is None) != (self.current is None))
    if not valid or mixed or (ident not in self.seen and len(self.seen) >= 256):
      self.ambiguous = True
      self.line = None
      return ''

    result = None
    if ident not in self.seen:
      self.seen.add(ident)
      self.current = ident
      self.line = ''
      result = ''
    elif ident != self.current or self.line is None:
      return None  # Late continuation, or the opening of this message is already settled.

    content = update.get('content')
    if not isinstance(content, dict) or content.get('type') != 'text' or not isinstance(content.get('text'), str):
      self.line = None
      return ''
    annotations = content.get('annotations')
    if annotations is not None:
      audience = annotations.get('audience') if isinstance(annotations, dict) else []
      if audience is not None and (not isinstance(audience, list) or 'user' not in audience):
        self.line = None
        return ''

    chunk = content['text']
    start = 0 if self.line else LEADING_NEWLINES.match(chunk).end()
    if start == len(chunk):
      return result
    limit = min(len(chunk), start + HEADLINE_LIMIT - len(self.line) + 1)
    newline = LINE_END.search(chunk, start, limit)
    candidate = self.line + chunk[start:newline.start() if newline else limit]
    if len(candidate) > HEADLINE_LIMIT or (candidate != '*' and not candidate.startswith('**')):
      self.line = None
      return ''
    if newline is None:
      self.line = candidate
      return result
    self.line = None
    title = HEADLINE.fullmatch(candidate.rstrip(' '))
    return safe_title(title[1]) if title else ''


def _tool_kind(update):
  # A nested x.ai/tool kind wins over a generic top-level kind. agy has no such meta.
  meta = update.get('_meta')
  nested = meta.get('x.ai/tool') if isinstance(meta, dict) else None
  nested_kind = nested.get('kind') if isinstance(nested, dict) else None
  top_kind = update.get('kind')
  if isinstance(nested_kind, str) and nested_kind in TOOL_KINDS:
    return nested_kind
  if isinstance(top_kind, str) and top_kind in TOOL_KINDS:
    return top_kind
  return None


def normalize(update, workspace, *, hide_tag=None, show_program_names=DEFAULT_SHOW_PROGRAM_NAMES, thought=None,
              steps=None):
  """Return zero or more events; a tool may arrive already completed."""
  kind = update.get('sessionUpdate')
  if steps is not None:
    steps.latest_thought = kind == 'agent_thought_chunk'
    steps.filter.show_program_names = show_program_names
  if kind == 'notice':
    # ACP defines this title as public plain text. Descriptions and metadata stay local.
    return [{'kind': 'activity.notice', 'text': safe_title(update.get('title'))}]
  if kind == 'agent_thought_chunk':
    if thought is not None and steps is not None and steps.unresolved_commands:
      thought.suppress(update)
      # Empty text drops shared copy from this window without keeping the chunk.
      return [{'kind': 'activity.headline', 'text': ''}]
    headline = thought.feed(update) if thought is not None else ''
    return [] if headline is None else [{'kind': 'activity.headline', 'text': headline}]
  if kind == 'agent_message_chunk':
    content = update.get('content')
    if isinstance(content, dict) and content.get('type') == 'text' and isinstance(content.get('text'), str):
      return [{'kind': 'message.delta', 'text': content['text']}]
  if kind in ('tool_call', 'tool_call_update'):
    ident = update.get('toolCallId')
    if not isinstance(ident, str) or not ident:
      return []
    events = []
    intent = ''
    command_checked = False
    raw = update.get('rawInput')
    resolved_kind = _tool_kind(update)
    if steps is not None:
      purposes = steps.filter
      # Unstructured input can supply rejection tokens, but does not identify an execute command.
      command_checked = purposes.command(raw) and isinstance(raw, dict)
      if (thought is not None and kind == 'tool_call' and not command_checked
          and resolved_kind not in ('read', 'edit', 'delete', 'move', 'search', 'fetch', 'think', 'plan')):
        thought.discard_partial()
      # Cache the full validated source. safe() clips a separate display copy.
      intent = purposes.validated(raw.get('toolSummary')) if isinstance(raw, dict) else ''
      tool_kind = resolved_kind
      if kind == 'tool_call_update':
        previous = steps.find(ident)
        if previous is not None and previous.kind != 'other':
          tool_kind = previous.kind
      if not intent and isinstance(tool_kind, str) and tool_kind in TOOL_KINDS and tool_kind not in ('execute', 'other'):
        intent = purposes.validated(update.get('title'))
    if kind == 'tool_call':
      tool = resolved_kind or 'other'
      locations = update.get('locations')
      first = locations[0] if isinstance(locations, list) and locations else {}
      target = ''
      if tool in ('read', 'edit', 'delete', 'move'):
        path = first.get('path') if isinstance(first, dict) else None
        if not isinstance(path, str) or not path:
          path = ''
          if isinstance(raw, dict):
            for key in ('path', 'file_path', 'filePath', 'target_file', 'filename'):
              candidate = raw.get(key)
              if isinstance(candidate, str) and candidate:
                path = candidate
                break
        target = relative_target(path, workspace, hide_tag=hide_tag) if isinstance(path, str) and path else ''
        # Drop a known value before either display cache stores the path.
        # The outside-workspace marker is not a path and must stay whole.
        if steps is not None and target and target != '<outside workspace>':
          target = steps.filter.redact_cleaned(target)
      # Free-form titles may contain shell commands, paths or output.
      event = {'kind': 'tool.started', 'id': ident, 'name': tool, 'tool_kind': tool, 'target': target}
      if command_checked:
        event['command_checked'] = True
      if intent:
        event['intent'] = intent
      if tool == 'execute' and show_program_names:
        event['program'] = command_program(update.get('rawInput'))
      events.append(event)
    elif show_program_names and 'rawInput' in update and resolved_kind in (None, 'execute'):
      # Some ACP providers attach arguments after the initial tool_call.
      program = command_program(update['rawInput'])
      if program:
        events.append({'kind': 'tool.program', 'id': ident, 'program': program})
    if steps is not None and kind == 'tool_call_update' and (intent or 'rawInput' in update or 'kind' in update):
      events.append({'kind': 'tool.intent', 'id': ident, 'intent': intent, 'command_checked': command_checked,
                     'tool_kind': tool_kind if isinstance(tool_kind, str) and tool_kind in TOOL_KINDS else 'other'})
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


def _bounded(text, units, *, tail=False):
  """Lyra's web client budgets UTF-16 units. Never cut a surrogate pair."""
  data = text.encode('utf-16-le', errors='replace')
  window = data[-2 * units:] if tail else data[:2 * units]
  return window.decode('utf-16-le', errors='ignore')


class Summary:
  """Per-turn filter. Only progress() and reply are intended for transmission."""

  def __init__(self, clock=time.monotonic, *, workspace=None, guest=False, tagged=False):
    self.guest = guest
    self.tagged = tagged
    self.clock = clock
    self.text = OutboundText(workspace if workspace is not None else Path.cwd())
    self._reset()

  def _reset(self):
    self.steps = WorkSteps(self.text, self.guest)
    self.tools = OrderedDict()
    self.plan = []
    self.headline = None
    self.has_notice = False
    self.chunks = []
    self._step_offsets = [0]
    self._text_length = 0
    self.last_denial = None
    self._denial_step = -1
    self._final_transcript = None
    self._final_progress = None
    self._has_final_answer = False
    self.reply = self._last = self._sent = None
    self._dirty = self._closed = False

  def _command_label(self, program):
    program = self.text.clean(program)
    return f'Ran `{program}`' if PROGRAM.fullmatch(program) else GENERIC_COMMAND

  def _tool(self, ident, status, label):
    if not isinstance(ident, str) or not ident:
      return
    self.tools[ident] = (status, label)
    self.tools.move_to_end(ident)
    if len(self.tools) > 12:
      self.tools.popitem(last=False)
    self._dirty = True

  def _denial_reply(self):
    tool, policy = self.last_denial
    if self.guest:
      return guest_denial(policy)
    action = DENIED_ACTIONS.get(tool, 'that tool action')
    setting = POLICY_LABELS.get(policy, 'current')
    return (f"Stopped: this host's {setting} setting doesn't allow {action}. "
            "Ask the host owner for more access, or ask again without that step.")

  def _last_narration(self, transcript, offsets, *, before, ignore_no_reply=False):
    limit = min(before, len(offsets) - 1)
    for step in range(limit - 1, -1, -1):
      segment = transcript[offsets[step]:offsets[step + 1]]
      substantive = segment.replace(NO_REPLY, '') if ignore_no_reply else segment
      if substantive.strip():
        return self.text.clean(segment).rstrip()
    return ''

  def _resolve_reply(self, transcript, *, cancel_reason=None, stop_reason=None):
    # One decision order for all providers: recorded cancel reason, then recorded denial,
    # then final answer text or the section 13.3 fallback.
    if cancel_reason is not None:
      self._has_final_answer = False
      return cancel_reply(cancel_reason)
    transcript, offsets = self.text.redact_turn(transcript, self._step_offsets)
    self._final_progress = self.text.clean(transcript)
    if self.last_denial is not None:
      self._has_final_answer = False
      narration = self._last_narration(transcript, offsets, before=self._denial_step, ignore_no_reply=True)
      ending = self._denial_reply()
      return narration + '\n' + ending if narration else ending
    end = offsets[-1]
    answer = self.text.clean(transcript[end:]) if end else self._final_progress
    self._has_final_answer = bool(answer.strip())
    if self._has_final_answer:
      if stop_reason == 'max_turn_requests':
        return answer.rstrip() + '\n' + STEP_END
      return answer
    narration = self._last_narration(transcript, offsets, before=len(offsets) - 1)
    if narration:
      return narration + '\n' + STEP_END
    return NO_TEXT

  def consume(self, event):
    kind = event['kind']
    if kind == 'turn.started':
      self._reset()
    elif self._closed:
      return
    self.steps.consume(event)
    if kind in ('tool.intent', 'tool.finished', 'activity.headline'):
      self._dirty = True
    if kind in ('tool.started', 'tool.finished', 'plan', 'approval.decided'):
      if self._text_length != self._step_offsets[-1]:
        self._step_offsets.append(self._text_length)
    if kind == 'plan':
      states = {'pending': 'pending', 'in_progress': 'active', 'completed': 'done'}
      self.plan = []
      self._dirty = True
      # Discard unverified text on arrival so a later command update cannot
      # release a plan or headline that echoed its arguments.
      if self.steps.unresolved_commands:
        return
      for entry in event['entries']:
        if not isinstance(entry, dict) or not isinstance(entry.get('content'), str):
          continue
        status = entry.get('status')
        if not isinstance(status, str) or status not in states:
          continue
        line = self.steps.filter.sanitize(entry['content'])
        if line:
          self.plan.append({'state': states[status], 'text': line})
          if len(self.plan) == 4:
            break
    elif kind == 'activity.notice' or (kind == 'activity.headline' and not self.has_notice):
      if self.steps.unresolved_commands:
        self.has_notice, self.headline = False, ''
      else:
        self.has_notice = kind == 'activity.notice'
        # Sanitize before the clip. Emission clips again after a later secret.
        self.headline = self.steps.filter.sanitize(event['text'])
      self._dirty = True
    elif kind == 'message.delta':
      self.chunks.append(event['text'])
      self._text_length += len(event['text'])
      if event['text'].strip() and self.headline == '':
        self.headline = None  # Public answer text can now replace the generic activity.
      self._dirty = True
    elif kind == 'tool.started':
      tool = event['tool_kind']
      name = tool if tool in TOOL_KINDS else 'other'
      if self.tools.get(event['id'], (None,))[0] != 'denied':
        if name in ('read', 'edit'):
          verb = 'Read' if name == 'read' else 'Edited'
          label = (verb + ' ' + self.text.hide_tag(event['target'])).rstrip()
        elif name == 'execute':
          label = self._command_label(event.get('program', ''))
        elif name == 'search':
          label = 'Searched'
        else:
          label = f'Used `{name}`'
        self._tool(event['id'], 'active', label)
    elif kind == 'tool.program':
      # Only an active execute call can have this label. Ignore unrelated or terminal ids.
      if self.tools.get(event['id']) == ('active', GENERIC_COMMAND):
        self._tool(event['id'], 'active', self._command_label(event['program']))
    elif kind == 'approval.decided' and event.get('denied'):
      tool = event.get('tool')
      name = tool if isinstance(tool, str) and tool in TOOL_KINDS else 'other'
      policy = event['policy']
      self.last_denial = (name, policy)
      if self._denial_step < 0:
        self._denial_step = len(self._step_offsets) - 1
      setting = POLICY_LABELS.get(policy, 'current policy')
      self._tool(event['id'], 'denied', f'Permission denied for `{name}` ({setting})')
    elif kind == 'tool.finished' and event['id'] in self.tools:
      state, label = self.tools[event['id']]
      if state != 'denied':
        self._tool(event['id'], 'done' if event['ok'] else 'failed', label)
    elif kind == 'message.final':
      self._final_transcript = event['text']
      self._final_progress = self.text.clean(self._final_transcript)
      self.chunks.clear()
      self._dirty = True
    elif kind == 'error':
      self._reset()
      self._closed = True
      self.reply = 'The agent could not complete this turn.'
    elif kind == 'turn.finished':
      cause = event.get('cancel_reason')
      if cause is not None:
        if cause not in CANCEL_REPLIES:
          raise ValueError('unknown cancel cause')
        self._reset()
        self._closed = True
        self.reply = self._resolve_reply('', cancel_reason=cause, stop_reason=event.get('stop_reason'))
      else:
        transcript = ''.join(self.chunks) if self._final_transcript is None else self._final_transcript
        self.reply = self._resolve_reply(transcript, cancel_reason=None, stop_reason=event.get('stop_reason'))
        self.chunks.clear()
        self._closed = True

  def progress(self):
    now = self.clock()
    if not self._dirty or (self._last is not None and now - self._last < 3):
      return None
    self._dirty = False
    if self.guest or self.tagged:
      payload = self.steps.packet()
      if payload == self._sent:
        return None
      self._last, self._sent = now, payload
      return payload
    # Shared text has no call ID. Use the same turn-local evidence as tagged
    # cards, including after a call that never supplied its command finishes.
    if self.steps.unresolved_commands:
      snippet, plan = 'Working', []
    else:
      # Check the sanitizer again so a secret learned after caching is removed
      # before the legacy clip. Tags are omitted by this wire format, not redaction.
      if isinstance(self.headline, str):
        snippet = self.steps.filter.sanitize(self.headline)[:80]
      else:
        snippet = self.headline
      plan = []
      for item in self.plan:
        text = self.steps.filter.sanitize(item['text'])
        if text:
          plan.append({'state': item['state'], 'text': _bounded(text, 200)})
    if snippet == '':
      snippet = 'Working'
    if snippet is None:
      # Filter across ACP chunks before clipping. A cropped path can look relative.
      # Sanitize the cleaned text before the tail clip. The final answer stays separate.
      visible = self._final_progress
      if visible is None:
        visible = self.text.clean(''.join(self.chunks), partial=True)
      visible = self.steps.filter.redact_cleaned(visible)
      snippet = _bounded(visible.strip(), 300, tail=True)
    payload = {'phase': 'working', 'bullets': plan}
    tail = ''
    if snippet:
      payload['summary'] = _bounded(snippet, 200)
      tail = snippet[len(payload['summary']):]
    slots = 12 - len(plan) - bool(tail)
    for status, label in list(self.tools.values())[-slots:]:
      shown = self.steps.filter.redact_cleaned(label)
      if status == 'failed' and shown:
        shown += ' (failed)'
      if not shown:
        continue
      payload['bullets'].append({'state': 'active' if status == 'active' else 'done',
                                'text': _bounded(shown, 200)})
    if tail:
      payload['bullets'].append({'state': 'active', 'text': tail})
    if payload == self._sent or (not self._sent and not snippet and not payload['bullets']):
      return None
    self._last, self._sent = now, payload
    return payload
