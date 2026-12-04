"""Project ACP activity into the negotiated live-card format. All filtering is per turn."""

from collections import OrderedDict, deque
from dataclasses import dataclass
from itertools import chain
from pathlib import Path, PureWindowsPath
import re
import shlex
import unicodedata


PROGRAM = re.compile(r'[A-Za-z0-9._+-]{1,32}')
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
    if self.opaque:
      return
    cmd = raw.get('command', raw.get('CommandLine', raw.get('argv'))) if isinstance(raw, dict) else raw
    if cmd is None:
      return
    if isinstance(cmd, str):
      line = cmd.strip()
      args = WORDS.findall(line)[1:]
      try:
        args.extend(shlex.split(line)[1:])  # Include whole quoted arguments and escaped spaces.
      except ValueError:
        self.opaque = True
        return
    elif isinstance(cmd, list) and all(isinstance(s, str) for s in cmd):
      line = ' '.join(cmd)
      args = cmd[1:]
    else:
      self.opaque = True
      return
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
  status: str = 'active'
  program: str = ''
  intent: str = ''
  target: str = ''
  plan: str = ''


@dataclass
class Bullet:
  kind: str
  tag: str | None
  text: str
  state: str
  count: int = 1

  def as_dict(self):
    suffix = f' ×{self.count}' if self.count > 1 else ''
    row = {'state': self.state, 'text': self.text[:80-len(suffix)].rstrip() + suffix}
    if self.tag:
      row['tag'] = self.tag
    return row


def append_bullet(rows, row, *, outside=False):
  if rows:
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
    self.thought = self.notice = ''
    self.plan_active = ''
    self.plan = []
    self.recent = OrderedDict()
    self.earlier = deque(maxlen=12)

  def active_plan(self):
    return self.filter.safe(self.plan_active)

  def remember(self, ident, step):
    if not isinstance(ident, str) or not ident:
      return
    self.recent[ident] = step
    if len(self.recent) > 12:
      _, old = self.recent.popitem(last=False)
      if self.earlier and old == self.earlier[-1][0]:
        self.earlier[-1][1] += 1
      else:
        self.earlier.append([old, 1])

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
      self.plan_active = ''
      states = {'pending':'pending', 'in_progress':'active', 'completed':'done'}
      for item in event['entries']:
        if not isinstance(item, dict) or not isinstance(item.get('status'), str):
          continue
        state = states.get(item['status'])
        label = 'Plan' if self.guest else self.filter.safe(item.get('content'))
        if state and label:
          if len(self.plan) < 4:
            self.plan.append((state, label))
          if state == 'active' and not self.plan_active:
            self.plan_active = label
          if len(self.plan) == 4 and self.plan_active:
            break
    elif kind.startswith('tool.') or kind == 'approval.decided':
      ident = event.get('id')
      step = self.recent.get(ident)
      if step and step.status == 'denied':
        return
      if kind == 'approval.decided' and event.get('denied'):
        self.remember(ident, Step(event.get('tool') or 'other', 'denied'))
      elif kind == 'tool.started':
        self.remember(ident, Step(event['tool_kind'], program=event.get('program', ''),
                                  intent=event.get('intent', ''), target=event.get('target', ''),
                                  plan=self.active_plan()))
      elif step and step.status == 'active':
        if kind == 'tool.finished':
          step.status = 'done' if event['ok'] else 'failed'
        elif kind == 'tool.program' and step.kind == 'execute':
          step.program = event['program']
        elif kind == 'tool.intent' and event['intent']:
          step.intent = event['intent']

  def describe(self, step):
    if step.status == 'denied':
      return None, 'Permission denied', ''
    fallback = COARSE.get(step.kind, 'Used a tool')
    if self.guest:
      return None, fallback, ''
    tag = step.kind if step.kind in KINDS else None
    if step.kind == 'execute' and PROGRAM.fullmatch(step.program) and self.filter.text.clean(step.program) == step.program:
      tag = step.program
    target = step.target if step.kind in ('read', 'edit') and not step.target.endswith('…') else ''
    abstract = self.filter.safe(step.intent) or self.filter.safe(target) or self.filter.safe(step.plan)
    return tag, abstract or fallback, abstract

  def packet(self):
    plan = []
    steps = []
    latest = ''
    for state, item in self.plan:
      label = 'Plan' if self.guest else self.filter.safe(item)
      if label:
        append_bullet(plan, Bullet('plan', None if self.guest else 'plan', label, state))
    for step, count in chain(self.earlier, ((s, 1) for s in self.recent.values())):
      tag, label, abstract = self.describe(step)
      latest = abstract or latest
      state = 'active' if step.status == 'active' else 'done'
      if step.status == 'failed':
        label = label[:71].rstrip() + ' (failed)'
      append_bullet(steps, Bullet(step.kind, tag, label, state, count),
                    outside=step.target == '<outside workspace>' and not abstract)
    rows = plan + steps[-(12 - len(plan)):]
    header = '' if self.guest else (self.filter.safe(self.thought) or self.filter.safe(self.notice)
                                    or self.active_plan() or latest)
    return {'phase': 'working', 'summary': header or 'Working', 'bullets': [row.as_dict() for row in rows]}
