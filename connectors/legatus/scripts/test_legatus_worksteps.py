"""Exercise Wave 1e through the ACP normalizer, turn reducer and actual publication boundary."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from legatuslib.events import Summary, ThoughtHeadline, normalize
from legatuslib.session import Session, LyraError


class WorkStepTests(unittest.TestCase):
  def setUp(self):
    tmp = tempfile.TemporaryDirectory()
    self.addCleanup(tmp.cleanup)
    self.workspace = Path(tmp.name).resolve()
    self.clock = 0
    self.start()

  def start(self, *, tagged=True, guest=False):
    self.s = Summary(clock=lambda: self.clock, workspace=self.workspace, tagged=tagged, guest=guest)
    self.thought = ThoughtHeadline()

  def update(self, update_type, **fields):
    raw = dict(fields, sessionUpdate=update_type)
    for event in normalize(raw, self.workspace, steps=self.s.steps, thought=self.thought):
      self.s.consume(event)

  def packet(self):
    self.clock += 3
    return self.s.progress()

  def tool(self, ident, kind, **fields):
    self.update('tool_call', toolCallId=ident, kind=kind, **fields)

  def test_sources_and_header_priority(self):
    self.update('plan', entries=[{'status':'in_progress', 'content':'Verify the fixtures'}])
    self.tool('r', 'read', title='Inspect the fixture', locations=[{'path':'fixtures/source.md'}],
              rawInput={'toolSummary':'Compare expected labels'})
    self.tool('e', 'edit', title='Fix the layout')
    self.tool('s', 'search')
    self.tool('x', 'execute', title='MUST STAY LOCAL', rawInput={'command':'/usr/bin/Grep pattern'})
    p = self.packet()
    self.assertEqual([(b['tag'],b['text']) for b in p['bullets']], [
      ('plan','Verify the fixtures'), ('read','Compare expected labels'), ('edit','Fix the layout'),
      ('search','Verify the fixtures'), ('Grep','Verify the fixtures')])
    self.assertEqual(p['summary'], 'Verify the fixtures')
    self.update('notice', title='Checking dependencies')
    self.assertEqual(self.packet()['summary'], 'Checking dependencies')
    self.update('agent_thought_chunk', messageId='a', content={'type':'text','text':'**Review the map**\nPRIVATE BODY'})
    self.assertEqual(self.packet()['summary'], 'Review the map')
    self.update('notice', title='Check the diagrams')
    self.assertIsNone(self.packet())  # An accepted thought still has priority.
    self.update('agent_thought_chunk', messageId='b', content={'type':'text','text':'not a headline'})
    self.assertEqual(self.packet()['summary'], 'Check the diagrams')
    self.update('notice', title='$PRIVATE')
    self.update('plan', entries=[])
    self.tool('r2','read',locations=[{'path':str(self.workspace/'note.md')}])
    self.tool('x2','execute',rawInput={'command':'git status'}, title='git status')
    self.tool('r3','read')
    p = self.packet()
    self.assertEqual(p['summary'], 'note.md')
    self.assertEqual([b['text'] for b in p['bullets'][-3:]], ['note.md','Ran a command','Read a file'])

  def test_purpose_filter_and_late_argument_updates(self):
    self.s.text.header_tag = '0123456789abcdef' * 2
    self.tool('x','execute',rawInput={'argv':['grep','PrivateNeedle','--key=ValueSecret','ab cd']})
    self.tool('r','read', rawInput={'toolSummary':'Echo PrivateNeedle'}, title='Inspect fixture metadata')
    self.assertEqual(self.packet()['bullets'][-1]['text'], 'Inspect fixture metadata')
    rejected = ['a'*81, 'echo PrivateNeedle', 'Print ValueSecret', 'Read ab cd', 'grep PrivateNeedle',
                '../private/x', '/unrecognized-root/name', r'C:\private\x', 'Review --token', ': shell',
                self.s.text.header_tag, 'file:///etc/passwd', 'https://example.test/key', 'bad\nlabel']
    rejected.extend('try ' + c + ' data' for c in '|;&$<>`')
    for label in rejected:
      with self.subTest(label=label):
        self.tool('r','read', title=label, locations=[{'path':'src/file.py'}])
        self.clock += 3
        self.assertEqual(self.s.steps.packet()['bullets'][-1], {'tag':'read','text':'src/file.py','state':'active'})
    self.tool('r','read',title='Raw input phrase',rawInput='Raw input phrase')
    self.assertEqual(self.packet()['bullets'][-1]['text'], 'Read a file')
    self.tool('z','execute', rawInput={'argv':['a'*33,'x']})
    self.assertNotIn('tag', self.packet()['bullets'][-1])

  def test_execute_requires_its_own_comparable_command(self):
    for missing in ({}, {'command': ''}, {'command': '   '}, {'argv': []}, {'argv': ['']}):
      with self.subTest(missing=missing):
        self.start()
        self.tool('first', 'execute', rawInput={'toolSummary': 'Inspect expected headings', **missing})
        p = self.packet()
        coarse = {'text': 'Ran a command', 'state': 'active'}
        self.assertEqual((p['summary'], p['bullets']), ('Working', [coarse]))
        self.tool('second', 'execute', rawInput={'argv': ['grep', 'FirstToken']})
        p = self.packet()
        self.assertEqual((p['summary'], p['bullets'][0]), ('Working', coarse))
        self.update('tool_call_update', toolCallId='first', rawInput={'argv': ['grep', 'SecondToken']})
        p = self.packet()
        self.assertEqual(p['bullets'][0], {'tag': 'grep', 'text': 'Inspect expected headings', 'state': 'active'})
        self.assertEqual(p['summary'], 'Inspect expected headings')

  def test_unfinished_steps_survive_display_eviction(self):
    for status in ('completed', 'failed'):
      with self.subTest(status=status):
        self.start()
        self.tool('r', 'read', title='Read the guide')
        self.packet()
        for i in range(12):
          self.tool(str(i), 'search', status='completed')
        self.assertEqual(self.packet()['bullets'], [
          {'tag': 'read', 'text': 'Read the guide', 'state': 'active'},
          {'tag': 'search', 'text': 'Searched ×12', 'state': 'done'}])
        self.update('tool_call_update', toolCallId='r', status=status)
        p = self.packet()
        self.assertIsNotNone(p, 'Completing the visible read must publish its new state')
        label = 'Read the guide' if status == 'completed' else 'Read the guide (failed)'
        self.assertEqual(p['bullets'][0], {'tag': 'read', 'text': label, 'state': 'done'})

  def test_unclassified_call_waits_for_its_source(self):
    self.update('tool_call', toolCallId='x', title='grep HiddenToken',
                rawInput={'toolSummary': 'Review HiddenToken'})
    p = self.packet()
    self.assertEqual((p['summary'], p['bullets']), ('Working', [{'text': 'Used a tool', 'state': 'active'}]))
    self.update('tool_call_update', toolCallId='x', kind='execute', rawInput='unstructured input')
    p = self.packet()
    self.assertEqual((p['summary'], p['bullets']), ('Working', [{'text': 'Ran a command', 'state': 'active'}]))
    self.update('tool_call_update', toolCallId='x', rawInput={'argv': ['grep', 'HiddenToken']}, status='completed')
    p = self.packet()
    self.assertEqual((p['summary'], p['bullets']), ('Working', [{'tag':'grep','text':'Ran a command','state':'done'}]))

  def test_shared_header_waits_for_each_unresolved_command(self):
    self.tool('a', 'execute')
    self.tool('b', 'execute')
    self.update('agent_thought_chunk', messageId='t', content={'type':'text','text':'**Check headings**\n'})
    self.assertEqual(self.packet()['summary'], 'Working')
    self.update('tool_call_update', toolCallId='b', rawInput={'argv':['cat', 'second.md']})
    self.assertEqual(self.packet()['summary'], 'Working')
    self.update('tool_call_update', toolCallId='a', rawInput={'argv':['cat', 'first.md']})
    self.assertEqual(self.packet()['summary'], 'Check headings')

  def test_collapsed_active_calls_finish_individually_in_start_order(self):
    for i in range(32):
      self.tool(str(i), 'search')
    self.assertEqual(self.packet()['bullets'], [{'tag':'search','text':'Searched ×32','state':'active'}])
    self.update('tool_call_update', toolCallId='1', status='failed')
    self.assertEqual(self.packet()['bullets'], [
      {'tag':'search','text':'Searched','state':'active'},
      {'tag':'search','text':'Searched (failed)','state':'done'},
      {'tag':'search','text':'Searched ×30','state':'active'}])
    for i in reversed(range(32)):
      if i != 1:
        self.update('tool_call_update', toolCallId=str(i), status='completed')
    self.assertEqual(self.packet()['bullets'], [
      {'tag':'search','text':'Searched','state':'done'},
      {'tag':'search','text':'Searched (failed)','state':'done'},
      {'tag':'search','text':'Searched ×30','state':'done'}])

  def test_guest_packets_and_legacy_server(self):
    for flagged in (True,False):
      self.start(guest=True, tagged=flagged)
      self.update('notice',title='Private headline')
      self.update('plan',entries=[{'status':'in_progress','content':'Private plan'}])
      self.tool('x','execute',rawInput={'command':'PrivateTool --private','toolSummary':'Private intent'})
      self.tool('r','read',locations=[{'path':'PrivateNote.md'}])
      self.update('agent_message_chunk',content={'type':'text','text':'Private answer text '})
      p = self.packet()
      self.assertEqual(p['summary'], 'Working')
      self.assertEqual([b['text'] for b in p['bullets']], ['Plan','Ran a command','Read a file'])
      self.assertNotIn('Private', str(p))
      self.assertTrue(all('tag' not in b for b in p['bullets']))
      self.s.consume({'kind': 'approval.decided', 'id': 'x', 'denied': True,
                      'tool': 'execute', 'policy': 'read_only'})
      self.assertEqual(self.packet()['bullets'][1], {'state': 'done', 'text': 'Permission denied'})
    self.start(tagged=False)
    self.tool('x','execute',rawInput={'command':'grep secret','toolSummary':'Find the heading'})
    self.assertEqual(self.packet()['bullets'], [{'state':'active','text':'Ran `grep`'}])

  def test_consecutive_runs_and_outside_targets(self):
    for i in range(20):
      self.tool(str(i),'read',status='completed',locations=[{'path':'../private/notes'}])
    self.tool('sep','search',status='completed')
    self.tool('after','read')
    self.tool('after2','read',status='completed')
    p = self.packet()
    self.assertEqual([b['text'] for b in p['bullets']], ['Read a file ×20','Searched','Read a file','Read a file'])
    self.assertEqual(p['summary'], 'Working')
    self.assertNotIn('outside workspace',str(p))
    self.start()
    for path in ('notes.md', '../private/notes.md'):
      self.tool(path, 'edit', status='completed', locations=[{'path': path}])
    self.assertEqual(self.packet()['bullets'], [{'tag': 'edit', 'state': 'done', 'text': 'notes.md ×2'}])

  def test_adjacent_denied_and_completed_edits_stay_separate(self):
    for guest in (False, True):
      for denied_first in (False, True):
        for denied_outside in (True, False):
          with self.subTest(guest=guest, denied_first=denied_first, denied_outside=denied_outside):
            self.start(guest=guest)
            expected = []
            for denied in (denied_first, not denied_first):
              outside = denied == denied_outside
              path = '../private/notes.md' if outside else 'notes.md'
              ident = 'denied' if denied else 'completed'
              self.tool(ident, 'edit', locations=[{'path': path}])
              if denied:
                self.s.consume({'kind': 'approval.decided', 'id': ident, 'tool': 'edit',
                                'denied': True, 'policy': 'read_only'})
                text = 'Permission denied' if guest else 'Permission denied (read-only)'
              else:
                self.update('tool_call_update', toolCallId=ident, status='completed')
                text = 'Edited a file' if guest or outside else 'notes.md'
              row = {'state': 'done', 'text': text}
              if not guest:
                row['tag'] = 'edit'
              expected.append(row)
            self.assertEqual(self.packet()['bullets'], expected)

  def test_completed_edit_with_denial_text_is_not_a_denial(self):
    label = 'Permission denied (read-only)'
    self.tool('completed', 'edit', status='completed', title=label)
    self.s.consume({'kind': 'approval.decided', 'id': 'denied', 'tool': 'edit',
                    'denied': True, 'policy': 'read_only'})
    row = {'tag': 'edit', 'state': 'done', 'text': label}
    self.assertEqual(self.packet()['bullets'], [row, row])

  def test_distinct_reads_collapse_by_audience_before_the_display_limit(self):
    paths = [f'chapters/chapter-{i:02}.md' for i in range(32)]
    for guest in (True, False):
      for interleaved in (False, True):
        with self.subTest(guest=guest, interleaved=interleaved):
          self.start(guest=guest)
          for i, path in enumerate(paths):
            self.tool(str(i), 'read', status='in_progress' if interleaved else 'completed',
                      locations=[{'path':path}])
          if interleaved:
            for i in [*range(0, 32, 2), *range(1, 32, 2)]:
              self.update('tool_call_update', toolCallId=str(i), status='completed')
          p = self.packet()
          if guest:
            self.assertEqual(p, {'phase':'working', 'summary':'Working',
                                 'bullets':[{'text':'Read a file ×32','state':'done'}]})
          else:
            self.assertEqual(p['bullets'], [{'tag':'read','text':path,'state':'done'} for path in paths[-12:]])
            self.assertEqual(p['summary'], paths[-1])

  def test_unseen_command_blocks_shared_text_through_turn_end_only(self):
    self.update('plan', entries=[{'content':'Earlier plan', 'status':'in_progress'}])
    self.tool('r', 'read')  # The active plan also supplies this step's fallback.
    self.assertEqual(self.packet()['summary'], 'Earlier plan')
    self.tool('x', 'execute', status='failed')
    for i in range(32):
      self.tool(str(i), 'search', status='completed')
    self.update('notice', title='Later notice')
    p = self.packet()
    self.assertEqual(p['summary'], 'Working')
    self.assertNotIn('Earlier plan', str(p))
    self.assertNotIn('Later notice', str(p))
    self.s.consume({'kind':'turn.started'})
    self.update('notice', title='A fresh turn')
    self.assertEqual(self.packet()['summary'], 'A fresh turn')

  def test_owner_rechecks_collapsed_rows_after_new_command_evidence(self):
    paths = [f'chapter-{i:02}.md' for i in range(32)]
    for i, path in enumerate(paths):
      self.tool(str(i), 'read', status='completed', title='Review chapters', locations=[{'path':path}])
    self.assertEqual(self.packet()['bullets'], [{'tag':'read','text':'Review chapters ×32','state':'done'}])
    self.tool('next', 'execute', status='completed', rawInput={'command':'grep chapters'})
    p = self.packet()
    self.assertEqual(p['bullets'][:-1], [{'tag':'read','text':path,'state':'done'} for path in paths[-11:]])
    self.assertNotIn('Review chapters', str(p))

  def test_422_retries_exactly_once_and_only_for_rejected_tags(self):
    session = Session.__new__(Session)
    session.client = Mock()
    err = LyraError(422, 'bad_progress')
    items = [{'state':'done','text':'Check links','tag':'grep'},{'state':'active','text':'Review'}]
    plain = [dict(state=b['state'], text=b['text']) for b in items]
    session.client.progress.side_effect = [err, {}]
    with self.assertLogs('legatuslib.session',level='WARNING'):
      session.publish_progress(7,'Checking',items)
    self.assertEqual([c.args for c in session.client.progress.call_args_list],
                     [(7,'working','Checking',items),(7,'working','Checking',plain)])
    for exc, bullets, count in [(err,items,2),(err,plain,1),(LyraError(403,'not_member'),items,1)]:
      session.client.progress.reset_mock()
      session.client.progress.side_effect = exc
      with self.assertRaises(LyraError):
        session.publish_progress(7,'Checking',bullets)
      self.assertEqual(session.client.progress.call_count,count)
