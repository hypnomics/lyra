"""Project ACP activity into the negotiated live-card format. All filtering is per turn."""

from __future__ import annotations

from bisect import bisect_left
from collections import OrderedDict, deque
from dataclasses import dataclass, field, replace
from heapq import merge
from itertools import count
from pathlib import Path, PureWindowsPath
import re
import shlex
import unicodedata


PROGRAM = re.compile(r'[A-Za-z0-9._+-]{1,32}')
POLICY_LABELS = {'read_only': 'read-only', 'deny_all': 'no-tools', 'allow_all': 'allow-all'}
TOOL_KINDS = frozenset(('read', 'edit', 'delete', 'move', 'search', 'execute',
                        'think', 'fetch', 'switch_mode', 'other'))
KINDS = {'read', 'edit', 'search', 'fetch', 'think', 'plan'}
COARSE = {'execute': 'Ran a command', 'read': 'Read a file', 'edit': 'Edited a file',
          'search': 'Searched', 'fetch': 'Fetched a page', 'think': 'Thinking', 'plan': 'Plan'}
# Listed programs can appear in a command label. Only these subcommands are shown.
COMMAND_PROGRAMS = frozenset(('git', 'python3', 'pytest', 'npm', 'node', 'make', 'ls', 'grep', 'rg'))
COMMAND_PAIRS = {'git': frozenset(('status',)), 'npm': frozenset(('test',))}
SECRET_NAME = re.compile(r'(?i)token|secret|password|passwd|key|auth|credential')
WORD_RE = re.compile(r'[^\W_]+')
URL_RE = re.compile(r'(?i)\b(?:https?|ftp|file)://\S+')
# user@host covers a bare host as well as a dotted mailbox. The scheme words are not credentials.
# Sentence punctuation ends the match but is not part of the address.
USER_HOST_RE = re.compile(r'(?<![A-Za-z0-9._+-])[A-Za-z0-9._+-]+@[A-Za-z0-9.-]*[A-Za-z0-9](?![A-Za-z0-9])')
AUTH_HEADER_RE = re.compile(r'(?i)authorization:\s*(.*)$')
IPV4_RE = re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}\b')
IPV6_RE = re.compile(r'(?<![A-Za-z0-9:])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![A-Za-z0-9:])')
HOST_RE = re.compile(r'\b(?:[A-Za-z0-9-]+\.){2,}[A-Za-z]{2,}\b')
AUTH_SCHEMES = frozenset(('bearer', 'basic'))
PATH_RE = re.compile(r'(?:~[/\\]|\.\.[/\\]|[A-Za-z]:[/\\]|[/\\])[^\s|;&$<>`]+|(?<!\S)[^\s|;&$<>`]*[/\\][^\s|;&$<>`]*')
FLAG_RE = re.compile(r'(?:^|\s)-\S')
BASE64_TOKEN = re.compile(r'[A-Za-z0-9+/]{20,}={0,2}')
HEX_TOKEN = re.compile(r'[0-9A-Fa-f]{20,}')


def _random_token(word):
  """A 20-character base64 or hex token counts only when it has letters and digits."""
  if not isinstance(word, str):
    return False
  if not (BASE64_TOKEN.fullmatch(word) or HEX_TOKEN.fullmatch(word)):
    return False
  return any(c.isalpha() for c in word) and any(c.isdigit() for c in word)


class PurposeFilter:
  """Redact private command values. Ordinary shared words stay readable."""
  def __init__(self, text):
    self.text = text
    self.secrets = set()
    self.opaque = False
    self.pending = None
    self.pending_id = None
    self.show_program_names = True

  def _seal(self):
    # Only sensitive values count. Command lines and ordinary words do not.
    if len(self.secrets) > 2048:
      self.opaque = True
      self.secrets.clear()

  def _take_secret(self, value):
    if not isinstance(value, str):
      return
    value = value.strip().strip('\'"')
    if not value or value.startswith('-') or len(value) > 4096:
      return
    self.secrets.add(value)

  def _authorization_at(self, words, index):
    """Store the credential from an Authorization header. Return the last word used."""
    word = words[index]
    lower = word.lower()
    header_at = index
    blob = word
    if lower in ('-h', '--header') and index + 1 < len(words):
      if 'authorization' not in words[index + 1].lower():
        return None
      header_at = index + 1
      blob = words[header_at]
    elif lower.startswith('--header='):
      blob = word.split('=', 1)[1]
    match = AUTH_HEADER_RE.search(blob)
    if not match and lower.rstrip(':') not in ('authorization', 'bearer'):
      return None
    if match:
      rest = match.group(1).strip()
      parts = rest.split(None, 1) if rest else []
      scheme_only = (not parts) or (parts[0].lower().rstrip(':') in AUTH_SCHEMES and len(parts) == 1)
      if scheme_only:
        cred_at = header_at + 1
        if cred_at < len(words):
          nxt = words[cred_at]
          if nxt.lower().rstrip(':') in AUTH_SCHEMES and cred_at + 1 < len(words):
            self._take_secret(words[cred_at + 1])
            return cred_at + 1
          if nxt.lower().rstrip(':') not in AUTH_SCHEMES:
            self._take_secret(nxt)
            return cred_at
        return header_at
      if parts[0].lower().rstrip(':') in AUTH_SCHEMES:
        self._take_secret(parts[1].strip())
      else:
        self._take_secret(parts[0])
      return header_at
    if index + 1 >= len(words):
      return index
    taken = index + 1
    if words[taken].lower().rstrip(':') in AUTH_SCHEMES and taken + 1 < len(words):
      self._take_secret(words[taken + 1])
      return taken + 1
    if words[taken].lower().rstrip(':') not in AUTH_SCHEMES:
      self._take_secret(words[taken])
    return taken

  def _harvest(self, words):
    index = 0
    while index < len(words):
      word = words[index]
      consumed = self._authorization_at(words, index)
      if consumed is not None:
        index = consumed + 1
        continue
      flag = re.match(r'^--([A-Za-z0-9_.-]+)(?:=(.*))?$', word)
      if flag and SECRET_NAME.search(flag.group(1)):
        if flag.group(2) is not None:
          self._take_secret(flag.group(2))
        elif index + 1 < len(words):
          self._take_secret(words[index + 1])
          index += 1
      else:
        env = re.match(r'^([A-Za-z_][A-Za-z0-9_]*)=(.*)$', word)
        if env and SECRET_NAME.search(env.group(1)):
          self._take_secret(env.group(2))
      if _random_token(word):
        self._take_secret(word)
      index += 1

  def _relative_target(self, word):
    if not isinstance(word, str) or word.startswith(('-', '~', '.', '/', '\\')) or '://' in word or '@' in word:
      return ''
    if PureWindowsPath(word).drive or ':' in word or any(c in word for c in '|;&$<>`'):
      return ''
    looks_like_path = '/' in word or '\\' in word or '.' in word
    if not looks_like_path:
      try:
        looks_like_path = (self.text.root / word).exists()
      except OSError:
        looks_like_path = False
    if not looks_like_path or self.redact(word) != word:
      return ''
    try:
      relative = (self.text.root / Path(word.replace('\\', '/'))).resolve().relative_to(self.text.root)
    except (ValueError, OSError, RuntimeError):
      return ''
    if not relative.parts or '..' in relative.parts:
      return ''
    text = relative.as_posix()
    if len(text) > 40 or self.redact(text) != text or FLAG_RE.search(text) or not self.useful(text):
      return ''
    return text

  def _command_label(self, words):
    if not self.show_program_names:
      return 'Ran a command'
    program = re.split(r'[/\\]', words[0])[-1]
    if program not in COMMAND_PROGRAMS or not PROGRAM.fullmatch(program):
      return ''
    label = f'Ran {program}'
    rest = words[1:]
    if rest and rest[0] in COMMAND_PAIRS.get(program, ()) and PROGRAM.fullmatch(rest[0]):
      label = f'{label} {rest[0]}'
      rest = rest[1:]
    # A word after a bare flag may be that option's value, so it is not a target.
    option_value = False
    for arg in rest:
      if arg == '--':
        option_value = False
        continue
      if arg.startswith('-'):
        option_value = not (arg.startswith('--') and '=' in arg)
        continue
      if option_value:
        option_value = False
        continue
      target = self._relative_target(arg)
      if target:
        label = f'{label} {target}'
      break
    return label if self.useful(label) else ''

  def command(self, raw):
    """Record secrets from one call. A parse failure does not blank the rest of the turn."""
    self.pending = None
    self.pending_id = None
    if self.opaque:
      return False
    cmd = raw.get('command', raw.get('CommandLine', raw.get('argv'))) if isinstance(raw, dict) else raw
    if cmd is None:
      return False
    if isinstance(cmd, str):
      line = cmd.strip()
      try:
        words = shlex.split(line)
      except ValueError:
        self._harvest(re.findall(r'\S+', line))
        self.pending = {'failed': True, 'label': ''}
        self._seal()
        return False
      if not words or not words[0].strip():
        return False
    elif isinstance(cmd, list) and all(isinstance(item, str) for item in cmd):
      if not cmd or not cmd[0].strip():
        return False
      line = ' '.join(cmd)
      words = cmd
    else:
      self.opaque = True
      return False
    self._harvest(words)
    self.pending = {'failed': False, 'label': self._command_label(words)}
    self._seal()
    return not self.opaque

  def _workspace_file(self, word):
    """True only for a real file that resolves inside the workspace."""
    try:
      candidate = self.text.root / word
      if candidate.is_symlink() or not candidate.is_file():
        return False
      relative = candidate.resolve().relative_to(self.text.root)
    except (ValueError, OSError, RuntimeError):
      return False
    return bool(relative.parts) and '..' not in relative.parts

  def redact(self, line):
    for secret in sorted(self.secrets, key=len, reverse=True):
      # Whole values only. A shorter secret must not eat a longer ordinary word.
      line = re.sub(
        rf'(?<![A-Za-z0-9]){re.escape(secret)}(?![A-Za-z0-9])',
        '…', line, flags=re.IGNORECASE)
    return line

  def visible_token(self, token):
    """Same redaction as prose, for a program tag. One word is allowed."""
    if self.opaque or not isinstance(token, str) or not token:
      return ''
    cleaned = self.text.clean(token)
    if cleaned != token:
      return ''
    scrubbed = self._scrub(self.redact(cleaned))
    return token if scrubbed == token else ''

  def _scrub(self, line):
    line = URL_RE.sub('…', line)
    line = USER_HOST_RE.sub('…', line)
    line = IPV4_RE.sub('…', line)
    line = IPV6_RE.sub('…', line)
    def keep_workspace_name(match):
      word = match.group(0)
      return word if self._workspace_file(word) else '…'
    line = HOST_RE.sub(keep_workspace_name, line)
    def replace(match):
      word = match.group(0)
      return word if self._path_ok(word) else '…'
    return PATH_RE.sub(replace, line)

  def _path_ok(self, word):
    if word.startswith(('~', '/', '\\', '.')) or PureWindowsPath(word).drive or '://' in word or '@' in word:
      return False
    try:
      candidate = self.text.root / Path(word.replace('\\', '/'))
      if candidate.is_symlink():
        return False
      relative = candidate.resolve().relative_to(self.text.root)
    except (ValueError, OSError, RuntimeError):
      return False
    return bool(relative.parts) and '..' not in relative.parts

  def useful(self, line):
    """Keep text only when two letter-or-digit words remain. Ellipsis is not a word."""
    if not isinstance(line, str):
      return ''
    text = line.strip()
    if len(WORD_RE.findall(text)) < 2:
      return ''
    return text

  def sanitize(self, value):
    """Redact before a caller clips or caches. Field rejection stays in safe()."""
    if self.opaque or not isinstance(value, str) or not value or len(value) > 4096:
      return ''
    if any(unicodedata.category(c) in ('Cc', 'Cf', 'Cs', 'Zl', 'Zp') for c in value):
      return ''
    line = self.text.clean(value).strip()
    if not line:
      return ''
    return self._scrub(self.redact(line)).strip()

  def redact_cleaned(self, line):
    """Redact a string that display code has already cleaned. No length clip."""
    if self.opaque or not isinstance(line, str) or not line:
      return ''
    return self._scrub(self.redact(line)).strip()

  def _field_ok(self, line):
    """Display checks for a whole field. They do not clip."""
    if not line or line.startswith(':') or any(c in line for c in '|;&$<>`'):
      return False
    if FLAG_RE.search(line) or re.search(r'(?:^|[^\w])(?:[A-Za-z]:|\w+:/{1,2})', line):
      return False
    return True

  def validated(self, value):
    """Full sanitized source when the whole field can be cached. No partial."""
    line = self.sanitize(value)
    if not self._field_ok(line):
      return ''
    return self.useful(line)

  def safe(self, value):
    line = self.sanitize(value)
    if not line:
      return ''
    # Redact before the cap, then clip a copy. The cache keeps validated().
    if len(line) > 80:
      line = line[:80].rstrip()
    if not self._field_ok(line):
      return ''
    return self.useful(line)


@dataclass
class Step:
  kind: str
  order: int = field(compare=False)
  status: str = 'active'
  program: str = ''
  intent: str = ''
  target: str = ''
  plan: str = ''
  command_checked: bool = False
  command_label: str = ''
  parse_failed: bool = False
  denial: tuple[str, str] | None = None

  def source_ready(self):
    return self.kind not in ('execute', 'other') or (self.command_checked and not self.parse_failed)


@dataclass
class Bullet:
  kind: str
  tag: str | None
  text: str
  state: str
  count: int = 1
  denied: bool = False

  def as_dict(self):
    suffix = f' ×{self.count}' if self.count > 1 else ''
    row = {'state': self.state, 'text': self.text[:80-len(suffix)].rstrip() + suffix}
    if self.tag:
      row['tag'] = self.tag
    return row


def append_bullet(rows, row, *, outside=False):
  # A denial and a completed action both have wire state "done". Keep their
  # outcomes distinct even when their visible text or tool kind matches.
  if rows and rows[-1].denied == row.denied:
    last = rows[-1]
    same = (last.tag, last.text, last.state) == (row.tag, row.text, row.state)
    if same or (outside and last.kind == row.kind):
      last.count += row.count
      last.state = row.state
      return
  rows.append(row)


class WorkSteps:
  def __init__(self, text, guest):
    self.filter = PurposeFilter(text)
    self.guest = guest
    self.thought = self.notice = self.plan_active = None
    self.plan = []
    self.order = count()
    self.active = {}
    self.unresolved_commands = set()
    self.recently_finished = OrderedDict()
    self.finished_runs = []
    self.guest_prefix = deque(maxlen=12)
    self.guest_prefix_end = 0
    self.latest_thought = False

  def checked_purpose(self, source):
    # Shared text has no tool ID. Finishing a call does not reveal its command.
    return '' if self.unresolved_commands else self.filter.safe(source)

  def find(self, ident):
    return self.active.get(ident) or self.recently_finished.get(ident)

  def finish(self, ident, step, status):
    step.status = status
    self.active.pop(ident, None)
    self.recently_finished[ident] = step
    if len(self.recently_finished) <= 12:
      return
    _, step = self.recently_finished.popitem(last=False)

    # Completion order can differ from start order. Only consecutive, settled calls
    # may share a stored count. Active calls keep individual identities until they end.
    runs = self.finished_runs
    if self.guest:
      # Guest labels only depend on kind, state and the coarse outside-workspace marker.
      target = step.target if step.target == '<outside workspace>' else ''
      step = Step(step.kind, step.order, status=step.status, target=target)
    pos = bisect_left(runs, (step.order,))
    runs.insert(pos, (step.order, step, 1))
    for left in (pos, pos - 1):
      if 0 <= left < len(runs) - 1:
        start, first, length = runs[left]
        following_start, following, following_length = runs[left + 1]
        if start + length == following_start and first == following:
          runs[left] = (start, first, length + following_length)
          del runs[left + 1]
    # A contiguous guest prefix has its final labels. Fold it into visible rows
    # before trimming. Later owner-side command evidence can still change labels
    # and their fallback paths, so keep those source runs until turn end.
    if self.guest:
      folded = 0
      for start, first, length in runs:
        if start != self.guest_prefix_end:
          break
        self.append_step(self.guest_prefix, first, length)
        self.guest_prefix_end += length
        folded += 1
      del runs[:folded]

  def _apply_pending(self, step, ident):
    pending = self.filter.pending
    if not pending or step is None:
      return
    if self.filter.pending_id is None:
      self.filter.pending_id = ident
    elif self.filter.pending_id != ident:
      return
    if pending.get('failed'):
      # The failed call stays generic. Other calls keep the abstracts already checked.
      step.parse_failed = True
      step.command_checked = False
      step.command_label = ''
      step.program = ''
      step.intent = ''
      return
    step.parse_failed = False
    step.command_label = pending.get('label') or ''

  def consume(self, event):
    kind = event['kind']
    self.latest_thought = kind == 'activity.headline'
    if kind in ('activity.headline', 'activity.notice') and not self.guest:
      # Shared text has no tool id. Drop it while an unchecked call is active
      # so a later packet cannot reuse text from that window.
      if self.unresolved_commands:
        # Drop this update and the shared text it would replace. Neither can be reused.
        if kind == 'activity.headline':
          self.thought = None
        else:
          self.notice = None
        return
      # Keep the full sanitized line. A later secret still matches on emission.
      title = self.filter.sanitize(event['text'])
      if kind == 'activity.headline':
        self.thought = title
      else:
        self.notice = title
    elif kind == 'plan':
      if self.unresolved_commands and not self.guest:
        self.plan = []
        self.plan_active = None
        return
      self.plan = []
      self.plan_active = None
      states = {'pending':'pending', 'in_progress':'active', 'completed':'done'}
      for item in event['entries']:
        if not isinstance(item, dict) or not isinstance(item.get('status'), str):
          continue
        state = states.get(item['status'])
        label = None if self.guest else self.filter.sanitize(item.get('content'))
        if state and (self.guest or label):
          if len(self.plan) < 4:
            self.plan.append((state, label))
          if state == 'active' and not self.plan_active:
            self.plan_active = label
          if len(self.plan) == 4 and (self.guest or self.plan_active):
            break
    elif kind.startswith('tool.') or kind == 'approval.decided':
      ident = event.get('id')
      if not isinstance(ident, str) or not ident:
        return
      step = self.find(ident)
      if step and step.status == 'denied':
        return
      if kind == 'approval.decided' and event.get('denied'):
        tool = event.get('tool')
        if not isinstance(tool, str) or tool not in TOOL_KINDS:
          tool = step.kind if step else 'other'
        if step is None:
          step = Step(tool, next(self.order))
        if not self.guest:
          step.denial = (tool, POLICY_LABELS.get(event.get('policy'), 'current policy'))
        self.finish(ident, step, 'denied')
      elif step and step.status != 'active':
        return
      elif kind == 'tool.started':
        if step is None:
          step = Step(event['tool_kind'], next(self.order))
          self.active[ident] = step
        elif step.kind == 'other':
          step.kind = event['tool_kind']
        step.program = event.get('program', '')
        step.intent = event.get('intent', '')
        step.target = event.get('target', '')
        step.plan = self.plan_active or ''
        step.command_checked |= event.get('command_checked', False)
      elif step:
        if kind == 'tool.finished':
          self.finish(ident, step, 'done' if event['ok'] else 'failed')
        elif kind == 'tool.program' and step.kind in ('execute', 'other'):
          step.program = event['program']
        elif kind == 'tool.intent':
          if step.kind == 'other':
            step.kind = event.get('tool_kind', 'other')
          step.command_checked |= event.get('command_checked', False)
          if event['intent']:
            step.intent = event['intent']
      if step is not None and (kind.startswith('tool.') or kind == 'approval.decided'):
        if kind in ('tool.started', 'tool.program', 'tool.intent', 'tool.finished'):
          self._apply_pending(step, ident)
        if kind == 'tool.finished':
          self.filter.pending = None
        if step.status != 'active' or step.source_ready():
          self.unresolved_commands.discard(step.order)
        else:
          self.unresolved_commands.add(step.order)

  def describe(self, step):
    # Redact before the bullet is stored. A later secret still applies on replay.
    # Keep the full sanitized source. safe() is only the clipped display copy.
    if step.intent:
      step.intent = self.filter.sanitize(step.intent)
    if step.plan:
      step.plan = self.filter.sanitize(step.plan)
    if step.command_label:
      step.command_label = self.filter.sanitize(step.command_label)
    if step.status == 'denied':
      if step.denial:
        tool, policy = step.denial
        return tool, f'Permission denied ({policy})', ''
      return None, 'Permission denied', ''
    fallback = COARSE.get(step.kind, 'Used a tool')
    if self.guest or not step.source_ready():
      return None, fallback, ''
    tag = step.kind if step.kind in KINDS else None
    program = step.program
    if (step.kind == 'execute' and PROGRAM.fullmatch(program)
        and self.filter.visible_token(program) == program):
      tag = program
    target = step.target if step.kind in ('read', 'edit') and not step.target.endswith('…') else ''
    intent = self.filter.safe(step.intent)
    target_text = self.filter.safe(target) if target else ''
    plan = '' if self.unresolved_commands else self.filter.safe(step.plan)
    abstract = intent or target_text or plan
    label = abstract
    if not label and step.command_label and not self.guest:
      label = self.filter.safe(step.command_label)
    if not self.filter.useful(label):
      label = fallback
    # A bare section 14.1 kind label has no kind tag. An execute program tag stays
    # when the name passes the same redaction. Guests return before this point.
    if label == fallback and tag == step.kind:
      tag = None
    return tag, label, abstract

  def append_step(self, rows, step, count):
    tag, label, abstract = self.describe(step)
    state = 'active' if step.status == 'active' else 'done'
    if step.status == 'failed':
      label = label[:71].rstrip() + ' (failed)'
    location_only = step.status in ('active', 'done') and step.target == '<outside workspace>' and not abstract
    append_bullet(rows, Bullet(step.kind, tag, label, state, count, denied=step.status == 'denied'),
                  outside=location_only)
    return abstract

  def _resanitize(self):
    # The cache keeps the full line. Emission clips a separate copy, so a value
    # identified later still matches across the old 80-character cut.
    self.thought = self.filter.sanitize(self.thought) if self.thought else self.thought
    self.notice = self.filter.sanitize(self.notice) if self.notice else self.notice
    self.plan_active = self.filter.sanitize(self.plan_active) if self.plan_active else self.plan_active
    cleaned = []
    for state, item in self.plan:
      label = self.filter.sanitize(item) if item else ''
      if label:
        cleaned.append((state, label))
    self.plan = cleaned

  def packet(self):
    if not self.guest:
      self._resanitize()
    plan = []
    # append_bullet can extend the last prefix row; a packet must not change stored counts.
    steps = deque((replace(row) for row in self.guest_prefix), maxlen=12)
    for state, item in self.plan:
      label = 'Plan' if self.guest else self.checked_purpose(item)
      if label:
        append_bullet(plan, Bullet('plan', None if self.guest else 'plan', label, state))
    active = ((step, 1) for step in self.active.values())
    recent = sorted(self.recently_finished.values(), key=lambda step: step.order)
    settled = ((step, n) for _, step, n in self.finished_runs)
    for step, count in merge(settled, ((step, 1) for step in recent), active, key=lambda run: run[0].order):
      self.append_step(steps, step, count)
    rows = plan + list(steps)[-(12 - len(plan)):]
    header = '' if self.guest else self._header()
    return {'phase': 'working', 'summary': header or 'Working', 'bullets': [row.as_dict() for row in rows]}

  def _header(self):
    # A finished step never supplies the header. The newest active abstract wins.
    chosen = ''
    for step in self.active.values():
      if not step.source_ready():
        continue
      intent = self.filter.safe(step.intent)
      target = step.target if step.kind in ('read', 'edit') and not str(step.target).endswith('…') else ''
      target_text = self.filter.safe(target) if target else ''
      plan = '' if self.unresolved_commands else self.filter.safe(step.plan)
      abstract = self.filter.useful(intent or target_text or plan or step.command_label)
      if abstract:
        chosen = abstract
    if chosen:
      return chosen
    if self.unresolved_commands:
      return ''
    shared = self.checked_purpose(self.thought) or self.checked_purpose(self.notice) or self.checked_purpose(self.plan_active)
    if shared:
      return shared
    if self.latest_thought or any(step.kind == 'think' for step in self.active.values()):
      return 'Thinking'
    return ''
