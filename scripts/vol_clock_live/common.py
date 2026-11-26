"""Shared helpers for the live volatility-clock (B_K20_M010) shadow publisher & watcher.

Reuses the repository's authoritative JS classifiers (server/config/setupTypes.js,
server/services/setupEligibility.js, server/services/marketCalendar.js) and Python
vol-clock engine (scripts/fire_sim/sigma_time_engine.py) so live logic can never
drift from backtest or order-eligibility definitions (hr-022).
"""
import datetime as dt
import json
import os
import subprocess
import sys
from zoneinfo import ZoneInfo

import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'
ET = ZoneInfo('America/New_York')

for _p in (os.path.join(ROOT, 'scripts', 'fire_sim'), os.path.join(ROOT, 'scripts', 'msm')):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def resolve_repo_path(rel_path):
    """Return path inside ROOT if present, else fallback to MAIN_ROOT (worktree support)."""
    p1 = os.path.join(ROOT, rel_path)
    if os.path.exists(p1):
        return p1
    p2 = os.path.join(MAIN_ROOT, rel_path)
    if os.path.exists(p2):
        return p2
    return p1


def load_env():
    """Load DB credentials from ROOT/.env or MAIN_ROOT/.env without overriding process env."""
    env = dict(os.environ)
    for base in (ROOT, MAIN_ROOT):
        p = os.path.join(base, '.env')
        if os.path.exists(p):
            with open(p, 'r', encoding='utf-8') as fh:
                for line in fh:
                    line = line.strip()
                    if not line or line.startswith('#') or '=' not in line:
                        continue
                    k, v = line.split('=', 1)
                    env.setdefault(k.strip(), v.strip().strip('"').strip("'"))
            break
    return env


def db_connect(connect_timeout=5):
    """Open a PostgreSQL connection anchored in America/New_York."""
    e = load_env()
    conn = psycopg2.connect(
        host=e.get('DB_HOST', 'localhost'),
        port=int(e.get('DB_PORT', 5432)),
        dbname=e['DB_NAME'],
        user=e['DB_USER'],
        password=e['DB_PASSWORD'],
        connect_timeout=connect_timeout,
    )
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute("SET TIME ZONE 'America/New_York'")
    return conn


def atomic_write_json(path, payload, indent=2):
    """Atomically write JSON via a sibling .tmp file and os.replace."""
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp = f'{path}.{os.getpid()}.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(payload, fh, indent=indent, default=str)
    os.replace(tmp, path)


def merge_forward_shadow_counts(counts_path, key, block):
    """Atomically merge ONLY `key` into the latest public/forward_shadow_counts.json (cv-130)."""
    parent = os.path.dirname(os.path.abspath(counts_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    try:
        with open(counts_path, 'r', encoding='utf-8') as fh:
            allc = json.load(fh)
            if not isinstance(allc, dict):
                allc = {}
    except (FileNotFoundError, json.JSONDecodeError):
        allc = {}
    allc[key] = block
    tmp = f'{counts_path}.{key}.{os.getpid()}.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(allc, fh, indent=2)
    os.replace(tmp, counts_path)


def _node_eval(js_code, args=()):
    cmd = ['node']
    if not os.path.exists(os.path.join(ROOT, 'node_modules')) and os.path.exists(os.path.join(MAIN_ROOT, 'node_modules')):
        # Worktree support without symlinking node_modules (cv-038): resolve bare packages from MAIN_ROOT.
        pkg_json = os.path.join(MAIN_ROOT, 'package.json')
        hook = (
            'import { createRequire } from "node:module";'
            'import { pathToFileURL } from "node:url";'
            f'const req = createRequire({json.dumps(pkg_json)});'
            'export async function resolve(spec, ctx, next) {'
            '  try { return await next(spec, ctx); }'
            '  catch (e) {'
            '    if (!spec.startsWith(".") && !spec.startsWith("/") && !spec.startsWith("node:") && !spec.startsWith("data:")) {'
            '      return { url: pathToFileURL(req.resolve(spec)).href, shortCircuit: true };'
            '    }'
            '    throw e;'
            '  }'
            '}'
        )
        reg = f'import {{ register }} from "node:module"; register("data:text/javascript," + encodeURIComponent({json.dumps(hook)}));'
        cmd.extend(['--import', f'data:text/javascript,{reg}'])
    cmd.extend(['--input-type=module', '-e', js_code, *args])
    r = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        cwd=ROOT,
        timeout=15,
    )
    if r.returncode != 0:
        raise RuntimeError(f'Node helper failed: {r.stderr.strip() or r.stdout.strip()}')
    lines = [ln for ln in r.stdout.splitlines() if ln.strip()]
    return json.loads(lines[-1]) if lines else {}


class SetupClassifier:
    """Cached setup_type classifier & exclusion checker backed by setupTypes.js + setupEligibility.js."""

    def __init__(self, initial_map=None, sim_forward_types=None):
        self._cache = dict(initial_map or {})
        self._sim_forward_types = set(sim_forward_types) if sim_forward_types is not None else None

    def _fetch_from_node(self, setup_types):
        js = (
            "import { CONTEXTUAL_DIRECTION_TYPES, getBetClass, inferDirection, isAmtTellType, isOdteOrbType, isVacuumExpType, mmFamily, setupKind } "
            "from './server/config/setupTypes.js';"
            "import { SIM_FORWARD_TEST } from './server/services/setupEligibility.js';"
            "const ts = JSON.parse(process.argv[1]);"
            "const sft = [...SIM_FORWARD_TEST.keys()];"
            "const items = Object.fromEntries(ts.map(t => {"
            "  const kind = setupKind(t);"
            "  const mm = mmFamily(t);"
            "  const bc = getBetClass(t);"
            "  const sw = kind === 'MARKET_MECHANICS' ? mm : `${kind}|${bc || 'UNKNOWN'}`;"
            "  let excl = null;"
            "  if (isAmtTellType(t)) excl = 'AMT_TELL';"
            "  else if (isOdteOrbType(t)) excl = 'ODTE_ORB';"
            "  else if (isVacuumExpType(t)) excl = 'VACUUM_EXP';"
            "  else if (SIM_FORWARD_TEST.has(t)) excl = 'SIM_FORWARD_TEST';"
            "  return [t, {"
            "    kind, mm_family: mm, bet_class: bc, switching_family: sw,"
            "    direction: inferDirection(t),"
            "    is_contextual: CONTEXTUAL_DIRECTION_TYPES.has(t),"
            "    unit_dir_tag: t.includes('_LONG') ? 'LONG' : (t.includes('_SHORT') ? 'SHORT' : 'NA'),"
            "    excluded: excl !== null, exclusion_reason: excl"
            "  }];"
            "}));"
            "console.log(JSON.stringify({ sft, items }));"
        )
        res = _node_eval(js, [json.dumps(sorted(set(setup_types)))])
        self._sim_forward_types = set(res.get('sft', []))
        self._cache.update(res.get('items', {}))

    def preload(self, setup_types=()):
        """Warm cache for known setup_types and SIM_FORWARD_TEST set."""
        missing = [str(s) for s in setup_types if str(s) not in self._cache]
        if missing or self._sim_forward_types is None:
            self._fetch_from_node(missing)

    def classify(self, setup_type):
        st = str(setup_type or '')
        if st not in self._cache:
            self._fetch_from_node([st])
        return self._cache[st]

    def unit_dir_for(self, setup_type, is_rth, direction=None):
        """Return unit_dir string matching tournament.py / engine_b_ml.py (switching_family|DIR|SESS).

        For CONTEXTUAL_DIRECTION_TYPES (e.g. ZONE_EDGE_FADE), resolve the direction tag from
        the trade's order/price direction so the unit key matches the publisher.
        """
        meta = self.classify(setup_type)
        sess = 'RTH' if bool(is_rth) else 'GLX'
        dir_tag = meta['unit_dir_tag']
        if meta.get('is_contextual') and direction in ('LONG', 'SHORT', 1, -1):
            dir_tag = 'LONG' if direction in ('LONG', 1) else 'SHORT'
        return f"{meta['switching_family']}|{dir_tag}|{sess}"


def load_market_statuses(dates):
    """Query server/services/marketCalendar.js getMarketStatus() for a list of YYYY-MM-DD dates."""
    uniq = sorted({str(d)[:10] for d in dates if d})
    if not uniq:
        return {}
    js = (
        "import { getMarketStatus } from './server/services/marketCalendar.js';"
        "const ds = JSON.parse(process.argv[1]);"
        "console.log(JSON.stringify(Object.fromEntries(ds.map(d => [d, getMarketStatus(d)]))));"
    )
    return _node_eval(js, [json.dumps(uniq)])


class MarketCalendarCache:
    """Holiday & early-close aware session helper backed by server/services/marketCalendar.js."""

    def __init__(self, status_by_date=None):
        self._statuses = dict(status_by_date or {})

    def status_for(self, date_str):
        d = str(date_str)[:10]
        if d not in self._statuses:
            # Fetch a 30-day window around d so repeated calls stay in memory
            d0 = dt.date.fromisoformat(d) - dt.timedelta(days=5)
            window = [(d0 + dt.timedelta(days=i)).isoformat() for i in range(35)]
            self._statuses.update(load_market_statuses(window))
        return self._statuses.get(d)

    def is_trading_day(self, date_str):
        d = dt.date.fromisoformat(str(date_str)[:10])
        if d.weekday() >= 5:
            return False
        st = self.status_for(d.isoformat())
        return not (st is not None and st.get('type') == 'HOLIDAY')

    def next_trading_day(self, after_date):
        d = dt.date.fromisoformat(str(after_date)[:10]) + dt.timedelta(days=1)
        for _ in range(14):
            if self.is_trading_day(d.isoformat()):
                return d.isoformat()
            d += dt.timedelta(days=1)
        return d.isoformat()

    def expected_session_date(self, now_et):
        """Expected CME session date matching sim1SwitchGate.js expectedSwitchSessionDate()."""
        d_str = now_et.date().isoformat()
        if now_et.hour >= 18:
            return self.next_trading_day(d_str)
        if self.is_trading_day(d_str):
            return d_str
        return self.next_trading_day(d_str)

    def session_state(self, now_et):
        """Return ('LIVE'|'CLOSED'|'GAP'|'HOLIDAY'|'EARLY_CLOSE', reason) for naive/aware ET datetime."""
        wd = now_et.weekday()
        mins = now_et.hour * 60 + now_et.minute
        d_str = now_et.date().isoformat()
        if wd == 5 or (wd == 6 and mins < 18 * 60) or (wd == 4 and mins >= 17 * 60):
            return ('CLOSED', 'WEEKEND')
        if 17 * 60 <= mins < 18 * 60:
            return ('GAP', 'DAILY_MAINTENANCE_BREAK')
        st = self.status_for(d_str)
        if st is not None and st.get('type') == 'HOLIDAY' and mins < 18 * 60:
            return ('HOLIDAY', st.get('name') or 'HOLIDAY')
        if st is not None and st.get('type') == 'EARLY_CLOSE' and mins < 18 * 60:
            close_min = int(st.get('rthCloseEtMin') or 780) + 15
            if mins >= close_min:
                return ('EARLY_CLOSE', st.get('name') or 'EARLY_CLOSE')
        return ('LIVE', None)
