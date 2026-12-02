"""Task #97 mock-ups: a synthetic board (invented names and hosts), the read-only pool cards injected into live d63ca2c.

Usage: python3 -B shots97.py <outdir>. CSP is bypassed in this browser only so the mock CSS can be injected; the build puts the
same rules in app.css and builds the nodes in app.js.
"""
import json, sys, time
from pathlib import Path
REPO = str(Path(__file__).resolve().parents[4] / 'server')   # docs/design/account-pools/proto -> repo root
sys.path.insert(0, REPO + '/tests/js'); sys.path.insert(0, REPO)
from cdp import Chrome
import qa_shots
from qa_board import QAProxy, SeededBoard

HERE = Path(__file__).parent
OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
CSS = (HERE / 'mock97.css').read_text()
JS = (HERE / 'mock97.js').read_text()
NOW = time.time()


ST = {'model': 'Model A', 'busy': False, 'context_pct': 20}


def usage(*rows):
  return {'metrics': [dict(name=n, remaining_pct=r, used_pct=100 - r, resets_at=str(int(NOW + s)), **({'group': g} if g else {}))
                      for n, r, s, g in rows]}


def seed():
  b = SeededBoard(); o = b.owner
  mk = lambda prov, label, sub: o.call('POST', '/api/v1/admin/pools', {'provider': prov, 'label': label, 'subscription': sub})['id']
  pa, pb = mk('anthropic', 'Claude Max', 'Max 20x'), mk('anthropic', 'Claude Max 5x', 'Max 5x')
  pc, pd, pe = mk('openai', 'ChatGPT Pro', 'Pro'), mk('google', 'Google AI', None), mk('moonshot', 'Kimi Code', None)
  mac = {'os': 'macOS 26.2', 'arch': 'arm64', 'cpu_count': 10, 'mem_total_gb': 32, 'mem_used_gb': 14, 'mem_used_pct': 44}
  lin = {'os': 'Ubuntu 24.04', 'arch': 'x86_64', 'cpu_count': 32, 'mem_total_gb': 128, 'mem_used_gb': 51, 'mem_used_pct': 40}
  people = [('alder', 'Alder', 'atrium-mac', 'anthropic', pa, mac), ('cedar', 'Cedar', 'atrium-mac', 'anthropic', pa, mac),
            ('maple', 'Maple', 'forum-linux', 'anthropic', pa, lin), ('sorrel', 'Sorrel', 'atrium-mac', 'anthropic', pa, mac),
            ('hazel', 'Hazel', 'forum-linux', 'anthropic', pb, lin), ('quince', 'Quince', 'forum-linux', 'anthropic', pb, lin),
            ('juniper', 'Juniper', 'forum-linux', 'openai', pc, lin), ('rowan', 'Rowan', 'forum-linux', 'openai', pc, lin),
            ('birch', 'Birch', 'forum-linux', 'google', pd, lin), ('linden', 'Linden', 'atrium-mac', 'google', pd, mac),
            ('myrtle', 'Myrtle', 'forum-linux', 'google', pd, lin), ('laurel', 'Laurel', 'atrium-mac', 'moonshot', pe, mac),
            ('yarrow', 'Yarrow', 'forum-linux', 'xai', None, lin), ('willow', 'Willow', 'atrium-mac', 'openai', None, mac)]
  for handle, name, host, prov, pool, met in people:
    b.join(handle, name, host, prov, pool=pool, metrics=met, status={'model': 'Model A', 'busy': False, 'context_pct': 20})
  o.call('PUT', '/api/v1/admin/hosts/atrium-mac', {'display_name': 'Atrium Mac mini'})
  o.call('PUT', '/api/v1/admin/hosts/forum-linux', {'display_name': 'Forum workstation'})
  for pool, who in ((pa, 'alder'), (pb, 'hazel'), (pc, 'rowan'), (pd, 'birch'), (pe, 'laurel')):
    o.call('PATCH', f'/api/v1/admin/pools/{pool}', {'reporter_principal_id': b.ids[who]})
  b.checkin('alder', metrics=mac, status=ST, usage=usage(('5-hour window', 62, 2 * 3600 + 900, None), ('Weekly window', 81, 4 * 86400, None)))
  b.checkin('hazel', metrics=lin, status=ST, usage=usage(('5-hour window', 8, 47 * 60, None), ('Weekly window', 54, 2 * 86400, None)))
  b.checkin('rowan', metrics=lin, status=ST, usage=usage(('5-hour window', 37, 3 * 3600, None), ('Weekly window', 66, 5 * 86400, None)))
  b.checkin('birch', metrics=lin, status=ST, usage=usage(('Daily requests', 71, 9 * 3600, 'Gemini Pro'), ('Daily requests', 93, 9 * 3600, 'Gemini Flash')))
  b.checkin('laurel', metrics=mac, status=ST, usage=usage(('Weekly window', 45, 3 * 86400, None),))
  b.live.pop('rowan', None)   # Rowan stops checking in: offline, and the ChatGPT pool's report goes stale.
  with b.app.db.tx() as c:
    c.execute('UPDATE principals SET hold_reason=?, hold_since=? WHERE id=?', ('Quota hold', NOW - 1800, b.ids['quince']))
    c.execute('UPDATE presence SET online=0, last_checkin_at=? WHERE principal_id=?', (NOW - 2520, b.ids['rowan']))
    c.execute('UPDATE pools SET reported_at=? WHERE id=?', (NOW - 2520, pc))
    for pool, days in ((pa, 9), (pb, 3), (pc, 12), (pd, 6), (pe, 20)):
      c.execute('UPDATE pools SET created_at=? WHERE id=?', (NOW - days * 86400, pool))
  ids = b.ids
  extra = {'pools': {
    pa: {'created_by': ids['alder'], 'created_at': NOW - 9 * 86400},
    pb: {'label': 'Claude Max', 'created_by': ids['hazel'], 'created_at': NOW - 3 * 86400, 'members': {ids['quince']: {'held': True}}},
    pc: {'created_by': ids['juniper'], 'created_at': NOW - 12 * 86400},
    pd: {'created_by': ids['birch'], 'created_at': NOW - 6 * 86400},
    pe: {'detected': False, 'members': {ids['laurel']: {'detected': False}}}}}
  return b, extra


def page(proxy, w, h, theme, mobile=False):
  c = Chrome().open_page(w, h, mobile=mobile)
  c.send('Page.setBypassCSP', {'enabled': True})
  c.send('Emulation.setLocaleOverride', {'locale': 'en-GB'})
  c.navigate(proxy.base + '/')
  c.eval(qa_shots.HELPERS)
  c.wait_for("document.querySelectorAll('#roster .agent').length >= 10", timeout=20)
  c.eval(f"document.documentElement.dataset.theme = '{theme}'; true")
  return c


def open_pools(c, extra, offset=8):
  c.eval("__qa.tab('senate')"); time.sleep(1.4)
  c.eval("(() => { const st = document.createElement('style'); st.id = 't97-css'; st.textContent = " + json.dumps(CSS) +
         "; document.head.append(st); return true; })()")
  c.eval('window.__t97x = ' + json.dumps(extra) + '; true')
  c.eval(JS)
  c.eval('__t97.apply()'); time.sleep(0.5)
  # Mock only: the sidebar alert would name the relabelled pool by its server label, so it is left out of the captures.
  c.eval("(() => { document.querySelectorAll('.quota-alert').forEach((n) => n.remove()); return true; })()"); time.sleep(0.2)
  c.eval(f"(() => {{ const p = document.getElementById('pane-senate'); const e = document.getElementById('pools-title').closest('section');"
         f" p.scrollTop += e.getBoundingClientRect().top - p.getBoundingClientRect().top - {offset}; return true; }})()")
  time.sleep(0.4)
  # Mock-up hygiene: no real data directory in any capture.
  c.eval("(() => { for (const n of document.querySelectorAll('#storage *')) if (n.childElementCount === 0 && /^Data directory/.test(n.textContent || '')) n.textContent = 'Data directory: /var/lib/lyra/data'; return true; })()")


def measure(c):
  return c.eval("""(() => { const box = document.getElementById('pools'); const tiles = [...box.querySelectorAll('.pool-tile')];
    const cols = getComputedStyle(box).gridTemplateColumns.split(' ').length;
    const clipped = [...box.querySelectorAll('.clip')].filter((e) => e.scrollWidth > e.clientWidth + 1).map((e) => e.textContent);
    const over = [...box.querySelectorAll('*')].filter((e) => { const r = e.getBoundingClientRect(), b = box.getBoundingClientRect();
      return r.width && (r.right > b.right + 1 || r.left < b.left - 1); }).length;
    return { tiles: tiles.length, cols, clipped, overflow_nodes: over, hscroll: document.documentElement.scrollWidth > innerWidth + 1 }; })()""")


def main():
  b, extra = seed(); proxy = QAProxy(b); log = {}
  try:
    shots = [('ap-pools-1440-light', 1440, 1240, 'light', False, 8), ('ap-pools-1440-dark', 1440, 1240, 'dark', False, 8),
             ('ap-pools-390-light', 390, 844, 'light', True, 8), ('ap-pools-390-dark', 390, 844, 'dark', True, 8),
             ('ap-pools-390-more-light', 390, 844, 'light', True, -1250), ('ap-pools-1920-light', 1920, 1080, 'light', False, 8),
             ('ap-picker-1440-dark', 1440, 900, 'dark', False, 8)]
    for name, w, h, theme, mobile, offset in shots:
      c = page(proxy, w, h, theme, mobile)
      try:
        open_pools(c, extra, offset if offset > 0 else 8)
        if offset < 0:
          c.eval(f"(() => {{ document.getElementById('pane-senate').scrollTop += {-offset}; return true; }})()"); time.sleep(0.4)
        if name.startswith('ap-picker'):
          c.eval("(() => { const t = document.querySelectorAll('.pool-tile')[2].querySelector('.select-trigger'); t.focus(); t.click(); return true; })()")
          time.sleep(0.5)
        log[name] = {**measure(c), 'problems': c.console_problems()}
        c.screenshot(str(OUT / f'{name}.png'))
      finally:
        c.close()
    print(json.dumps(log, indent=1))
  finally:
    proxy.close(); b.close()


if __name__ == '__main__':
  main()
