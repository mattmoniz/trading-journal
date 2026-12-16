#!/usr/bin/env python3
"""FORWARD paper log for register row 515 (crude index roll; frozen rule docs/CRUDE_INDEX_ROLL_PREREG_20261214.md sections 2, 4, 4a). NO order, no setup row, nothing live reads it.
Sell the front crude contract F, buy the second N (one MCL each). T1 = each GSCI roll day (business days 5-9): x30 = -(S[14:30] - S[13:30]) x 100 dollars. T2 = one per roll month:
-(S[14:30 day 9] - S[14:30 day 4]) x 100. Controls (amended rule 4a) are logged beside them. Every number comes from the study's own functions (crude_index_roll.py: RealBars, select_month,
build_month, tables, control_day, t2_control; hr-022), pointed at the forward bar directory by setting its module-level BARS (saved and restored).
Rows are frozen at their first insert and never rewritten. Roll months from FORWARD_FROM only (2026-12 happened before registration). A month is logged once its day 9 is complete (bars to 14:31 ET);
its controls only once the front contract has expired (the nb-3 rule needs the final business-day count).
Stages:
  log      nightly: build the forward CL bars (Sierra tick files, streamed one at a time), freeze complete months, write BLIND counts (no mean, no dollars) to public/forward_shadow_counts.json crudeRollPaper
  dry      wiring check, nothing stored: the last 3 roll months (2026-10..2026-12), F / N and the prices only, NO x value, NO mean
  counts   print the blind counts    read   the ONE read at 36 logged months or 2030-02-15 (FORWARD look first; a second read is refused)    selftest   synthetic data only
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/crude_index_roll_forward.py <stage>"""
import contextlib
import datetime
import fcntl
import hashlib
import json
import os
import subprocess
import sys
import tempfile

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
for _p in ('gold_crude', 'quant', 'stat_model'): sys.path.insert(0, os.path.join(ROOT, 'scripts', _p))
import crude_index_roll as C  # noqa: E402   the frozen study's functions, unchanged
import gold_month_forward as GMF  # noqa: E402   only for the Sierra data directory (SIERRA)
import ingest_scid as ISCID  # noqa: E402

FAMILY = CLAIM = 'crude_index_roll_forward_20261214'; PREREG = 'docs/CRUDE_INDEX_ROLL_PREREG_20261214.md'; SCRIPT = 'scripts/gold_crude/crude_index_roll_forward.py'
FORWARD_FROM, TARGET, READ_BY, KEY = '2027-01', 36, '2030-02-15', 'crudeRollPaper'
BASE = os.path.join(ROOT, 'scratch', 'gold_crude', 'index_roll'); FWD_BARS, LOCK = os.path.join(BASE, 'forward_bars'), os.path.join(BASE, '.build.lock')
OUT = os.path.join(BASE, 'forward'); P_T1, P_T2, P_C1, P_C2, SESS, LOOK, RESULT = (os.path.join(OUT, f) for f in ('t1.parquet', 't2.parquet', 'ctl_t1.parquet', 'ctl_t2.parquet', 'sessions.json', 'look.txt', 'result.json'))
COUNTS_PATH = os.path.join(ROOT, 'public', 'forward_shadow_counts.json')
COUNT_KEYS = {'n_t1_days', 'n_t2_months', 'target_months', 'read_by', 'bars_through', 'first', 'read_done', 'updated'}   # counts only: never a mean, never a dollar
COLS = {'t1': ['month', 'k', 'date', 'F', 'N', 's1330', 's1430', 'x30', 'x27', 'x31', 'rule_sha'], 't2': ['month', 'F', 'N', 's1430_d4', 's1430_d9', 't2', 'rule_sha'],
        'c1': ['month', 'k', 'date', 'x30', 'rule_sha'], 'c2': ['month', 't2c', 'rule_sha']}
INV = {v: k for k, v in C.MCODE.items()}


def die(msg): sys.exit('crude_index_roll_forward: ' + msg)


def rule_sha():
    h = hashlib.sha256()
    for p in (SCRIPT, 'scripts/gold_crude/crude_index_roll.py'): h.update(open(os.path.join(ROOT, p), 'rb').read())
    return h.hexdigest()[:12]


def today_et(): return pd.Timestamp.now(tz=C.ET).strftime('%Y-%m-%d')


@contextlib.contextmanager
def forward_bars(path=FWD_BARS):
    """C.BARS points at the forward directory for the block (RealBars and Series loading read the module global), restored on any exit."""
    keep = C.BARS; C.BARS = path
    try: yield
    finally: C.BARS = keep


def add_months(ym, n):
    y, m = int(ym[:4]), int(ym[5:]); t = y * 12 + m - 1 + n; return f'{t // 12:04d}-{t % 12 + 1:02d}'


def contract_names(roll_months, span=3):
    """CL contract names that can be F or N for the given roll months: delivery months M+1 .. M+span (F = M+1 normally, N = M+2, a spare after)."""
    out = []
    for ym in roll_months:
        for n in range(1, span + 1):
            d = add_months(ym, n); nm = f'CL{INV[int(d[5:])]}{d[2:4]}'
            if nm not in out: out.append(nm)
    return out


def build_store(names, ingest=None, sierra=None, out=FWD_BARS):
    """Sierra CL tick files -> 1-minute bars in the forward directory, one file at a time (streamed). MIN_FILE_AGE_S is 0 for the call (the front month's file is written all day) and restored.
    A missing or unconvertible file is reported and skipped, never fatal."""
    ingest = ingest or ISCID.ingest; sierra = sierra or GMF.SIERRA; os.makedirs(out, exist_ok=True); keep = ISCID.MIN_FILE_AGE_S; st = []
    try:
        ISCID.MIN_FILE_AGE_S = 0
        for nm in names:
            p = os.path.join(sierra, nm + '.scid')
            if not os.path.exists(p): st.append(dict(contract=nm, status='NO_FILE')); continue
            try: st.append(ingest(p, out, True))
            except (OSError, ValueError, AssertionError) as e: st.append(dict(contract=nm, status=f'ERROR {e}'[:80]))
    finally: ISCID.MIN_FILE_AGE_S = keep
    return st


def complete(mo, bars):
    """Day 9 is complete when BOTH contracts have bars through the 14:31 ET start of the day-9 clock (the 14:30 price is the close of the 14:29 bar; 14:31 is read as well)."""
    need = C.instants([mo['bdays'][8]], 14, 31)[0]
    return mo['nb'] >= 9 and all(bars.series(mo[c]).end[-1] >= need for c in ('F', 'N'))


def expired(mo, bars):
    """The front contract has expired once its last bar date is before the second contract's last bar date (the final business-day count is then known)."""
    return bool(bars.series(mo['F']).days[-1] < bars.series(mo['N']).days[-1])


def month_rows(mo, sha=''):
    """Frozen-at-insert rows of one month, from the study's tables(). Returns dict of lists for t1 / t2 / c1 / c2 (c1, c2 empty until the front has expired: the caller decides)."""
    D, M = C.tables([mo]); P = mo['P']; S = {t: P[t][0] - P[t][1] for t in P}; out = dict(t1=[], t2=[], c1=[], c2=[])
    for k in range(5, 10):
        r = D[D.k == k].iloc[0]; i = k - 1
        out['t1'].append(dict(month=mo['month'], k=k, date=str(mo['bdays'][i])[:10], F=mo['F'], N=mo['N'], s1330=float(S['1330'][i]), s1430=float(S['1430'][i]), x30=float(r.x30), x27=float(r.x27), x31=float(r.x31), rule_sha=sha))
    m = M.iloc[0]; out['t2'].append(dict(month=mo['month'], F=mo['F'], N=mo['N'], s1430_d4=float(S['1430'][3]), s1430_d9=float(S['1430'][8]), t2=float(m.t2), rule_sha=sha))
    for r in D[[C.control_day(k, nb) for k, nb in zip(D.k, D.nb)]].itertuples(): out['c1'].append(dict(month=mo['month'], k=int(r.k), date=str(mo['bdays'][r.k - 1])[:10], x30=float(r.x30), rule_sha=sha))
    out['c2'].append(dict(month=mo['month'], t2c=float(m.t2c), rule_sha=sha)); return out


def append_frozen(store, sess, new, kind, keyf):
    """Pure: add only the rows whose key is not yet in sess[kind]; an existing row is never rewritten. Returns (store, sess)."""
    sess = {k: list(v) for k, v in sess.items()}; have = set(sess.get(kind, [])); rows = [r for r in new if keyf(r) not in have]
    if not rows: return store, sess
    sess[kind] = sorted(have | {keyf(r) for r in rows}); add = pd.DataFrame(rows, columns=COLS[kind])
    return (add if not len(store) else pd.concat([store, add], ignore_index=True)), sess


KEYF = {'t1': lambda r: f"{r['month']}|{r['k']}", 't2': lambda r: r['month'], 'c1': lambda r: f"{r['month']}|{r['k']}", 'c2': lambda r: r['month']}


def freeze_months(bars, months, stores, sess, forward_from=FORWARD_FROM, sha=''):
    """Apply the freeze rules to built months. Returns (stores, sess, notes). Month < forward_from: never logged. Month incomplete (day 9): nothing. Controls only once the front has expired."""
    notes = dict(skipped_before=0, incomplete=0, no_control_yet=0)
    for mo in months:
        if mo['month'] < forward_from: notes['skipped_before'] += 1; continue
        if not complete(mo, bars): notes['incomplete'] += 1; continue
        rows = month_rows(mo, sha); ex = expired(mo, bars)
        for kind in ('t1', 't2'): stores[kind], sess = append_frozen(stores[kind], sess, rows[kind], kind, KEYF[kind])
        if ex:
            for kind in ('c1', 'c2'): stores[kind], sess = append_frozen(stores[kind], sess, rows[kind], kind, KEYF[kind])
        else: notes['no_control_yet'] += 1
    return stores, sess, notes


def read_store():
    stores = {k: (pd.read_parquet(p) if os.path.exists(p) else pd.DataFrame(columns=COLS[k])) for k, p in (('t1', P_T1), ('t2', P_T2), ('c1', P_C1), ('c2', P_C2))}
    try: sess = json.load(open(SESS))
    except (OSError, ValueError): sess = {}
    return stores, sess


def save_store(stores, sess):
    os.makedirs(OUT, exist_ok=True)
    for k, p in (('t1', P_T1), ('t2', P_T2), ('c1', P_C1), ('c2', P_C2)): stores[k].to_parquet(p)
    json.dump(sess, open(SESS, 'w'), indent=1)


def counts_block(stores, bars_through=None, result_path=None):
    """Counts only (blind): no mean, no dollars."""
    t1, t2 = stores['t1'], stores['t2']
    return dict(n_t1_days=int(t1.x30.notna().sum()) if len(t1) else 0, n_t2_months=int(t2.month.nunique()) if len(t2) else 0, target_months=TARGET, read_by=READ_BY, bars_through=bars_through,
                first=str(t2.month.min()) if len(t2) else None, read_done=os.path.exists(result_path or RESULT), updated=datetime.datetime.now().astimezone().isoformat(timespec='seconds'))


def write_counts(block, path=COUNTS_PATH):
    """Merge ONLY our key into the CURRENT file (cv-130), atomically."""
    assert set(block) <= COUNT_KEYS, 'refused: a non-count field in the blind counts'
    try: cur = json.load(open(path))
    except (OSError, ValueError): cur = {}
    cur[KEY] = block; tmp = f'{path}.crude.{os.getpid()}.tmp'; json.dump(cur, open(tmp, 'w'), indent=1); os.replace(tmp, path)


def bars_through_of(bars):
    return str(max(v['last'] for v in bars.meta.values())) if bars.meta else None


def build_months(names, lo, hi, build=build_store):
    """Inside the build lock: refresh the bars for `names`, then read the study's months lo..hi from the forward store. Returns (bars, months, bad, store status, through)."""
    os.makedirs(BASE, exist_ok=True)
    with open(LOCK, 'w') as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        st = build(names)
        with forward_bars():
            bars = C.RealBars(); months, bad = C.build_all(bars, lo, hi) if lo <= hi else ([], {})
            for mo in months: bars.series(mo['F']); bars.series(mo['N'])      # load every needed series while the lock is held and C.BARS is set
            through = bars_through_of(bars)
    return bars, months, bad, st, through


def log_stage():
    os.makedirs(OUT, exist_ok=True); cur = today_et()[:7]
    bars, months, bad, st, through = build_months(contract_names([cur, add_months(cur, 1)]), FORWARD_FROM, cur)
    stores, sess = read_store(); n0 = len(stores['t2']); stores, sess, notes = freeze_months(bars, months, stores, sess, FORWARD_FROM, rule_sha())
    save_store(stores, sess); blk = counts_block(stores, through); write_counts(blk)
    print(f'store {[(s.get("contract"), s.get("status")) for s in st]}; months built {[m["month"] for m in months]}; unbuildable {bad}; new months {len(stores["t2"]) - n0}; {notes}')
    print('counts: ' + json.dumps({k: blk[k] for k in sorted(COUNT_KEYS - {"updated"})}))


def dry_stage():
    """Nothing stored. For 2026-10..2026-12 (forward_from overridden IN MEMORY): F / N, the day count, the freeze flags and the day 5-9 PRICES at 13:30 / 14:30. No x, no difference, no mean."""
    lo, hi = '2026-10', '2026-12'; bars, months, bad, st, through = build_months(contract_names(['2026-10', '2026-11', '2026-12']), lo, hi)
    print(f'store {[(s.get("contract"), s.get("status")) for s in st]}; bars through {through}; unbuildable {bad}')
    empty = {k: pd.DataFrame(columns=COLS[k]) for k in COLS}
    with forward_bars():
        for mo in months:
            P = mo['P']; print(f"{mo['month']}: F {mo['F']} N {mo['N']} business days {mo['nb']} day9 {str(mo['bdays'][8])[:10]} day9 complete {complete(mo, bars)} front expired {expired(mo, bars)}")
            for k in range(5, 10): print(f"   day {k} {str(mo['bdays'][k - 1])[:10]}: F 13:30 {P['1330'][0][k - 1]:.2f} 14:30 {P['1430'][0][k - 1]:.2f} | N 13:30 {P['1330'][1][k - 1]:.2f} 14:30 {P['1430'][1][k - 1]:.2f}")
        st2, sess2, notes = freeze_months(bars, months, empty, {}, lo, '')                              # in-memory parity run, forward_from = 2026-10, nothing written
    print('would log (in memory only): ' + ', '.join(f'{k} rows {len(st2[k])}' for k in COLS) + f'; {notes}')


def read_gate(n_months, today, done=False):
    """None when the one read is allowed, else the reason: at TARGET logged months or on READ_BY, and only once."""
    if done: return 'the one read is already done'
    return None if (n_months >= TARGET or str(today) >= READ_BY) else f'{n_months} roll months logged so far; the read is at {TARGET} or on {READ_BY}'


def first_months(stores, n=TARGET):
    """The roll months the one read may use: the first n by month (a read run late never sees more than the plan's 36). Returns the filtered stores and the month list."""
    ms = sorted(stores['t2'].month.unique())[:n]; return {k: v[v.month.isin(ms)] for k, v in stores.items()}, ms


def read_stats(stores):
    """Study's own stat / diff_stat / boot_p on month-aggregated series. T1: month mean of the roll-day x30; control: month mean of the control-day x30. PASS = mean > 0, one-sided p <= 0.10,
    and beyond its control (diff > 0, p <= 0.10). Dollars after the 4.00 cost are printed beside."""
    st, ms = first_months(stores); t1, c1, t2, c2 = st['t1'], st['c1'], st['t2'].set_index('month').t2, st['c2'].set_index('month').t2c; half = ms[len(ms) // 2]
    ro, ct = t1.set_index('month').x30, c1.set_index('month').x30; out = dict(months=ms, n_months=len(ms))
    out['T1'] = C.stat(ro.groupby(level=0).mean(), ro, half); out['T1_control'] = C.stat(ct.groupby(level=0).mean(), ct, half); out['T1']['vs_control'] = C.diff_stat(ro, ct)
    out['T2'] = C.stat(t2, None, half); out['T2_control'] = C.stat(c2, None, half); out['T2']['vs_control'] = C.diff_stat(t2, c2)
    for n in ('T1', 'T2'):
        r = out[n]; vc = r['vs_control']; r['passes'] = bool(r['mean'] > 0 and np.isfinite(r['p_one']) and r['p_one'] <= 0.10 and vc['diff'] is not None and vc['diff'] > 0 and np.isfinite(vc['p_one']) and vc['p_one'] <= 0.10)
        r['pays_at_4'] = bool(r['mean'] > C.COST)
    out['reading'] = ('T1 PASSES' + (' AND PAYS' if out['T1']['pays_at_4'] else ', UNDER COST') if out['T1']['passes'] else 'T1 not confirmed') + ' | ' + ('T2 PASSES' if out['T2']['passes'] else 'T2 not confirmed'); return out


def read_stage():
    stores, _ = read_store(); n = int(stores['t2'].month.nunique()); why = read_gate(n, today_et(), os.path.exists(RESULT))
    if why: die('refused: ' + why)
    if os.path.exists(LOOK): lid = int(open(LOOK).read())            # a read that crashed after its look: reuse the look, never log a second
    else:
        lk = dict(family=FAMILY, dataWindow=f'FORWARD {FORWARD_FROM}.. CL front-minus-second spread at the GSCI roll: the first {TARGET} roll months (or all by {READ_BY})', kind='FORWARD', tests=2, script=SCRIPT, prereg=PREREG,
                  claimSlug=CLAIM, ref=f'{FAMILY}_read', label='The one forward read of the crude index roll: T1 (13:30->14:30 ET on roll days 5-9) and T2 (14:30 day 4 -> day 9), sell front buy second, each mean > 0 with one-sided bootstrap p <= 0.10 and beyond its control',
                  notes={'rule_sha': rule_sha(), 'n_months_at_read': n})
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
        if r.returncode != 0: die('look not logged, nothing read: ' + r.stderr[-300:])
        lid = json.loads(r.stdout.strip().splitlines()[-1])['id']; assert lid is not None, 'the look was not logged: nothing is read'; open(LOOK, 'w').write(str(lid))
    res = dict(look=lid, rule_sha=rule_sha(), read_on=today_et(), **read_stats(stores)); json.dump(res, open(RESULT, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str)); write_counts(counts_block(stores))
    print('READING: ' + res['reading'])


class Cut:
    """Synthetic bars truncated at a UTC instant (what the store looks like part-way through a month): same metadata, series cut."""
    def __init__(self, base, cut_ns):
        self.meta, self.base, self.cut, self._c = base.meta, base, cut_ns, {}

    def series(self, nm):
        if nm not in self._c:
            s = self.base.series(nm); k = int(np.searchsorted(s.end, self.cut, side='right')); t = object.__new__(C.Series); t.end, t.close = s.end[:k], s.close[:k]
            et = pd.DatetimeIndex(t.end - 60 * C.SEC, tz='UTC').tz_convert(C.ET); mod = et.hour * 60 + et.minute; t.days = np.unique(np.array(et[(mod >= 540) & (mod < 870)].tz_localize(None).normalize(), dtype='datetime64[D]')); self._c[nm] = t
        return self._c[nm]


def empty_stores(): return {k: pd.DataFrame(columns=COLS[k]) for k in COLS}


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    chk('constants: forward from 2027-01, 36 months, read by 2030-02-15, key crudeRollPaper, cost 4.00 and 100 barrels from the study', FORWARD_FROM == '2027-01' and TARGET == 36 and READ_BY == '2030-02-15' and KEY == 'crudeRollPaper' and C.COST == 4.0 and C.MULT == 100.0)
    chk('contract names: roll month 2026-12 -> CLF27 CLG27 CLH27; with 2027-01 also CLJ27; December wraps the year', contract_names(['2026-12']) == ['CLF27', 'CLG27', 'CLH27'] and contract_names(['2026-12', '2027-01']) == ['CLF27', 'CLG27', 'CLH27', 'CLJ27'] and contract_names(['2027-11'])[:2] == ['CLZ27', 'CLF28'])
    W = C.SynthBars(lo=(2026, 11), hi=(2030, 6), roll_eff=0.05); months, bad = C.build_all(W, '2026-12', '2030-03'); sha = 'x'
    S, sess, notes = freeze_months(W, months, empty_stores(), {}, FORWARD_FROM, sha); lg = sorted(S['t2'].month)
    chk('forward_from: roll month 2026-12 is built but never logged; the first logged month is 2027-01', '2026-12' in {m['month'] for m in months} and '2026-12' not in lg and lg[0] == '2027-01' and notes['skipped_before'] == 1)
    r = S['t1'][S['t1'].month == '2027-01']; z = r.iloc[0]
    chk('T1 rows: 5 roll days (k 5..9) per month and x30 = -(S1430 - S1330) x 100, positive when the front weakens (planted -0.05 per roll day: mean > 3)', list(r.k) == [5, 6, 7, 8, 9] and abs(z.x30 + (z.s1430 - z.s1330) * 100) < 1e-9 and S['t1'].x30.mean() > 3)
    t = S['t2'].iloc[0]; chk('T2 row: one per month, t2 = -(S1430 day 9 - S1430 day 4) x 100 (planted: > 15)', len(S['t2']) == S['t2'].month.nunique() and abs(t.t2 + (t.s1430_d9 - t.s1430_d4) * 100) < 1e-9 and S['t2'].t2.mean() > 15)
    chk('controls are stored beside (c1 rows on non-roll days only, c2 one per month) and the roll-day rows never include them', set(S['c1'].k).isdisjoint({5, 6, 7, 8, 9}) and len(S['c2']) == len(S['t2']) and len(S['c1']) > len(S['t1']))
    S2, sess2 = {k: v.copy() for k, v in S.items()}, {k: list(v) for k, v in sess.items()}; bump = [dict(month='2027-01', k=5, date='x', F='a', N='b', s1330=0.0, s1430=0.0, x30=99.0, x27=0.0, x31=0.0, rule_sha='new')]
    S2['t1'], sess2 = append_frozen(S2['t1'], sess2, bump, 't1', KEYF['t1']); S3, sess3, _ = freeze_months(W, months, S2, sess2, FORWARD_FROM, 'other')
    chk('frozen at first insert: a changed value for an existing key and a second pass over the same months rewrite nothing, add nothing', S3['t1'].equals(S['t1']) and S3['t2'].equals(S['t2']) and S3['c1'].equals(S['c1']) and sess3 == sess)
    mo = [m for m in months if m['month'] == '2027-01'][0]; d9 = pd.Timestamp(str(mo['bdays'][8])[:10]); cut1 = d9.tz_localize(C.ET).replace(hour=13).tz_convert('UTC').value; cut2 = d9.tz_localize(C.ET).replace(hour=15).tz_convert('UTC').value
    B1 = Cut(W, cut1); m1, _ = C.build_all(B1, '2027-01', '2027-01'); a, _, n1 = freeze_months(B1, m1, empty_stores(), {}, FORWARD_FROM, sha)
    chk('a month is logged only after day 9 is complete: at 13:00 ET on day 9 nothing is logged (month built, nb 9); at 15:00 ET the T1 and T2 rows are', len(m1) == 1 and m1[0]['nb'] == 9 and len(a['t1']) == 0 and len(a['t2']) == 0 and n1['incomplete'] == 1)
    B2 = Cut(W, cut2); m2, _ = C.build_all(B2, '2027-01', '2027-01'); b, _, n2 = freeze_months(B2, m2, empty_stores(), {}, FORWARD_FROM, sha)
    chk('day 9 done but the front not yet expired: T1 5 rows and T2 1 row are logged, NO control rows (the nb-3 rule needs the final day count); after expiry the controls come', len(b['t1']) == 5 and len(b['t2']) == 1 and len(b['c1']) == 0 and len(b['c2']) == 0 and n2['no_control_yet'] == 1 and len(S['c1'][S['c1'].month == '2027-01']) > 0)
    stub = ['T']; tmp = tempfile.mkdtemp(); pc = os.path.join(tmp, 'c.json'); json.dump({'other': {'a': 1}, 'goldAuctionPaper': {'n': 3}}, open(pc, 'w')); blk = counts_block(S, '2029-12-31', os.path.join(tmp, 'none')); write_counts(blk, pc); cur = json.load(open(pc))
    bad_w = False
    try: write_counts(dict(blk, mean_t1=1.0), os.devnull)
    except AssertionError: bad_w = True
    chk('counts carry only count keys (no mean, no dollar); a non-count field is refused', set(blk) == COUNT_KEYS and bad_w and blk['n_t2_months'] == len(S['t2']) and blk['n_t1_days'] == int(S['t1'].x30.notna().sum()) and blk['first'] == '2027-01' and blk['target_months'] == 36)
    chk('counts merge writes only crudeRollPaper and keeps every other key', cur['other'] == {'a': 1} and cur['goldAuctionPaper'] == {'n': 3} and cur[KEY] == blk and set(cur) == {'other', 'goldAuctionPaper', KEY})
    chk('read gate: refused at 35 months before 2030-02-15, allowed at 36 or on 2030-02-15, a second read refused', read_gate(35, '2030-02-14') is not None and read_gate(36, '2027-01-01') is None and read_gate(1, '2030-02-15') is None and read_gate(40, '2030-02-15', True) is not None)
    fm, ms = first_months(S, 36); lastm = sorted(S['t2'].month)[35]
    chk('the read uses the first 36 months only (a late read of more than 36 months is cut at the 36th)', len(S['t2'].month.unique()) > 36 and len(ms) == 36 and ms[-1] == lastm and fm['t2'].month.max() == lastm and fm['t1'].month.max() == lastm)
    R = read_stats(S); chk('planted roll effect: the read finds T1 and T2 positive, beyond the control, and PASSES; the reading says so', R['n_months'] == 36 and R['T1']['mean'] > 3 and R['T1']['passes'] and R['T2']['passes'] and 'T1 PASSES' in R['reading'])
    N = C.SynthBars(lo=(2026, 11), hi=(2030, 6), seed=6); mn, _ = C.build_all(N, '2027-01', '2029-12'); SN, _, _ = freeze_months(N, mn, empty_stores(), {}, FORWARD_FROM, sha); RN = read_stats(SN)
    chk('no effect planted (seed 6; a 0.10 test passes by chance about 1 time in 10, seed 5 does): nothing passes', not RN['T1']['passes'] and not RN['T2']['passes'] and 'not confirmed' in RN['reading'])
    seen = []; keep = ISCID.MIN_FILE_AGE_S; d = tempfile.mkdtemp(); open(os.path.join(d, 'CLG27.scid'), 'w').close()
    def fake(p, out, force): seen.append(ISCID.MIN_FILE_AGE_S); return dict(contract='CLG27', status='OK')
    st = build_store(['CLG27', 'CLH27'], fake, d, tempfile.mkdtemp()); boom = False
    try: build_store(['CLG27'], lambda p, o, f: (_ for _ in ()).throw(RuntimeError('x')), d, tempfile.mkdtemp())
    except RuntimeError: boom = True
    chk('MIN_FILE_AGE_S is 0 during the ingest and restored after it (also when the ingest raises); a missing contract file is reported NO_FILE, not fatal', seen == [0] and ISCID.MIN_FILE_AGE_S == keep and boom and ISCID.MIN_FILE_AGE_S == keep and [s['status'] for s in st] == ['OK', 'NO_FILE'])
    b0 = C.BARS
    with forward_bars(tmp): inside = C.BARS
    try:
        with forward_bars(tmp): raise ValueError('x')
    except ValueError: pass
    chk('the study module BARS points at the forward directory inside the block and is restored after it (also on an exception)', inside == tmp and C.BARS == b0 and b0 != FWD_BARS)
    class Empty: meta = {}
    with forward_bars(tempfile.mkdtemp()): eb = C.RealBars()
    em, ebad = C.build_all(eb, '2027-01', '2027-03'); E, es, _ = freeze_months(eb, em, empty_stores(), {}, FORWARD_FROM, sha); ec = counts_block(E, None, os.path.join(tmp, 'none'))
    chk('no contract in the store: every month unbuildable (no_contract), nothing logged, no crash, counts all zero', em == [] and set(ebad.values()) == {'no_contract'} and len(E['t2']) == 0 and ec['n_t2_months'] == 0 and ec['n_t1_days'] == 0 and ec['first'] is None)
    Hh = C.SynthBars(lo=(2026, 11), hi=(2027, 6), drop_f=('S202702', '2027-01-07')); mh, _ = C.build_all(Hh, '2027-01', '2027-01'); SH, _, _ = freeze_months(Hh, mh, empty_stores(), {}, FORWARD_FROM, sha)
    chk('a roll day with a stale front price is logged with an empty x30 (not dropped, not crashing) and is not counted', len(SH['t1']) == 5 and int(SH['t1'].x30.isna().sum()) == 1 and counts_block(SH)['n_t1_days'] == 4)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    def _counts():
        stores, _ = read_store(); print(json.dumps(counts_block(stores), indent=1))
    {'log': log_stage, 'dry': dry_stage, 'read': read_stage, 'counts': _counts, 'selftest': selftest}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
