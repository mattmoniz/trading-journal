"""Research Lab query sidecar (P2, docs/RESEARCH_LAB_DESIGN_20261204.md v2 section 2). Serves the nightly store (scratch/lab/store,
built by scripts/lab/build_store.py) on 127.0.0.1:3009 with DuckDB, read-only. Express proxies /api/lab/q/* to it (server/routes/lab.js).
Runs as the systemd user unit lab-query.service (MemoryMax 1500M, Nice 10), separate from the app server's lifecycle (dw-001).
Guardrails it keeps (the store already holds no SEALED rows and nulls BLIND outcomes):
  * P2 serves prices, IV, COT and COUNTS only. P4 adds ONE outcome statistic path, /explore (scripts/lab/explore_run.py): it logs every
    run as a Lab trial before reading any price move (hr-023), runs one at a time, and caches per store build (a repeat is not a new look).
  * every request is bounded (row caps, date-validated parameters, no free SQL).
Endpoints: /health  /meta  /bars?root=NQ&grain=1d|4h|1h&from=YYYY-MM-DD&to=...  /iv?symbol=VIX&from&to  /cot?series=NQ_CONSOL&from&to
  /va?root=NQ&from&to (no vault rows)  /fires/counts  /factors  /explore?root=NQ&factor=vix_level[&domain=setups_recent&family=VALUE_FADE]
  /strategy?factor=vix_level&mode=skip|take_only&buckets=High third[|...]&scope=ALL
Usage: scratch/.venv/bin/python -I scripts/lab/lab_query.py [--port 3009] [--selftest]"""
import json
import os
import re
import resource
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import duckdb

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
STORE = os.path.join(ROOT, 'scratch', 'lab', 'store')
ROOTS = {'NQ', 'ES', 'RTY', 'ZN', '6E', 'VX'}
GRAINS = {'1d': ('bars_1d', 'trade_date'), '4h': ('bars_4h', 'start_utc'), '1h': ('bars_1h', 'hour_utc')}
MAX_ROWS = 6000
VAULT_NOTE = {'NQ': '2016-09-09', 'ES': '2016-09-09'}
DATE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
_local = threading.local()
_started = time.time()


def con():
    c = getattr(_local, 'con', None)
    if c is None:
        c = duckdb.connect(database=':memory:')
        c.execute("SET memory_limit='512MB'; SET threads=2")
        _local.con = c
    return c


def manifest():
    with open(os.path.join(STORE, 'manifest.json')) as f:
        return json.load(f)


def tbl(name):
    return os.path.join(STORE, f'{name}.parquet').replace("'", "''")


def dates(q):
    a, b = q.get('from', ['1990-01-01'])[0], q.get('to', ['2100-01-01'])[0]
    if not (DATE.match(a) and DATE.match(b)):
        raise ValueError('from / to must be YYYY-MM-DD')
    return a, b


def rows_json(cur, cap=MAX_ROWS):
    cols = [d[0] for d in cur.description]
    rows = cur.fetchmany(cap + 1)
    out = []
    for r in rows[:cap]:
        out.append({k: (v.isoformat() if hasattr(v, 'isoformat') else v) for k, v in zip(cols, r)})
    return {'columns': cols, 'rows': out, 'truncated': len(rows) > cap}


def bars(q):
    root = q.get('root', ['NQ'])[0].upper()
    grain = q.get('grain', ['1d'])[0]
    if root not in ROOTS or grain not in GRAINS:
        raise ValueError('root must be one of %s; grain one of 1d / 4h / 1h' % sorted(ROOTS))
    a, b = dates(q)
    t, tcol = GRAINS[grain]
    cols = 'trade_date, open, high, low, close, volume, win' + (', start_utc' if grain == '4h' else ', hour_utc' if grain == '1h' else '')
    cur = con().execute(f"SELECT {cols} FROM '{tbl(t)}' WHERE root = ? AND trade_date BETWEEN CAST(? AS DATE) AND CAST(? AS DATE) ORDER BY {tcol}", [root, a, b])
    out = rows_json(cur)
    out.update({'root': root, 'grain': grain, 'note': 'SEALED 2025-05-17..2026-06-14 is not in the store (gap by design)'})
    return out


def iv(q):
    sym = q.get('symbol', ['VIX'])[0].upper()
    if not re.match(r'^[A-Z0-9]{2,8}$', sym):
        raise ValueError('bad symbol')
    a, b = dates(q)
    return rows_json(con().execute(f"SELECT trade_date, open, high, low, close, win FROM '{tbl('iv_daily')}' WHERE symbol = ? AND trade_date BETWEEN CAST(? AS DATE) AND CAST(? AS DATE) ORDER BY trade_date", [sym, a, b]))


def cot(q):
    """Weekly CFTC TFF net positions as % of open interest, placed at the date the report was AVAILABLE (as_of + 7 d, causal)."""
    series = q.get('series', ['NQ_CONSOL'])[0].upper()
    if not re.match(r'^[A-Z0-9_]{1,12}$', series):
        raise ValueError('bad series')
    a, b = dates(q)
    return rows_json(con().execute(f"""SELECT avail_date, as_of_date,
        100.0 * (Dealer_Positions_Long_All - Dealer_Positions_Short_All) / NULLIF(Open_Interest_All, 0) AS dealer_net_pct,
        100.0 * (Asset_Mgr_Positions_Long_All - Asset_Mgr_Positions_Short_All) / NULLIF(Open_Interest_All, 0) AS asset_mgr_net_pct,
        100.0 * (Lev_Money_Positions_Long_All - Lev_Money_Positions_Short_All) / NULLIF(Open_Interest_All, 0) AS lev_money_net_pct,
        Open_Interest_All AS open_interest, win
        FROM '{tbl('cot')}' WHERE upper(series) = ? AND avail_date BETWEEN CAST(? AS DATE) AND CAST(? AS DATE) ORDER BY avail_date""", [series, a, b]))


def va(q):
    """4-hour value area / POC migration (scripts/lab/build_va4h.py; UNTESTED factor). VAULT rows are never served (design v2 5.1: no
    factor overlays on the vault until a topic's vault is spent)."""
    root = q.get('root', ['NQ'])[0].upper()
    if root not in ('NQ', 'ES'):
        raise ValueError('the 4-hour value area exists for NQ and ES only')
    a, b = dates(q)
    out = rows_json(con().execute(f"""SELECT trade_date, block, start_utc, known_at_utc, poc, vah, val, close, migration, acceptance, n_min, win
        FROM '{tbl('va_4h')}' WHERE root = ? AND win <> 'VAULT' AND trade_date BETWEEN CAST(? AS DATE) AND CAST(? AS DATE) ORDER BY start_utc""", [root, a, b]))
    out['note'] = 'Vault years (before %s) are not shown: no factor overlays on the vault (design v2 5.1).' % VAULT_NOTE.get(root, '?')
    return out


def fire_counts(q):
    cur = con().execute(f"""SELECT setup_type, session, count(*) AS fires, count(*) FILTER (WHERE is_cluster_primary) AS primaries,
        count(*) FILTER (WHERE blind) AS blind, min(session_date) AS first, max(session_date) AS last
        FROM '{tbl('fires')}' GROUP BY 1, 2 ORDER BY fires DESC""")
    return rows_json(cur, cap=2000)


def health(q):
    m = manifest()
    return {'ok': True, 'build_id': m.get('build_id'), 'built_at': m.get('built_at'), 'uptime_s': round(time.time() - _started),
            'max_rss_mb': round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)}


_explore_lock = threading.Lock()
_explore_cache = {}


def factors(q):
    """The Factor Explorer's offer: scripts/lab/factors.json through the fail-closed guard (mask dates from the blind registry)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import factor_guard as FG
    import explore_engine as E
    return {'factors': [{'id': k, 'label': v['label'], 'role': v['role'], 'domains': v['domains'], 'mask_from': v['mask_from'], 'source': v['source'], 'pending': v.get('explorerPending'),
                         'buckets': E.CATEGORY_LABELS.get(k, E.THIRDS)}
                        for k, v in FG.load_factors().items()], 'roots': ['NQ', 'ES'], 'families': list(E.FAMILIES)}


def explore(q):
    root = q.get('root', ['NQ'])[0].upper()
    factor = q.get('factor', [''])[0]
    domain = q.get('domain', ['market_explore'])[0]
    family = q.get('family', ['ALL'])[0].upper()
    if root not in ('NQ', 'ES') or not re.match(r'^[a-z0-9_]{1,40}$', factor):
        raise ValueError('root must be NQ or ES and factor a registry id')
    if domain not in ('market_explore', 'setups_recent') or not re.match(r'^[A-Z_]{1,40}$', family):
        raise ValueError('domain must be market_explore or setups_recent and family a bet class')
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import explore_engine as E
    import explore_run as R
    key = (manifest().get('build_id'), root, factor, domain, family if domain == 'setups_recent' else '')
    with _explore_lock:                                     # one run at a time: bounded memory under MemoryMax
        if key in _explore_cache:
            return {**_explore_cache[key], 'cached': True}
        try:
            out = R.run(root, factor, domain, family=family)
        except E.Unavailable as e:
            raise ValueError(str(e))
        if len(_explore_cache) > 64:
            _explore_cache.clear()
        _explore_cache[key] = out
        return {**out, 'cached': False}


def strategy(q):
    """P5 Strategy Builder: B0 + one factor skip rule, replayed with the tournament's simulate_book (scripts/lab/strategy_run.py)."""
    factor = q.get('factor', [''])[0]
    mode = q.get('mode', ['skip'])[0]
    scope = q.get('scope', ['ALL'])[0].upper()
    buckets = [b.strip() for b in q.get('buckets', [''])[0].split('|') if b.strip()]
    if not re.match(r'^[a-z0-9_]{1,40}$', factor) or mode not in ('skip', 'take_only') or not re.match(r'^[A-Z_]{1,40}$', scope):
        raise ValueError('factor must be a registry id, mode skip or take_only, scope a bet class')
    if not buckets or len(buckets) > 8 or not all(re.match(r'^[A-Za-z0-9 ,_]{1,40}$', b) for b in buckets):
        raise ValueError('buckets: 1-8 bucket labels separated by |')
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import explore_engine as E
    import strategy_run as SR
    import b0_context as BC
    ctx_mtime = os.path.getmtime(BC.PATH) if os.path.exists(BC.PATH) else None
    if ctx_mtime is None:
        raise ValueError('no B0 context yet: the nightly tournament writes it (or run scripts/lab/b0_context.py)')
    key = ('strategy', ctx_mtime, factor, mode, tuple(sorted(buckets)), scope)
    with _explore_lock:
        if key in _explore_cache:
            return {**_explore_cache[key], 'cached': True}
        try:
            out = SR.run(factor, mode, buckets, scope)
        except E.Unavailable as e:
            raise ValueError(str(e))
        if len(_explore_cache) > 64:
            _explore_cache.clear()
        _explore_cache[key] = out
        return {**out, 'cached': False}


def sandbox_meta(q):
    """Visual Setup Sandbox metadata: setups, families, causal vol ranges (scripts/lab/sandbox_run.py)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import sandbox_run as SB
    with _explore_lock:
        return SB.get_meta()


def sandbox(q):
    """Visual Setup Sandbox interactive multi-dial backtest over non-blind RECENT setup fires."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import sandbox_run as SB
    with _explore_lock:
        return SB.run_sandbox(q)


def gauntlet_meta(q):
    """9-Year EXPLORE Multi-Year Gauntlet metadata (scripts/lab/gauntlet_run.py)."""
    root = q.get('root', ['NQ'])[0].upper()
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import gauntlet_run as GR
    with _explore_lock:
        return GR.get_meta(root)


def gauntlet(q):
    """9-Year EXPLORE Multi-Year Gauntlet backtest + 8-gate scorecard."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import gauntlet_run as GR
    with _explore_lock:
        return GR.run_gauntlet(q)


ROUTES = {'/health': health, '/meta': lambda q: manifest(), '/bars': bars, '/iv': iv, '/cot': cot, '/va': va, '/fires/counts': fire_counts, '/factors': factors, '/explore': explore, '/strategy': strategy, '/sandbox_meta': sandbox_meta, '/sandbox': sandbox, '/gauntlet_meta': gauntlet_meta, '/gauntlet': gauntlet}


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        u = urlparse(self.path)
        fn = ROUTES.get(u.path)
        if fn is None:
            return self.send(404, {'error': 'no such endpoint'})
        try:
            return self.send(200, fn(parse_qs(u.query)))
        except ValueError as e:
            return self.send(400, {'error': str(e)})
        except Exception as e:  # noqa: BLE001
            return self.send(500, {'error': f'{type(e).__name__}: {e}'})

    def send(self, code, obj):
        body = json.dumps(obj, default=str).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass


def selftest():
    ok = 0
    h = health({}); assert h['ok'] and h['build_id']; ok += 1
    b = bars({'root': ['NQ'], 'grain': ['1d'], 'from': ['2025-05-01'], 'to': ['2026-07-01']})
    ds = [r['trade_date'][:10] for r in b['rows']]
    assert ds and not any('2025-05-17' <= d <= '2026-06-14' for d in ds), 'sealed dates leaked'; ok += 1
    assert {r['win'] for r in b['rows']} <= {'EXPLORE', 'RECENT'}; ok += 1
    v = bars({'root': ['ES'], 'grain': ['4h'], 'from': ['2012-01-01'], 'to': ['2012-01-31']})
    assert v['rows'] and all(r['win'] == 'VAULT' for r in v['rows']); ok += 1
    big = bars({'root': ['NQ'], 'grain': ['1h'], 'from': ['2010-01-01'], 'to': ['2026-12-31']})
    assert big['truncated'] and len(big['rows']) == MAX_ROWS; ok += 1
    for bad in ({'root': ['XX']}, {'grain': ['5m']}, {'from': ["2020-01-01' OR 1=1"]}):
        try:
            bars(bad); raise AssertionError('bad input accepted')
        except ValueError:
            ok += 1
    fc = fire_counts({}); assert fc['rows'] and 'blind' in fc['columns'] and not any(k.startswith('dollars') for k in fc['columns']); ok += 1
    assert iv({'symbol': ['VIX'], 'from': ['2024-01-01'], 'to': ['2024-01-31']})['rows']; ok += 1
    vv = va({'root': ['NQ'], 'from': ['2010-01-01'], 'to': ['2017-01-31']})
    assert vv['rows'] and all(r['win'] != 'VAULT' and r['trade_date'][:10] >= '2016-09-09' for r in vv['rows']), 'vault VA rows leaked'; ok += 1
    cc = cot({'series': ['NQ_CONSOL'], 'from': ['2024-01-01'], 'to': ['2024-03-31']})
    assert cc['rows'] and 'lev_money_net_pct' in cc['columns'] and not any('2025-05-17' <= r['avail_date'][:10] <= '2026-06-14' for r in cc['rows']); ok += 1
    fx = factors({}); ids = {f['id']: f for f in fx['factors']}
    assert ids['swing10_tag']['mask_from'] and ids['vix_level']['mask_from'] is None; ok += 1
    for bad in ({'root': ['RTY'], 'factor': ['vix_level']}, {'root': ['NQ'], 'factor': ['x; drop']}, {'root': ['NQ'], 'factor': ['nope']}):
        try:
            explore(bad); raise AssertionError('bad explore input accepted')
        except ValueError:
            ok += 1
    for bad in ({'factor': ['vix_level'], 'mode': ['all'], 'buckets': ['High third']}, {'factor': ['vix_level'], 'buckets': ['']},
                {'factor': ['swing10_tag'], 'buckets': ['Wide wall, opening hour']}):
        try:
            strategy(bad); raise AssertionError('bad strategy input accepted')
        except ValueError:
            ok += 1
    print(f'[lab_query selftest] {ok} checks passed')


def main():
    if '--selftest' in sys.argv:
        return selftest()
    port = int(sys.argv[sys.argv.index('--port') + 1]) if '--port' in sys.argv else 3009
    srv = ThreadingHTTPServer(('127.0.0.1', port), H)
    srv.daemon_threads = True
    print(f'[lab_query] serving {STORE} on 127.0.0.1:{port}', flush=True)
    srv.serve_forever()


if __name__ == '__main__':
    main()
