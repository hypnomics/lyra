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
WORDS = re.compile(r"""[^\s"'()`|;&<>,=\[\]{}]+""")


class PurposeFilter:
  """Keep raw command material out of tool descriptions, plan entries and headers alike."""
  def __init__(self, text):
    self.text = text
    self.blocked = set()
    self.opaque = False

  def command(self, raw):
    """Record comparable tokens and report whether this update supplied a usable command."""
    if self.opaque:
      return False
    cmd = raw.get('command', raw.get('CommandLine', raw.get('argv'))) if isinstance(raw, dict) else raw
    if cmd is None:
      return False
    if isinstance(cmd, str):
      line = cmd.strip()
      args = WORDS.findall(line)[1:]
      try:
        words = shlex.split(line)
      except ValueError:
        self.opaque = True
        return False
      if not words or not words[0].strip():
        return False
      args.extend(words[1:])  # Include whole quoted arguments and escaped spaces.
    elif isinstance(cmd, list) and all(isinstance(s, str) for s in cmd):
      if not cmd or not cmd[0].strip():
        return False
      line = ' '.join(cmd)
      args = cmd[1:]
    else:
      self.opaque = True
      return False
    # Keep only local comparisons that can match an 80-character candidate.
    if 0 < len(line) <= 80:
      self.blocked.add(line.casefold())
    for arg in args:
      for part in [arg, *WORDS.findall(arg)]:
        if 3 < len(part) <= 80:
          self.blocked.add(part.casefold())
      if len(self.blocked) > 2048:
        break
    if len(self.blocked) > 2048:
      self.opaque = True
      self.blocked.clear()
    return not self.opaque

  def safe(self, value):
    if self.opaque or not isinstance(value, str) or not value or len(value) > 4096:
      return ''
    if any(unicodedata.category(c) in ('Cc', 'Cf', 'Cs', 'Zl', 'Zp') for c in value):
      return ''
    line = self.text.clean(value).strip()
    if not line or len(line) > 80 or line.startswith(':') or any(c in line for c in '|;&$<>`'):
      return ''
    folded, original = line.casefold(), value.casefold()
    if any(token in folded or token in original for token in self.blocked):
      return ''
    # Check quoted paths as a whole as well as individual words. Resolve relative
    # paths against the workspace so a symlink cannot disguise an outside target.
    if re.search(r'(?:^|[^\w])(?:[A-Za-z]:|\w+:/{1,2})', line):
      return ''
    words = WORDS.findall(line.replace(':', ' ')) + re.findall(r"""["']([^"']+)["']""", line)
    for word in words:
      if word.startswith(('-', '~', '/', '\\')) or PureWindowsPath(word).drive or '://' in word:
        return ''
      if '/' in word or '\\' in word or '.' in word or (self.text.root / word).is_symlink():
        try:
          path = Path(word.replace('\\', '/'))
          (self.text.root / path).resolve().relative_to(self.text.root)
        except (ValueError, OSError, RuntimeError):
          return ''
    return line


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
  denial: tuple[str, str] | None = None

  def source_ready(self):
    return self.kind not in ('execute', 'other') or self.command_checked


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

  def consume(self, event):
    kind = event['kind']
    if kind in ('activity.headline', 'activity.notice') and not self.guest:
      title = self.filter.safe(event['text'])
      if kind == 'activity.headline':
        self.thought = title
      else:
        self.notice = title
    elif kind == 'plan':
      self.plan = []
      self.plan_active = None
      states = {'pending':'pending', 'in_progress':'active', 'completed':'done'}
      for item in event['entries']:
        if not isinstance(item, dict) or not isinstance(item.get('status'), str):
          continue
        state = states.get(item['status'])
        label = None if self.guest else self.filter.safe(item.get('content'))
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
      if step is not None:
        if step.source_ready():
          self.unresolved_commands.discard(step.order)
        else:
          self.unresolved_commands.add(step.order)

  def describe(self, step):
    if step.status == 'denied':
      if step.denial:
        tool, policy = step.denial
        return tool, f'Permission denied ({policy})', ''
      return None, 'Permission denied', ''
    fallback = COARSE.get(step.kind, 'Used a tool')
    if self.guest or not step.source_ready():
      return None, fallback, ''
    tag = step.kind if step.kind in KINDS else None
    if step.kind == 'execute' and PROGRAM.fullmatch(step.program) and self.filter.text.clean(step.program) == step.program:
      tag = step.program
    target = step.target if step.kind in ('read', 'edit') and not step.target.endswith('…') else ''
    abstract = self.filter.safe(step.intent) or self.filter.safe(target) or self.checked_purpose(step.plan)
    return tag, abstract or fallback, abstract

  def append_step(self, rows, step, count):
    tag, label, abstract = self.describe(step)
    state = 'active' if step.status == 'active' else 'done'
    if step.status == 'failed':
      label = label[:71].rstrip() + ' (failed)'
    location_only = step.status in ('active', 'done') and step.target == '<outside workspace>' and not abstract
    append_bullet(rows, Bullet(step.kind, tag, label, state, count, denied=step.status == 'denied'),
                  outside=location_only)
    return abstract

  def packet(self):
    plan = []
    # append_bullet can extend the last prefix row; a packet must not change stored counts.
    steps = deque((replace(row) for row in self.guest_prefix), maxlen=12)
    latest = ''
    for state, item in self.plan:
      label = 'Plan' if self.guest else self.checked_purpose(item)
      if label:
        append_bullet(plan, Bullet('plan', None if self.guest else 'plan', label, state))
    active = ((step, 1) for step in self.active.values())
    recent = sorted(self.recently_finished.values(), key=lambda step: step.order)
    settled = ((step, n) for _, step, n in self.finished_runs)
    for step, count in merge(settled, ((step, 1) for step in recent), active, key=lambda run: run[0].order):
      latest = self.append_step(steps, step, count) or latest
    rows = plan + list(steps)[-(12 - len(plan)):]
    header = '' if self.guest else (self.checked_purpose(self.thought) or self.checked_purpose(self.notice)
                                    or self.checked_purpose(self.plan_active) or latest)
    return {'phase': 'working', 'summary': header or 'Working', 'bullets': [row.as_dict() for row in rows]}
