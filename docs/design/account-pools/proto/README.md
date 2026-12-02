# Task #97 prototype (captures only)

- `mock97.js` and `mock97.css` are injected into the live board by `shots97.py` (CSP bypassed in that headless browser only) to make the captures in `..`. The build writes the same rules in `app.css` and builds the nodes in `app.js`. It does not copy these files.
- Prototype-only parts the build drops:
  - `window.__t97x`, which stands in for the board fields the server doesn't send yet (§1.3 xii);
  - the client-side relabel of the second "Claude Max" (live `d63ca2c` still has `UNIQUE(provider, label)`);
  - the `renderAdmin` wrapper and the hidden `#inv-pool` stand-in.
- Run: `python3 -B docs/design/account-pools/proto/shots97.py <outdir>`. It needs the board test helpers in `server/tests/js` and a local Chrome.
