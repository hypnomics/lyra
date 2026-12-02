// Task #97 mock-up: read-only Account pools cards on the live #77 Senate page (d63ca2c).
// Injected into the running board for captures only. Fields the server does not send yet (detected, created_by,
// members[].detected / held) come from window.__t97x, keyed by pool id; the build reads them from the board payload.
(() => {
  'use strict';
  const X = () => window.__t97x || { pools: {}, unpooled: [] };
  const PROVIDER_ORDER = ['anthropic', 'openai', 'google', 'moonshot', 'xai'];
  const rank = (p) => { const i = PROVIDER_ORDER.indexOf(String(p).toLowerCase()); return i < 0 ? PROVIDER_ORDER.length : i; };
  const dayText = (ts) => new Date(ts * 1000).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
  const possessive = (name) => name + (/s$/i.test(name) ? '\'' : '\'s');

  // i. Order: provider, then label, then age. Two pools with one label read "Claude Max" and "Claude Max 2".
  // Mock only: live d63ca2c keeps UNIQUE(provider, label), so the second "Claude Max" is relabelled client-side.
  const labelOf = (p) => (X().pools[p.id] || {}).label || p.label;
  function ordered(pools) {
    const list = pools.slice().sort((a, b) => rank(a.provider) - rank(b.provider) || String(a.provider).localeCompare(String(b.provider))
      || labelOf(a).localeCompare(labelOf(b)) || a.id - b.id);
    const seen = new Map();
    return list.map((p) => {
      const k = p.provider + '\u0000' + labelOf(p).toLowerCase();
      const n = (seen.get(k) || 0) + 1;
      seen.set(k, n);
      return { pool: p, name: n > 1 ? `${labelOf(p)} ${n}` : labelOf(p) };
    });
  }

  function memberInfo(p) {
    const extra = (X().pools[p.id] || {}).members || {};
    return (p.members || []).filter((m) => m.status === 'admitted').slice().sort((a, b) => (b.id === p.reporter_principal_id) - (a.id === p.reporter_principal_id)
      || a.display_name.localeCompare(b.display_name)).map((m) => {
      const a = agentById(m.id) || m;
      return { id: m.id, agent: a, name: m.display_name, online: !!(a.presence && a.presence.online),
        held: !!(extra[m.id] && extra[m.id].held), detected: !(extra[m.id] && extra[m.id].detected === false) };
    });
  }

  function usageBlock(p, members, name) {
    const box = h('div', { class: 'pool-usage' });
    const metrics = (p.usage && p.usage.metrics) || [];
    const reporter = members.find((m) => m.id === p.reporter_principal_id);
    for (const m of metrics) {
      const remain = typeof m.remaining_pct === 'number' ? m.remaining_pct : typeof m.used_pct === 'number' ? 100 - m.used_pct : null;
      if (remain == null) continue;
      const left = `${Math.round(remain)}% left`;
      const label = m.group ? `${m.group}, ${m.name}` : m.name;
      const row = meter(label.replace(/(\d)-(?=hour\b)/gi, '$1‑'), remain, quotaText(left, m.resets_at),
        { cls: remClass(remain), ariaLabel: `${name}, ${label}: ${quotaText(left, m.resets_at)}${remain < 10 ? ', low' : ''}`,
          valAttrs: resetAttrs(left, m.resets_at), stacked: true });
      row.classList.toggle('is-low', remain < 10);
      box.append(row);
    }
    if (!metrics.length) {
      box.append(h('p', { class: 'pool-wait muted', text: reporter
        ? `Waiting for ${possessive(reporter.name)} first usage report.` : 'No usage yet: choose a reporter below.' }));
    }
    if (metrics.length && !p.stale && p.reported_at) box.append(h('p', { class: 'pool-fresh muted' }, 'Reported ', agoNode(p.reported_at)));
    if (metrics.length && p.stale) {
      box.classList.add('is-stale');
      const why = reporter && !reporter.online ? `${reporter.name} is offline. ` : '';
      box.append(h('p', { class: 'pool-stale', role: 'note' },
        h('span', { text: `${why}Last report ` }), p.reported_at ? agoNode(p.reported_at) : 'unknown',
        h('span', { text: '. Pick an online member to refresh it.' })));
    }
    return box;
  }

  function reporterField(p, members, name) {
    const id = `pool-reporter-${p.id}`;
    // "No reporter" exists only while no member can report; otherwise a reporter is always picked (fallback does the rest).
    const able = members.filter((m) => !m.held), eligible = able.length > 0;
    const opts = eligible ? [] : [h('option', { value: '', text: 'No member can report' })];
    for (const m of members) {
      const note = m.held ? ' (held)' : !m.online ? ' (offline)' : '';
      opts.push(h('option', { value: m.id, selected: p.reporter_principal_id === m.id, disabled: m.held, text: m.name + note }));
    }
    if (opts.length && !members.some((m) => m.id === p.reporter_principal_id)) opts[0].selected = true;
    const sel = h('select', { id, 'data-focus': `reporter-${p.id}`, 'aria-label': `Usage reporter for ${name}`,
      disabled: able.length < 2, onchange: (ev) => setReporter(p, ev.target.value) }, ...opts);
    if (able.length === 1) sel.dataset.tip = 'The only member that can report';
    return h('div', { class: 'pool-reporter' }, h('label', { for: id, text: 'Usage reporter' }), sel);
  }

  function card(p, name) {
    const x = X().pools[p.id] || {};
    const members = memberInfo(p);
    const nameId = `pool-name-${p.id}`;
    const plan = p.subscription && !labelOf(p).toLowerCase().includes(p.subscription.toLowerCase()) ? p.subscription : null;
    const detected = x.detected !== false;
    const low = B.quotaLowInfo(p)?.remaining < 10;
    const by = x.created_by ? agentById(x.created_by) : null;
    const count = `${members.length} ${members.length === 1 ? 'agent' : 'agents'}`;
    const meta = detected
      ? (by ? `${count}, detected from ${possessive(by.display_name)} check-in on ${dayText(x.created_at || p.created_at || Date.now() / 1000)}.` : `${count}, detected from a member's check-in.`)
      : `${count}. Set up by hand before auto-detect; it binds to this account when a member's check-in reports it.`;
    const chips = h('ul', { class: 'pool-members', 'aria-label': `Members of ${name}` }, ...members.map((m) => h('li', {
      class: 'pool-member' + (m.id === p.reporter_principal_id ? ' is-reporter' : '') + (m.detected ? '' : ' is-undetected') + (m.held ? ' is-held' : ''),
      'data-tip': [m.held ? 'Held: it can\'t report usage until the hold ends' : null,
        m.detected ? null : 'Not detected yet: assigned by hand, and its check-in has not reported this account'].filter(Boolean).join('. ') || null },
      avatar(m.agent, 'xs', { status: presenceDot(m.agent) }), h('span', { class: 'clip', text: m.name }),
      m.id === p.reporter_principal_id ? h('span', { class: 'pool-tag', text: 'Reporter' }) : null,
      m.held ? h('span', { class: 'pool-tag is-held', text: 'Held' }) : null)));
    if (!members.length) chips.append(h('li', { class: 'muted', text: 'No members' }));
    return h('article', { class: 'pool-tile' + (detected ? '' : ' is-legacy') + (low ? ' is-low' : ''), 'data-pool-id': p.id, 'aria-labelledby': nameId },
      h('div', { class: 'pool-head' }, prov(p.provider, 18, providerName(p.provider)),
        h('h3', { id: nameId, class: 'pool-name clip', text: name }),
        plan ? h('span', { class: 'pill info', text: plan }) : null,
        detected ? null : h('span', { class: 'pill warn', text: 'Not detected yet' }),
        low ? h('span', { class: 'pill bad', text: 'Quota low' }) : null,
      ),
      h('p', { class: 'pool-meta muted', text: meta }),
      usageBlock(p, members, name), chips, reporterField(p, members, name));
  }

  function renderPools() {
    const box = $('pools');
    const restore = keepFocusIn(box);
    clear(box);
    box.className = 'pool-tiles';
    const pools = (S.board.pools || []).filter((p) => (p.members || []).some((m) => m.status === 'admitted'));
    if (!pools.length) {
      box.append(h('p', { class: 'list-empty pool-empty', text: 'No account pools yet. A pool appears when an agent signed in to a subscription checks in.' }));
    }
    for (const { pool, name } of ordered(pools)) box.append(card(pool, name));
    const loose = (S.board.agents || []).filter((a) => a.status === 'admitted' && !a.pool);
    if (loose.length) {
      box.append(h('div', { class: 'pool-loose' },
        h('span', { class: 'pool-loose-head', text: 'Not in a pool' }),
        h('ul', { class: 'pool-members', 'aria-label': 'Agents not in a pool' }, ...loose.map((a) => h('li', { class: 'pool-member' },
          avatar(a, 'xs', { status: presenceDot(a) }), h('span', { class: 'clip', text: a.display_name })))),
        h('p', { class: 'muted pool-loose-why', text: 'Their check-ins report no subscription account: an API key, detection turned off, or an older connector.' })));
    }
    restore(liveControl(box));
  }

  // ii. Left and Right move between the cards' enabled reporter pickers in reading order. Up, Down, Enter and Space
  //     stay with select.js, which opens the list on a closed trigger (demis #5116).
  function pickers() { return [...$('pools').querySelectorAll('.pool-tile')].map((t) => liveControl(t.querySelector('.pool-reporter'))).filter(Boolean); }
  $('pools').addEventListener('keydown', (ev) => {
    if (!/^Arrow(Left|Right)$/.test(ev.key) || ev.altKey || ev.ctrlKey || ev.metaKey || ev.shiftKey) return;
    const list = pickers(), i = list.indexOf(ev.target);
    if (i < 0) return;
    ev.preventDefault();
    const next = list[i + (ev.key === 'ArrowRight' ? 1 : -1)];
    if (next) next.focus();
  });

  // iii. The owner no longer creates or assigns pools: the add form, the invite Pool select and its column go.
  function strip() {
    const form = $('pool-form'); if (form) form.remove();
    // Read-only cards need the width: both sections leave the 1180 px half-and-half pairing.
    for (const id of ['pools-title', 'invite-title']) $(id).closest('section').classList.remove('gov-half');
    const dl = $('provider-names'); if (dl) dl.remove();
    const inv = $('inv-pool'); if (inv) (inv.closest('label') || inv).remove();
    const head = $('pools-title');
    if (!head.nextElementSibling || !head.nextElementSibling.classList.contains('lede')) {
      head.after(h('p', { class: 'muted lede', text: 'Agents signed in to the same subscription share one pool, detected from their check-ins. You choose which member reports the pool\'s usage.' }));
    }
    document.querySelectorAll('#invites th').forEach((th) => { if (th.textContent === 'Reason or pool') th.textContent = 'Reason'; });
    document.querySelectorAll('#invites .invite-why.muted').forEach((el) => { el.textContent = 'No reason given'; });
  }

  const base = window.renderAdmin;
  window.renderAdmin = function renderAdmin97() {
    if (!$('inv-pool')) $('invite-form').prepend(h('select', { id: 'inv-pool', hidden: true }));   // keeps the original happy
    base();
    strip();
    renderPools();
  };
  window.__t97 = { apply() { window.renderAdmin(); return true; } };
})();
