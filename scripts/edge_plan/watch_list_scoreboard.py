#!/usr/bin/env python3
"""Register row 578: the WATCH LIST SCOREBOARD, phase A (prereg docs/WATCH_LIST_SCOREBOARD_PREREG_20261215.md).
One nightly, self-honest scoreboard over the forward paper logs. A lead is flagged ONLY when its own forward record beats zero after counting how many leads are watched:
each member's per-session net-dollar sums (own house cost, one contract, event sessions only) go through the registered e-process (evidence.score_for_payoff via
outcome_gate.score_arm); the member is flagged the first night its process reaches the cohort bar K / (q w_i) (cohort_bars; family-wise error <= q under any dependence).
Paper only: nothing here touches an order, a seat or a setup row; promotion is the user's call. The forward logs are BLIND until their own pre-registered reads, so this
script prints and stores ONLY sessions / fires / status / verdict (never a P&L, mean, t, win rate or e-value; the e-paths go to scratch/mining/hidden, chmod 600).
Every dollar conversion comes from the lead's own module / script constant (hr-022); a log that is missing or empty is NO_DATA, never a guess.
Stages (scratch/.venv/bin/python -I -W ignore scripts/edge_plan/watch_list_scoreboard.py <stage>, under scripts/msm/guard.sh 1500):
  selftest  synthetic only
  register  ONE FORWARD ledger look per member (family watchlist_<key>) + scratch/edge_plan/watch_list/members.json; refuses a second run
  dry       loads every member's real log and prints sessions / fires / status only; no scoring
  log       nightly: score each member, apply the cohort rule, write public/watch_list.json, flag a first crossing once (flag_decision.mjs)
Cohort 2 (phase B, prereg docs/WATCH_LIST_COHORT2_PREREG_20261215.md): seven more paper trackers (logs written by scripts/edge_plan/watch_list_c2_forward.py), q 0.10, bar K / (q w) = 70, files members_c2.json /
flagged_c2.json / public/watch_list_c2.json. `register --cohort 2`, `dry --cohort 2`, `log --cohort 2`; a plain `log` runs every registered cohort; cohort 1 is frozen and its output unchanged."""
import datetime
import importlib
import io
import json
import os
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for _p in ('scripts/mining', 'scripts/edge_plan', 'scripts/quant', 'scripts/gold_crude', 'scripts/msm', 'scripts'): sys.path.insert(0, os.path.join(ROOT, _p))
import outcome_gate as G  # noqa: E402   OutcomeSeries / score_arm (the ledger-checked, blind scorer)
E = G.E   # evidence.py: cohort_bars, ebh

COHORT, Q, SHAPE = 1, 0.10, 'symmetric_or_right'
PREREG = 'docs/WATCH_LIST_SCOREBOARD_PREREG_20261215.md'; SCRIPT = 'scripts/edge_plan/watch_list_scoreboard.py'
OUTD = os.path.join(ROOT, 'scratch', 'edge_plan', 'watch_list'); MEMBERS_JSON = os.path.join(OUTD, 'members.json'); FLAGGED_JSON = os.path.join(OUTD, 'flagged.json')
PUBLIC = os.path.join(ROOT, 'public', 'watch_list.json')
EP, GC = 'scratch/edge_plan', 'scratch/gold_crude'
OUT_MEMBER_KEYS = ('key', 'row', 'name', 'sessions', 'fires', 'verdict', 'status')   # the ONLY per-member fields that may leave this script
OUT_TOP_KEYS = ('cohort', 'size', 'q', 'bar', 'ebh_rejections', 'date', 'members', 'note')


def M(key, row, name, kind, n_max, script, prereg, **kw):
    return dict(key=key, row=row, name=name, kind=kind, n_max=n_max, shape=SHAPE, script=script, prereg=prereg, placebo='none', **kw)


NB_PRE, AU_PRE = 'docs/NOISE_BAND_MOMENTUM_PREREG_20261213.md', 'docs/AUTHORS_OTHER_RULES_PREREG_20261213.md'
MEMBERS = [   # cohort 1, fixed at registration; a lead added later goes to a NEW cohort (prereg 1)
    M('noise_band', 500, 'Noise-band whole-day trend, NQ', 'nf', 60, 'scripts/edge_plan/noise_band_forward.py', NB_PRE, log=f'{EP}/noise_band_forward/log.parquet', root='NQ', spec='NQ', counted='pts', conv='pts x NB.spec(NQ).usd - cost (2 / 2.00)', read='60 NQ trades'),
    M('noise_band_vix9d', 505, 'Noise-band, VIX9D/VIX calm-day half size, NQ', 'col', 60, 'scripts/edge_plan/noise_band_vix9d_forward.py', 'docs/NOISE_BAND_VIX9D_FORWARD_PREREG_20261214.md',
      log=f'{EP}/noise_band_vix9d_forward/sessions.parquet', day='day', usd='net_usd_tilted', flt='n_trades > 0', counted='net_usd_tilted (sessions with n_trades > 0)', conv='the log stores net dollars (2 / 2.00, tilted 1.0x / 0.5x)', read='60 NQ sessions'),
    M('authors_orb5_nq', 504, 'Authors ORB5 (5-min opening-range break), NQ', 'nf', 60, 'scripts/edge_plan/authors_rules_forward.py', AU_PRE, log=f'{EP}/authors_rules_forward/log.parquet', root='NQ:ORB5', spec='NQ', counted='pts', conv='pts x 2 - 2.00', read='60 NQ trades'),
    M('authors_band_nq', 504, 'Authors BAND (ATR-band breakout), NQ', 'nf', 60, 'scripts/edge_plan/authors_rules_forward.py', AU_PRE, log=f'{EP}/authors_rules_forward/log.parquet', root='NQ:BAND', spec='NQ', counted='pts', conv='pts x 2 - 2.00', read='60 NQ trades'),
    M('authors_orb5_es', 504, 'Authors ORB5, ES on one MES', 'nf', 60, 'scripts/edge_plan/authors_rules_forward.py', AU_PRE, log=f'{EP}/authors_rules_forward/log.parquet', root='ES:ORB5', spec='ES', counted='pts', conv='pts x 5 - 3.50 (NB.spec(ES), MES)', read='none stated for ES: default 60'),
    M('authors_band_es', 504, 'Authors BAND, ES on one MES', 'nf', 60, 'scripts/edge_plan/authors_rules_forward.py', AU_PRE, log=f'{EP}/authors_rules_forward/log.parquet', root='ES:BAND', spec='ES', counted='pts', conv='pts x 5 - 3.50 (NB.spec(ES), MES)', read='none stated for ES: default 60'),
    M('authors_gap_t3', 519, 'Authors overnight-gap reversal T3, NQ', 'nf', 30, 'scripts/edge_plan/authors_gap_forward.py', 'docs/AUTHORS_GAP_REVERSAL_PREREG_20261214.md', log=f'{EP}/authors_gap_forward/log.parquet', root='NQ:T3', spec='NQ', counted='pts', conv='pts x 2 - 2.00', read='30 T3 trades'),
    M('weekly_vol_reset', 494, 'Weekly vol-index reset, last 10 min, NQ', 'wvr', 40, 'scripts/edge_plan/weekly_vol_reset_forward.py', 'docs/WEEKLY_VOL_RESET_PREREG_20261213.md', log=f'{EP}/weekly_vol_reset_forward/log.parquet', root='NQ', counted='pts', conv='pts x MF.USD_PT - MF.COST (2.0 / 3.00)', read='40 NQ trades'),
    M('month_end_fx_fix', 498, 'Month-end euro (6E) against the ES month, P2', 'fx', 24, 'scripts/edge_plan/month_end_fx_fix_forward.py', 'docs/MONTH_END_FX_FIX_PREREG_20261213.md', log=f'{EP}/month_end_fx_fix_forward/log.parquet', root='6E', counted='pts (ticks)', conv='(ticks - MF.COST) x MF.USD_TICK (2.768 / 6.25, one full-size 6E)', read='24 monthly trades'),
    M('month_end_zn', 492, 'Month-end ZN long, last 3 sessions', 'zn', 24, 'scripts/edge_plan/month_end_zn_forward.py', 'docs/PUBLISHED_FLOWS_PREREG_20261213.md', log=f'{EP}/month_end_zn_forward/log.parquet', root='ZN', counted='pts', conv='month_end_zn_forward.usd_per_window (per tenth of a ZN)', read='24 monthly windows'),
    M('gold_auction', 514, 'Gold last 5 min before the London auction, short', 'col', 250, 'scripts/gold_crude/gold_auction_forward.py', 'docs/GOLD_AUCTION_LAST5_FORWARD_PREREG_20261214.md', log=f'{GC}/auction_forward/log.parquet', day='date', usd='net_house', counted='net_house', conv='the log stores net dollars (house cost 3.60, MGC)', read='250 sessions (the read counts ADR20 units x, not dollars)'),
    M('silver_auction', 557, 'Silver last 5 min before the 12:00 London auction, short', 'col', 250, 'scripts/gold_crude/silver_auction_forward.py', 'docs/SILVER_AUCTION_LAST5_PREREG_20261214.md', log=f'{GC}/silver_auction_forward/log.parquet', day='date', usd='net_house', counted='net_house', conv='the log stores net dollars (house cost 11.60, SIL)', read='250 days (the read counts ADR20 units x)'),
    M('silver_month', 560, 'Silver fresh monthly level, with the move', 'col', 40, 'scripts/gold_crude/silver_month_forward.py', 'docs/GOLD_RULE_SILVER_PREREG_20261214.md', log=f'{GC}/silver_month_forward/log.parquet', day='date', usd='net_usd', flt='counted', counted='net_usd where counted', conv='the log stores net dollars (cost 11.60, SIL)', read='40 counted trades'),
    M('crude_index_roll', 515, 'Crude front-minus-second spread over the index roll days (T1)', 'roll', 180, 'scripts/gold_crude/crude_index_roll_forward.py', 'docs/CRUDE_INDEX_ROLL_PREREG_20261214.md', log=f'{GC}/index_roll/forward/t1.parquet', day='date', counted='x30 (gross spread dollars)', conv='x30 - crude_index_roll.COST (4.00)', read='36 months x ~5 roll days = 180 (derived, the read itself is in months)'),
    M('crude_api', 542, 'Crude with the Tuesday API-report move, Tue 18:05 to Wed 10:25', 'col', 84, 'scripts/gold_crude/crude_api_forward.py', 'docs/CRUDE_API_OVERNIGHT_FORWARD_PREREG_20261214.md', log=f'{GC}/api_forward/log.parquet', day='date', usd='net_usd', flt='counted', counted='net_usd where counted', conv='the log stores net dollars (MCL, cost 3.00)', read='84 counted trades'),
    M('nq_auction', 544, 'NQ with its 15-min reaction to the 13:00 Treasury auction', 'col', 60, 'scripts/edge_plan/nq_auction_forward.py', 'docs/NQ_AUCTION_REACTION_FORWARD_PREREG_20261214.md', log=f'{EP}/nq_auction_forward/log.parquet', day='date', usd='net_usd', flt='counted', counted='net_usd where counted', conv='the log stores net dollars (stage_ab.spec NQ cost)', read='60 counted trades'),
    M('opening_half_hour', 297, 'Opening half hour entered at 09:59, NQ', 'ohf', 107, 'scripts/edge_plan/opening_half_hour_forward.py', 'docs/OPENING_HALF_HOUR_FORWARD_PREREG_20261204.md', log='table open_half_hour_forward (forward AND is_event AND root NQ)', counted='gross_pts', conv='2 x (gross_pts - OHF.Q.COST) (cost 1.0 pt)', read='first full read 107 NQ events (40 = tracking only)'),
    M('break_run', 328, 'Break and run, cash-hours break trade, NQ', 'br', 60, 'scripts/edge_plan/break_run_forward.py', 'docs/BREAK_RUN_SIM1_DESIGN_20261205.md', log='table break_run_forward (forward AND root NQ)', counted='gross_pts', conv='BR.USD_PT x (gross_pts - BR.COST_PTS) (2 x (g - 1.0))', read='60 paper trades'),
]
DROPPED = {'unfinished_break': 'row 436: its log stores no money outcome by design (labels only; the script forbids storing dollars): no counted column to score',
           'close_auction': 'row 409: no scheduled writer (close_auction_forward.py log is in neither run_daily_calibration.sh nor the crontab) and its log file does not exist',
           'vol_control': 'row 400: no scheduled writer; its log last written 2026-12-08 (no session after FORWARD_FROM 2026-12-09)'}


C2_PREREG, EPC2, C2_SCRIPT = 'docs/WATCH_LIST_COHORT2_PREREG_20261215.md', 'scratch/edge_plan/watch_list_c2', 'scripts/edge_plan/watch_list_c2_forward.py'


def M2(key, row, name, n_max):
    """A cohort 2 member: its own forward paper log stores net dollars per event row (pts x $/pt - the study's own cost) and a `counted` flag; shape follows cohort 1 (prereg 2)."""
    return M(key, row, name, 'col', n_max, C2_SCRIPT, C2_PREREG, log=f'{EPC2}/{key}/log.parquet', day='day', usd='net_usd', flt='counted', counted='net_usd where counted',
             conv="the log stores net dollars (pts x $/pt - the study's own cost)", read=f"{n_max} counted event sessions (24 months at the study's own event rate, floor 20)")


MEMBERS_C2 = [   # cohort 2, fixed at registration (frozen once registered); n_max = 24 months x the study's own yearly event rate, floor 20 (prereg 2)
    M2('nq_after_hours_against', 546, 'NQ against a big after-hours reaction, 18:05 to 09:24', 56),
    M2('vwap15_nq', 571, 'Authors 15-minute VWAP trend, NQ on one MNQ', 500),
    M2('gold_ppi_0930', 573, 'Gold with its 08:30 PPI reaction, out 09:30', 24),
    M2('gold_cpi_against', 573, 'Gold against its 08:30 CPI reaction, out 10:30', 24),
    M2('nq_news_reject', 575, 'NQ against a rejected report spike (REJECT arm), out 10:30', 20),
    M2('nq_news_out0925_against', 576, 'NQ against the report move still outside the range at 09:25, out 10:30', 55),
    M2('nq_news_on_range_against', 1522, 'NQ against a report move still beyond the overnight range at 09:34, out 10:30 (look 1522)', 28)]
COHORTS = {1: dict(members=MEMBERS, prereg=PREREG, members_json=MEMBERS_JSON, flagged=FLAGGED_JSON, public=PUBLIC),
           2: dict(members=MEMBERS_C2, prereg=C2_PREREG, members_json=os.path.join(OUTD, 'members_c2.json'), flagged=os.path.join(OUTD, 'flagged_c2.json'), public=os.path.join(ROOT, 'public', 'watch_list_c2.json'))}


# ----------------------------------------------------------------------------------------------------------------------- loaders (read-only; the lead's own conversion)
def _imp(name):
    return importlib.import_module(name)


def _psql(sql):
    """Rows of a read-only query through psql (the outcome_gate pattern); each row a list of strings."""
    env = dict(os.environ); dv = G._dotenv()
    for k in ('DB_HOST', 'DB_USER', 'DB_NAME', 'DB_PASSWORD'):
        if k not in env and k in dv: env[k] = dv[k]
    if 'PGPASSWORD' not in env and 'DB_PASSWORD' in env: env['PGPASSWORD'] = env['DB_PASSWORD']
    r = subprocess.run(['psql', '-h', env.get('DB_HOST', 'localhost'), '-U', env.get('DB_USER', 'trader'), '-d', env.get('DB_NAME', 'trading_journal'), '-At', '-F', '|', '-c', sql],
                       capture_output=True, text=True, env=env, timeout=60)
    if r.returncode != 0: raise RuntimeError('psql failed')
    return [ln.split('|') for ln in r.stdout.strip().splitlines() if ln.strip()]


def _frame(day, usd):
    return pd.DataFrame({'day': pd.to_datetime(pd.Series(day).reset_index(drop=True)), 'usd': pd.Series(usd, dtype=float).reset_index(drop=True)})


def _read(m):
    p = os.path.join(ROOT, m['log'])
    if not os.path.exists(p): return None
    d = pd.read_parquet(p)
    return d if len(d) else None


def _load_nf(m):   # row 501 / 504 / 520 logs: root, day, pts (gross points); dollars = the lead's spec
    d = _read(m)
    if d is None: return None
    x = d[d.root == m['root']]
    if not len(x): return None
    sp = _imp('noise_band_momentum').spec(m['spec'])
    return _frame(x.day, x.pts.astype(float) * sp['usd'] - sp['cost'])


def _load_log_pts(m, conv):
    d = _read(m)
    if d is None: return None
    x = d[d.root == m['root']]
    return None if not len(x) else _frame(x.day, conv(x.pts.to_numpy(float)))


def _load_wvr(m):
    MF = _imp('merqube_friday_reset'); return _load_log_pts(m, lambda p: p * MF.USD_PT - MF.COST)


def _load_fx(m):
    F = _imp('month_end_fx_fix'); return _load_log_pts(m, lambda p: (p - F.COST) * F.USD_TICK)


def _load_zn(m):
    Z = _imp('month_end_zn_forward'); return _load_log_pts(m, Z.usd_per_window)


def _load_col(m):   # logs that store net dollars per event row
    d = _read(m)
    if d is None: return None
    if m.get('flt'): d = d.query(m['flt'])
    return None if not len(d) else _frame(d[m['day']], d[m['usd']].astype(float))


def _load_roll(m):
    d = _read(m)
    return None if d is None else _frame(d[m['day']], d['x30'].astype(float) - _imp('crude_index_roll').COST)


def _load_ohf(m):
    rows = _psql("SELECT trade_date, gross_pts FROM open_half_hour_forward WHERE forward AND is_event AND root = 'NQ' AND gross_pts IS NOT NULL ORDER BY trade_date")
    return None if not rows else _frame([r[0] for r in rows], 2.0 * (np.array([float(r[1]) for r in rows]) - _imp('opening_half_hour_forward').Q.COST))


def _load_br(m):
    rows = _psql("SELECT trade_date, gross_pts FROM break_run_forward WHERE forward AND root = 'NQ' AND gross_pts IS NOT NULL ORDER BY trade_date, break_ns")
    if not rows: return None
    B = _imp('break_run_forward'); return _frame([r[0] for r in rows], B.USD_PT * (np.array([float(r[1]) for r in rows]) - B.COST_PTS))


LOADERS = dict(nf=_load_nf, col=_load_col, wvr=_load_wvr, fx=_load_fx, zn=_load_zn, roll=_load_roll, ohf=_load_ohf, br=_load_br)


def load_member(m):
    return LOADERS[m['kind']](m)


def collapse(df):
    """One value per EVENT session: the day's fires summed (cv-025). Sessions with no event do not appear (they are not zeros). Returns (sums, fires) in date order."""
    if df is None or not len(df): return np.array([]), np.array([], int)
    df = df[np.isfinite(df.usd)]
    if not len(df): return np.array([]), np.array([], int)
    g = df.groupby(df.day.dt.normalize()).usd.agg(['sum', 'size']).sort_index()
    return g['sum'].to_numpy(float), g['size'].to_numpy(int)


# ----------------------------------------------------------------------------------------------------------------------- the nightly scoring
def _last_e(hidden_dir, family):
    """The latest e-value of a member, read in-process from its hidden path (never printed or stored); 1.0 when nothing is scored yet."""
    try: return float(json.load(open(os.path.join(hidden_dir, f'{family}.json')))['e_path'][-1])
    except (OSError, KeyError, IndexError, ValueError): return 1.0


def family(key):
    return f'watchlist_{key}'


def flag_crossing(key, name, sessions, run=subprocess.run, cohort=COHORT):
    """ONE flag_decision --add per member (slug watchlist_crossed_<key>, HIGH). True when the flag was written."""
    slug = f'watchlist_crossed_{key}'
    payload = dict(slug=slug, decisionText=f'Watch list cohort {cohort}: {name} crossed its anytime-valid bar after {sessions} event sessions on its own forward paper log (family-wise error <= {Q}, counted over the whole cohort). Paper only; promotion is the user\'s call.',
                   sourceFile=COHORTS[cohort]['prereg'], priority='HIGH')
    r = run(['node', 'scripts/flag_decision.mjs', '--add', json.dumps(payload)], cwd=ROOT, capture_output=True, text=True)
    return r.returncode == 0


def run_log(members, load, look_ids, today, hidden_dir=None, out_path=PUBLIC, state_path=FLAGGED_JSON, flagger=flag_crossing, synthetic=False, q=Q, cohort=COHORT):
    """Score every member (fail soft per member), apply the cohort rule, flag first crossings once, write the blind board. Returns the board dict."""
    K = len(members); bars = E.cohort_bars([1.0] * K, q); hd = hidden_dir or G.HIDDEN_DIR
    try: flagged = json.load(open(state_path))
    except (OSError, ValueError): flagged = {}
    rows, evals = [], []
    for m, bar in zip(members, bars):
        r = dict(key=m['key'], row=m['row'], name=m['name'], sessions=0, fires=0, verdict='NO_DATA', status='NO_DATA'); fam = family(m['key'])
        try:
            vals, fires = collapse(load(m))
            if len(vals):
                s = G.OutcomeSeries(vals, fam, look_id=None if synthetic else look_ids[m['key']], is_synthetic=synthetic, fires=fires)
                v = G.score_arm(s, m['shape'], float(bar), int(m['n_max']), hidden_dir=hd)
                r.update(sessions=v['sessions'], fires=v['fires'], verdict=v['verdict'], status='OK')
        except Exception as e:   # one bad log never stops the rest; only the exception TYPE is kept (a message could carry a value)
            r.update(verdict='ERROR', status=f'ERROR:{type(e).__name__}')
        rows.append(r); evals.append(_last_e(hd, fam) if r['status'] == 'OK' else 1.0)
    for r in rows:
        if r['verdict'] == 'PASSED' and r['key'] not in flagged:
            m = next(x for x in members if x['key'] == r['key'])
            if flagger(r['key'], m['name'], r['sessions']):
                flagged[r['key']] = str(today); json.dump(flagged, open(state_path, 'w'), indent=1)
    board = dict(cohort=cohort, size=K, q=q, bar=float(bars[0]), ebh_rejections=int(E.ebh(np.array(evals), q).sum()), date=str(today), members=[{k: r[k] for k in OUT_MEMBER_KEYS} for r in rows],
                 note='Paper forward scoreboard: sessions, fires, status and verdict only. A verdict of PASSED means the lead crossed K / (q w) on its own forward log; promotion is the user\'s call.')
    assert set(board) <= set(OUT_TOP_KEYS) and all(set(x) == set(OUT_MEMBER_KEYS) for x in board['members']), 'refused: a field outside the blind whitelist'
    tmp = f'{out_path}.{os.getpid()}.tmp'; json.dump(board, open(tmp, 'w'), indent=1); os.replace(tmp, out_path)
    return board


def summary_lines(board):
    return [f"{x['key']:<20} sessions {x['sessions']:>4} fires {x['fires']:>4} status {x['status']:<18} verdict {x['verdict']}" for x in board['members']]


# ----------------------------------------------------------------------------------------------------------------------- stages
def today_et():
    from zoneinfo import ZoneInfo
    return datetime.datetime.now(ZoneInfo('America/New_York')).date()


def register(cohort=COHORT, members_json=None):
    """ONE FORWARD look per member (hr-023), logged through the canonical bridge; refuses a second run per cohort (one look each, never a new look per night)."""
    cfg = COHORTS[cohort]; mj = members_json or cfg['members_json']; members = cfg['members']
    if os.path.exists(mj): sys.exit(f'refused: cohort {cohort} already registered ({mj})')
    os.makedirs(OUTD, exist_ok=True); K = len(members); bar = float(E.cohort_bars([1.0] * K, Q)[0]); out = []
    for m in members:
        ref = f"{family(m['key'])}_c{cohort}"
        lk = dict(family=family(m['key']), dataWindow=f"FORWARD watch-list cohort {cohort}: {m['log']}", kind='FORWARD', tests=1, script=SCRIPT, prereg=cfg['prereg'], ref=ref,
                  label=f"Watch list cohort {cohort}, row {m['row']} ({m['name']}): its own forward paper log scored by an anytime-valid e-process, bar K / (q w) = {bar:.0f} (K {K}, q {Q}); no outcome read at registration")
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
        if r.returncode != 0: sys.exit(f"look not logged for {m['key']}, stopping (members logged so far keep their ref): " + r.stderr[-300:])
        lid = json.loads(r.stdout.strip().splitlines()[-1])['id']
        if lid is None:   # the ref already exists (an earlier partial run): read its id back
            rows = _psql(f"SELECT id FROM research_looks WHERE ref = '{ref}'"); lid = int(rows[0][0]) if rows else None
        if lid is None: sys.exit(f"no look id for {m['key']}")
        out.append(dict(m, look_id=int(lid)))
    doc = dict(cohort=cohort, q=Q, size=K, bar=bar, equal_weights=True, registered=str(today_et()), placebo='none', prereg=cfg['prereg'], members=out, dropped=DROPPED if cohort == 1 else {})
    json.dump(doc, open(mj + '.tmp', 'w'), indent=1); os.replace(mj + '.tmp', mj)
    print(f'registered cohort {cohort}: {K} members, one FORWARD look each; wrote {os.path.relpath(mj, ROOT)}')


def dry(cohort=COHORT):
    """Sessions / fires / status per member from the REAL logs; nothing is scored."""
    for m in COHORTS[cohort]['members']:
        try:
            vals, fires = collapse(load_member(m)); st = 'OK' if len(vals) else 'NO_DATA'
        except Exception as e:
            vals, fires, st = [], [], f'ERROR:{type(e).__name__}'
        print(f"{m['key']:<20} row {m['row']:<4} sessions {len(vals):>4} fires {int(np.sum(fires)):>4} status {st}")


def members_frozen(doc, members):
    """True when the code's member list is exactly the registered one (a cohort is frozen once registered)."""
    return {x['key'] for x in doc['members']} == {m['key'] for m in members}


def log_cohort(cohort):
    cfg = COHORTS[cohort]
    if not os.path.exists(cfg['members_json']): sys.exit(f'not registered: run `register --cohort {cohort}` first' if cohort != 1 else 'not registered: run `register` first')
    doc = json.load(open(cfg['members_json'])); ids = {x['key']: x['look_id'] for x in doc['members']}
    if not members_frozen(doc, cfg['members']): sys.exit(f'refused: the member list changed after registration (cohort {cohort} is frozen; add leads in a NEW cohort)')
    board = run_log(cfg['members'], load_member, ids, today_et(), out_path=cfg['public'], state_path=cfg['flagged'], flagger=lambda k, n, s: flag_crossing(k, n, s, cohort=cohort), cohort=cohort)
    print('\n'.join(summary_lines(board))); print(f"cohort {board['cohort']} K {board['size']} q {board['q']} ebh_rejections {board['ebh_rejections']} -> {os.path.relpath(cfg['public'], ROOT)}")


def cohorts_to_run(cohort=None, cohorts=COHORTS):
    return [cohort] if cohort else [c for c in cohorts if os.path.exists(cohorts[c]['members_json'])]


def log(cohort=None):
    """A plain `log` runs every registered cohort; `--cohort N` runs one (and refuses if it is not registered)."""
    todo = cohorts_to_run(cohort)
    if not todo: sys.exit('not registered: run `register` first')
    for c in todo: log_cohort(c)


# ----------------------------------------------------------------------------------------------------------------------- selftest (synthetic only)
def selftest():
    ok = []; tmp = tempfile.mkdtemp(); K = 18; bars = E.cohort_bars([1.0] * K, Q); rng = np.random.default_rng(11)
    def chk(name, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + name)
    def sess(vals, start='2027-01-04'):
        return pd.DataFrame({'day': pd.bdate_range(start, periods=len(vals)), 'usd': np.asarray(vals, float)})
    mem = lambda k, n=300: dict(key=k, row=1, name=k, shape=SHAPE, n_max=n)   # noqa: E731
    chk('cohort bar is K / (q w) = 180 for 18 equal members', abs(bars[0] - 180.0) < 1e-9 and len(bars) == K)
    chk('member keys unique, slugs fit VARCHAR(60), shapes valid, n_max positive', len({m['key'] for m in MEMBERS}) == len(MEMBERS) and all(len(f"watchlist_crossed_{m['key']}") <= 60 and m['shape'] in ('symmetric_or_right', 'left') and m['n_max'] > 0 and m['kind'] in LOADERS for m in MEMBERS))
    # 1 planted edge crosses, a null does not
    edge = sess(rng.normal(60, 40, 300)); null = sess(rng.normal(0, 40, 300)); calls = []
    flagger = lambda k, n, s: calls.append(k) or True   # noqa: E731
    data = dict(edge=edge, null=null, gone=None, boom=None); ms = [mem('edge'), mem('null'), mem('gone'), mem('boom')]
    def loader(m):
        if m['key'] == 'boom': raise ValueError('secret 9999.5')
        return data[m['key']]
    st = os.path.join(tmp, 'flagged.json'); out = os.path.join(tmp, 'wl.json'); buf = io.StringIO()
    with redirect_stdout(buf): b = run_log(ms, loader, {}, '2027-01-01', hidden_dir=tmp, out_path=out, state_path=st, flagger=flagger, synthetic=True)
    by = {x['key']: x for x in b['members']}
    chk('a planted edge crosses (PASSED) and a null does not', by['edge']['verdict'] == 'PASSED' and by['null']['verdict'] != 'PASSED')
    chk('a missing log is NO_DATA (not an error, not a guess)', by['gone']['status'] == 'NO_DATA' and by['gone']['sessions'] == 0)
    chk('one bad member fails soft, only its exception type is kept', by['boom']['status'] == 'ERROR:ValueError' and by['edge']['status'] == 'OK' and '9999' not in json.dumps(b))
    # 2 the flag fires once
    with redirect_stdout(buf): run_log(ms, loader, {}, '2027-01-02', hidden_dir=tmp, out_path=out, state_path=st, flagger=flagger, synthetic=True)
    chk('the flag fires once for the crossing member and never again', calls == ['edge'] and 'edge' in json.load(open(st)))
    failing = []; st2 = os.path.join(tmp, 'f2.json')
    with redirect_stdout(buf): run_log(ms[:1], loader, {}, '2027-01-01', hidden_dir=tmp, out_path=out, state_path=st2, flagger=lambda *a: failing.append(1) and False, synthetic=True); run_log(ms[:1], loader, {}, '2027-01-02', hidden_dir=tmp, out_path=out, state_path=st2, flagger=lambda *a: failing.append(1) and False, synthetic=True)
    chk('a flag that failed to write is retried the next night (not marked done)', len(failing) == 2 and not os.path.exists(st2))
    # 3 unit collapse and no-event sessions
    two = pd.DataFrame({'day': pd.to_datetime(['2027-01-04', '2027-01-04', '2027-01-06']), 'usd': [10.0, 5.0, -3.0]}); v, f = collapse(two)
    chk('two fires in one session collapse to one value (sum), fires counted', list(v) == [15.0, -3.0] and list(f) == [2, 1])
    chk('a session with no event is not a zero (3 calendar days, 2 values)', len(v) == 2 and len(collapse(None)[0]) == 0 and len(collapse(two.iloc[:0])[0]) == 0)
    chk('a non-finite value is dropped, not zeroed', list(collapse(pd.DataFrame({'day': pd.to_datetime(['2027-01-04', '2027-01-05']), 'usd': [np.nan, 4.0]}))[0]) == [4.0])
    # 4 real loaders: a missing log is None (NO_DATA), a real series without a ledger look is refused
    chk('every file loader returns None for a missing log', all(_read(dict(m, log='scratch/does_not_exist.parquet')) is None for m in MEMBERS if m['kind'] in ('nf', 'col', 'wvr', 'fx', 'zn', 'roll')))
    try: G.OutcomeSeries([1.0], family('edge')); chk('a real series without a look is refused', False)
    except PermissionError: chk('a real series without a look is refused', True)
    # 5 nothing numeric about outcomes reaches stdout or the JSON
    secret = 7777.3141; vals = np.r_[rng.normal(60, 40, 120), secret]; mk = lambda m: sess(vals)   # noqa: E731
    buf2 = io.StringIO()
    with redirect_stdout(buf2): b2 = run_log([mem('edge')], mk, {}, '2027-01-03', hidden_dir=tmp, out_path=out, state_path=os.path.join(tmp, 'f3.json'), flagger=lambda *a: True, synthetic=True); print('\n'.join(summary_lines(b2)))
    txt = buf2.getvalue() + open(out).read() + json.dumps(b2)
    chk('stdout and the board JSON hold no outcome number, only whitelisted fields', '7777' not in txt and 'e_path' not in txt and set(b2['members'][0]) == set(OUT_MEMBER_KEYS) and set(b2) <= set(OUT_TOP_KEYS))
    chk('the e-path stays in the hidden file (mode 600), not in the board', oct(os.stat(os.path.join(tmp, 'watchlist_edge.json')).st_mode & 0o777) == '0o600')
    chk('e-BH over all K arms reports a count only', isinstance(b['ebh_rejections'], int))
    # 6 cohort 2 (phase B)
    C2 = importlib.import_module('watch_list_c2_forward'); K2 = len(MEMBERS_C2); b2 = E.cohort_bars([1.0] * K2, Q)
    chk('cohort 2 bar is K / (q w) = 70 for 7 equal members; cohort 1 still 180', K2 == 7 and abs(b2[0] - 70.0) < 1e-9 and len(b2) == K2 and abs(E.cohort_bars([1.0] * len(MEMBERS), Q)[0] - 180.0) < 1e-9)
    chk('cohort 2 keys unique and disjoint from cohort 1; slugs fit VARCHAR(60); shape valid; n_max >= 20; col loader; log under watch_list_c2; refs watchlist_<key>_c2 fit',
        len({m['key'] for m in MEMBERS_C2}) == K2 and not ({m['key'] for m in MEMBERS_C2} & {m['key'] for m in MEMBERS}) and all(len(f"watchlist_crossed_{m['key']}") <= 60 and len(f"{family(m['key'])}_c2") <= 60 and m['shape'] in ('symmetric_or_right', 'left')
                                                                                                                    and m['n_max'] >= 20 and m['kind'] == 'col' and m['log'].startswith('scratch/edge_plan/watch_list_c2/') and m['placebo'] == 'none' for m in MEMBERS_C2))
    chk('cohort 2 members match the forward script: same keys and rows, and the columns its log writes (day, net_usd, counted)', set(C2.MEMBERS) == {m['key'] for m in MEMBERS_C2} and all(C2.MEMBERS[m['key']]['row'] == m['row'] for m in MEMBERS_C2)
        and {'day', 'net_usd', 'counted'} <= set(C2.COLS) and all(m['day'] == 'day' and m['usd'] == 'net_usd' and m['flt'] == 'counted' for m in MEMBERS_C2) and all(m['log'] == f"scratch/edge_plan/watch_list_c2/{m['key']}/log.parquet" for m in MEMBERS_C2))
    chk('every cohort 2 file loader returns None for a missing log', all(_read(dict(m, log='scratch/does_not_exist.parquet')) is None for m in MEMBERS_C2))
    ms7 = [mem('edge'), mem('null')] + [mem(f'empty{i}') for i in range(5)]; data7 = dict(edge=edge, null=null); out2, st5, seen = os.path.join(tmp, 'wl2.json'), os.path.join(tmp, 'flagged_c2.json'), []
    with redirect_stdout(buf): b7 = run_log(ms7, lambda m: data7.get(m['key']), {}, '2027-01-01', hidden_dir=tmp, out_path=out2, state_path=st5, flagger=lambda k, n, s: seen.append(k) or True, synthetic=True, cohort=2)
    by7 = {x['key']: x for x in b7['members']}
    chk('cohort 2 board: cohort 2, size 7, bar 70, whitelisted fields only; a planted edge crosses and a null does not; empty members are NO_DATA; the flag fires once for the crossing member',
        b7['cohort'] == 2 and b7['size'] == 7 and b7['bar'] == 70.0 and set(b7) <= set(OUT_TOP_KEYS) and all(set(x) == set(OUT_MEMBER_KEYS) for x in b7['members']) and by7['edge']['verdict'] == 'PASSED' and by7['null']['verdict'] != 'PASSED'
        and by7['empty0']['status'] == 'NO_DATA' and seen == ['edge'] and 'edge' in json.load(open(st5)) and json.load(open(out2))['cohort'] == 2)
    got = []; fake = lambda cmd, **kw: got.append(json.loads(cmd[-1])) or type('R', (), dict(returncode=0))()   # noqa: E731
    flag_crossing('k', 'Name', 9, run=fake, cohort=2); flag_crossing('k', 'Name', 9, run=fake)
    chk('the flag text and source file follow the cohort (2 -> the cohort 2 prereg; default stays cohort 1 and its prereg), slug watchlist_crossed_<key>, HIGH', 'cohort 2' in got[0]['decisionText'] and got[0]['sourceFile'] == C2_PREREG and 'cohort 1' in got[1]['decisionText']
        and got[1]['sourceFile'] == PREREG and got[0]['slug'] == 'watchlist_crossed_k' and got[0]['priority'] == 'HIGH')
    doc7 = dict(members=[dict(key=m['key']) for m in MEMBERS_C2])
    chk('a changed member list is refused (frozen once registered): missing one, or one extra, or exact', members_frozen(doc7, MEMBERS_C2) and not members_frozen(doc7, MEMBERS_C2[:-1]) and not members_frozen(doc7, MEMBERS_C2 + [mem('extra')]))
    fz = os.path.join(tmp, 'members_c2.json'); open(fz, 'w').write('{}')
    try: register(2, members_json=fz); chk('register refuses a second run for a cohort (before any look is logged)', False)
    except SystemExit as e: chk('register refuses a second run for a cohort (before any look is logged)', 'refused' in str(e.code))
    fake_c = {1: dict(members_json=fz), 2: dict(members_json=os.path.join(tmp, 'nope.json'))}
    chk('a plain log runs every REGISTERED cohort (1 yes, 2 no -> [1]; both -> [1, 2]); --cohort 2 runs that one', cohorts_to_run(None, fake_c) == [1] and cohorts_to_run(None, {1: fake_c[1], 2: fake_c[1]}) == [1, 2] and cohorts_to_run(2, fake_c) == [2])
    print(f'{sum(ok)}/{len(ok)} checks passed'); return all(ok)


def _cohort_arg(argv):
    if '--cohort' not in argv: return None
    c = int(argv[argv.index('--cohort') + 1])
    if c not in COHORTS: sys.exit(f'unknown cohort {c}')
    return c


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''; co = _cohort_arg(sys.argv)
    if cmd == 'selftest': sys.exit(0 if selftest() else 1)
    elif cmd == 'register': register(co or COHORT)
    elif cmd == 'dry':
        if co: dry(co)
        else:
            dry(1); print('cohort 2:'); dry(2)
    elif cmd == 'log': log(co)
    else: sys.exit(__doc__)
