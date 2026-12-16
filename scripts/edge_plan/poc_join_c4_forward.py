#!/usr/bin/env python3
"""FORWARD SHADOW paper log for NQ POC Rotation Join C4_IMPLIED_WIDE (prereg docs/POC_JOIN_C4_FORWARD_PREREG_20261215.md).
NO order, no active_setups row, nothing live reads it.
Frozen rule (from Looks 1559 / 1560):
  - Real detectSignalEvents(0.0022, 'standard', theta, ..., 'pct') via r2b_js_events.mjs (hr-022)
  - Cash hours (09:30-16:00 ET), LONG + SHORT
  - Top causal tercile (pct > 2/3) of C4_IMPLIED_WIDE = prior_close(VXN)/100/sqrt(252)*entry/ADR20 ranked over prior 1,500 cash fires
  - No-overlap cap (1 open trade at a time, 120m hold) -> counted=True
  - Exit: stop 0.12*ADR20, else MTM at close 120 bars later; net_usd = 2*(pts - 1.0) (1 MNQ, $2/pt, $2 RT)
Stages:
  selftest  synthetic only (no real outcomes read)
  dry       wiring check on last 5 days before 2026-12-16: prints signal/VXN/ADR presence only (no outcomes)
  log       nightly: freezes completed forward sessions (>= 2026-12-16) once into log.parquet; writes BLIND counts to public/forward_shadow_counts.json (pocJoinC4Paper)
  counts    prints the blind counts JSON
  read      the ONE formal read at 60 counted trades or 2027-12-31 (logs FORWARD look first; refuses a second read)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/poc_join_c4_forward.py <stage>"""
import datetime
import hashlib
import json
import os
import subprocess
import sys
import tempfile

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant')):
    sys.path.insert(0, p)
import good_list_r2b as R2B  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402
import poc_join_clean_test as CT  # noqa: E402
import zn_auction_concession as ZN  # noqa: E402

Q, R2 = V.Q, R2B.R2
FAMILY = CLAIM = 'poc_join_c4_forward_20261215'
PREREG = 'docs/POC_JOIN_C4_FORWARD_PREREG_20261215.md'
SCRIPT = 'scripts/edge_plan/poc_join_c4_forward.py'
FORWARD_FROM = pd.Timestamp('2026-12-16')
REF_FROM = '2022-01-01'           # warm-up only (ADR20, theta, 1,500-fire causal rank buffer); NO outcomes before FORWARD_FROM
TARGET, READ_BY, KEY, ALPHA = 60, '2027-12-31', 'pocJoinC4Paper', 0.05
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'poc_join_c4_forward')
LOG = os.path.join(OUT, 'log.parquet')
FROZEN = os.path.join(OUT, 'frozen_dates.json')
LOOK = os.path.join(OUT, 'look.txt')
RESULT = os.path.join(OUT, 'result.json')
COUNTS_PATH = os.path.join(ROOT, 'public', 'forward_shadow_counts.json')
COUNT_KEYS = {'n', 'n_cash_top_all', 'sessions_logged', 'target', 'read_by', 'bars_through', 'vxn_through', 'first', 'last', 'read_done', 'updated'}
COLS = ['day', 'ns', 'side', 'entry', 'adr20', 'vxn', 'c4', 'c4_pct', 'bucket', 'no_overlap', 'y_adr', 'pts', 'net_usd', 'net_usd_30m', 'net_usd_45m', 'net_usd_60m', 'counted', 'rule_sha']
NBOOT, SEED = 2000, 585_001


def rule_sha():
    h = hashlib.sha256()
    for p in (SCRIPT, 'scripts/edge_plan/good_list_r2b.py', 'scripts/edge_plan/poc_join_clean_test.py', 'server/services/pocRotationService.js'):
        h.update(open(os.path.join(ROOT, p), 'rb').read())
    return h.hexdigest()[:12]


def today_et():
    return pd.Timestamp.now(tz='America/New_York').strftime('%Y-%m-%d')


def read_store():
    log = pd.read_parquet(LOG) if os.path.exists(LOG) else pd.DataFrame(columns=COLS)
    frozen = set(json.load(open(FROZEN))) if os.path.exists(FROZEN) else set()
    return log, frozen


def save_store(log, frozen):
    os.makedirs(OUT, exist_ok=True)
    tmp = LOG + '.tmp'
    log.to_parquet(tmp, index=False)
    os.replace(tmp, LOG)
    tmpf = FROZEN + '.tmp'
    json.dump(sorted(frozen), open(tmpf, 'w'), indent=1)
    os.replace(tmpf, FROZEN)


def write_counts(blk, path=COUNTS_PATH):
    assert set(blk) == COUNT_KEYS, f'bad count keys: {set(blk)}'
    cur = json.load(open(path)) if os.path.exists(path) else {}
    cur[KEY] = blk
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix='.tmp')
    with os.fdopen(fd, 'w') as fh:
        json.dump(cur, fh, indent=2)
    os.replace(tmp, path)


def counts_block(log, frozen, bars_through=None, vxn_through=None, result_path=RESULT):
    cnt = log[log['counted'].astype(bool)] if len(log) else pd.DataFrame(columns=COLS)
    top_all = log[log['bucket'] == 'top'] if len(log) else pd.DataFrame(columns=COLS)
    return dict(
        n=int(len(cnt)),
        n_cash_top_all=int(len(top_all)),
        sessions_logged=int(len(frozen)),
        target=TARGET,
        read_by=READ_BY,
        bars_through=bars_through,
        vxn_through=vxn_through,
        first=str(pd.to_datetime(cnt['day']).min().date()) if len(cnt) else None,
        last=str(pd.to_datetime(cnt['day']).max().date()) if len(cnt) else None,
        read_done=bool(os.path.exists(result_path)),
        updated=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
    )


def load_nq_forward_store():
    """Load stitched_1m_NQ from REF_FROM through latest available date."""
    p = os.path.join(V.STITCHED, 'stitched_1m_NQ.parquet')
    d = pd.read_parquet(p, columns=['contract', 'open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume', 'trade_date'],
                        filters=[('trade_date', '>=', pd.Timestamp(REF_FROM))])
    cal = pd.read_parquet(os.path.join(V.STITCHED, 'roll_NQ.parquet'), columns=['trade_date', 'thin_front'])
    return V.frame_from(d, cal[cal.thin_front.astype(bool)].trade_date)


def build_forward_rows(B, vxn_s, lo_date, sha):
    """Compute causal C4_IMPLIED_WIDE on all cash fires from REF_FROM, then score ONLY complete sessions >= lo_date."""
    E = R2B.poc_events(B, tag='_c4fwd').sort_values('ns').reset_index(drop=True)
    ns = B.ns.to_numpy()
    o = B.open.to_numpy(float)
    j1 = np.searchsorted(ns, E.ns.to_numpy()) + 1
    ok_e = (j1 < len(ns)) & (ns[np.clip(j1, 0, len(ns) - 1)] - E.ns.to_numpy() == V.NS)
    E = E[ok_e].reset_index(drop=True)
    j1 = np.searchsorted(ns, E.ns.to_numpy()) + 1
    E['entry'] = o[j1]
    # Cash fires only for causal within-cash ranking (exact match to Look 1559 / 1560)
    E = E[E.mag == 1.0].reset_index(drop=True)
    td = pd.DatetimeIndex(E.trade_date)
    ix = vxn_s.index.searchsorted(td, 'left') - 1
    E['vxn'] = np.where(ix >= 0, vxn_s.to_numpy()[np.clip(ix, 0, None)], np.nan)
    E['c4'] = E['vxn'] / 100.0 / np.sqrt(252.0) * E['entry'].to_numpy(float) / E['adr'].to_numpy(float)
    E['c4_pct'] = CT.causal_pct_by_group(E['c4'].to_numpy(), np.ones(len(E), dtype=int), win=CT.REF_WIN_SESS)

    # Complete sessions only: last bar of that trade_date reaches >= 16:00 ET (clock >= 960)
    day_max_clock = B.groupby('trade_date')['clock'].max()
    complete_days = set(day_max_clock[day_max_clock >= 960].index)
    # Also require prior-day VXN to exist for that date (strictly < trade_date, within 5 calendar days)
    W = E[(E.trade_date >= pd.Timestamp(lo_date)) & (E.trade_date.isin(complete_days))].reset_index(drop=True)
    if len(W) == 0:
        return pd.DataFrame(columns=COLS), sorted(d for d in complete_days if d >= pd.Timestamp(lo_date))

    W['y_adr'] = R2B.live_exit_each(B, W, stop=0.12, minutes=120)
    W['y_30m'] = R2B.live_exit_each(B, W, stop=0.12, minutes=30)
    W['y_45m'] = R2B.live_exit_each(B, W, stop=0.12, minutes=45)
    W['y_60m'] = R2B.live_exit_each(B, W, stop=0.12, minutes=60)
    W = W[np.isfinite(W.y_adr) & np.isfinite(W.c4_pct)].reset_index(drop=True)
    W['bucket'] = np.where(W.c4_pct > 2 / 3, 'top', np.where(W.c4_pct < 1 / 3, 'bot', 'mid'))

    # No-overlap cap on cash top fires (1 open trade at a time, 120m hold)
    W['no_overlap'] = False
    free_ns = -1
    for r in W.itertuples():
        if r.bucket == 'top' and r.ns >= free_ns:
            W.at[r.Index, 'no_overlap'] = True
            free_ns = r.ns + 121 * V.NS

    W['pts'] = W['y_adr'] * W['adr']
    W['net_usd'] = 2.0 * (W['pts'] - float(Q.COST))
    W['net_usd_30m'] = 2.0 * (W['y_30m'] * W['adr'] - float(Q.COST))
    W['net_usd_45m'] = 2.0 * (W['y_45m'] * W['adr'] - float(Q.COST))
    W['net_usd_60m'] = 2.0 * (W['y_60m'] * W['adr'] - float(Q.COST))
    W['counted'] = (W['bucket'] == 'top') & W['no_overlap']
    W['rule_sha'] = sha
    out = W.rename(columns={'trade_date': 'day', 's': 'side', 'adr': 'adr20'})[COLS].copy()
    return out, sorted(d for d in complete_days if d >= pd.Timestamp(lo_date))


def append_frozen(log, frozen, new_rows, complete_days):
    """Freeze each completed forward date once; never rewrite an already-frozen date."""
    add_days = [d for d in complete_days if str(pd.Timestamp(d).date()) not in frozen]
    if not add_days:
        return log, frozen
    add_set = set(pd.Timestamp(d) for d in add_days)
    add_rows = new_rows[new_rows['day'].isin(add_set)].copy() if len(new_rows) else pd.DataFrame(columns=COLS)
    out_log = pd.concat([log, add_rows], ignore_index=True) if len(add_rows) else log.copy()
    out_frozen = set(frozen) | {str(pd.Timestamp(d).date()) for d in add_days}
    return out_log, out_frozen


def read_gate(n, today_str, already_done=False):
    if already_done:
        return 'read already completed (one formal read only)'
    if n < TARGET and today_str < READ_BY:
        return f'only {n}/{TARGET} counted trades and before {READ_BY}'
    return None


def read_stats(log, cap=TARGET):
    cnt = log[log['counted'].astype(bool)].sort_values('ns').head(cap).reset_index(drop=True)
    y = cnt['net_usd'].to_numpy(float)
    day = cnt['day'].to_numpy()
    mu, p2, ci = CT.day_boot_mean(y, day, nboot=NBOOT, seed=SEED)
    p1 = p2 / 2.0 if mu > 0 else 1.0 - p2 / 2.0
    daily = pd.Series(y).groupby(day).sum()
    cum = daily.cumsum()
    max_dd = float((cum - cum.cummax()).min()) if len(daily) else 0.0
    top5 = float(daily.nlargest(5).sum() / daily.sum()) if daily.sum() > 0 else float('nan')
    pos = bool(p1 <= ALPHA and mu > 0 and (np.isfinite(top5) and top5 < 0.50) and abs(max_dd) < 2000.0)
    verdict = 'POSITIVE (promotion candidate)' if pos else ('TRACKING (positive, under bar)' if (mu > 0 and p1 <= 0.25) else 'NEGATIVE (park / retire)')
    beside = {}
    for col in ('net_usd_30m', 'net_usd_45m', 'net_usd_60m'):
        if col in cnt.columns:
            v = cnt[col].to_numpy(float)
            ok = np.isfinite(v)
            if ok.any():
                ds = pd.Series(v[ok]).groupby(day[ok]).sum()
                dd_b = float((ds.cumsum() - ds.cumsum().cummax()).min())
                beside[col] = dict(mean_usd=float(v[ok].mean()), total_usd=float(v[ok].sum()), wr=float((v[ok] > 0).mean()), max_dd=dd_b, worst_day=float(ds.min()))
    return dict(
        n=int(len(cnt)), days=int(len(daily)),
        first=str(pd.to_datetime(cnt['day']).min().date()) if len(cnt) else None,
        last=str(pd.to_datetime(cnt['day']).max().date()) if len(cnt) else None,
        mean_usd=float(mu), total_usd=float(y.sum()), ci90=ci, p_one=float(p1),
        win_rate=float((y > 0).mean()) if len(y) else float('nan'),
        max_dd=max_dd, worst_day=float(daily.min()) if len(daily) else 0.0,
        top5_share=top5, positive=pos, verdict=verdict, beside=beside,
    )


def log_stage():
    log, frozen = read_store()
    B = load_nq_forward_store()
    vxn_s = ZN.iv_close('VXN')
    bars_through = str(pd.to_datetime(B.trade_date).max().date()) if len(B) else None
    vxn_through = str(vxn_s.index.max().date()) if len(vxn_s) else None
    # Only run detector if there is at least one complete date >= FORWARD_FROM not yet frozen
    day_max_clock = B.groupby('trade_date')['clock'].max()
    pending = [d for d in day_max_clock[day_max_clock >= 960].index if d >= FORWARD_FROM and str(pd.Timestamp(d).date()) not in frozen]
    if pending:
        new_rows, comp = build_forward_rows(B, vxn_s, FORWARD_FROM, rule_sha())
        log, frozen = append_frozen(log, frozen, new_rows, comp)
        save_store(log, frozen)
    blk = counts_block(log, frozen, bars_through=bars_through, vxn_through=vxn_through)
    write_counts(blk)
    print(f"poc_join_c4_forward: n={blk['n']}/{TARGET} counted, sessions_logged={blk['sessions_logged']}, bars_through={bars_through}, vxn_through={vxn_through}")


def dry_stage():
    """Wiring check on last 5 days before FORWARD_FROM: prints presence/counts ONLY, never an outcome."""
    B = load_nq_forward_store()
    vxn_s = ZN.iv_close('VXN')
    last5 = sorted(B.trade_date.unique())[-5:]
    print(f"dry wiring check: NQ bars through {pd.Timestamp(last5[-1]).date()}, VXN through {vxn_s.index.max().date()}, ADR20 latest={float(Q.adr20(B).dropna().iloc[-1]):.1f}")
    for d in last5:
        ix = vxn_s.index.searchsorted(pd.Timestamp(d), 'left') - 1
        v = float(vxn_s.iloc[ix]) if ix >= 0 else float('nan')
        print(f"  {pd.Timestamp(d).date()}: prior_vxn={v:.2f}")
    print('dry check OK (no outcomes read, nothing written)')


def counts_stage():
    log, frozen = read_store()
    print(json.dumps(counts_block(log, frozen), indent=2))


def read_stage():
    log, frozen = read_store()
    n = int(log['counted'].astype(bool).sum()) if len(log) else 0
    why = read_gate(n, today_et(), os.path.exists(RESULT))
    if why:
        sys.exit('poc_join_c4_forward read refused: ' + why)
    if os.path.exists(LOOK):
        lid = int(open(LOOK).read().strip())
    else:
        lid = S.log_look(dict(
            family=FAMILY,
            dataWindow=f'FORWARD {FORWARD_FROM.date()}.. NQ 1-min bars: first {TARGET} counted cash-top non-overlapping trades (or by {READ_BY})',
            kind='FORWARD', tests=1, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_read',
            label='One formal forward read of NQ POC Rotation Join C4_IMPLIED_WIDE (cash top causal tercile, no-overlap, 0.12 ADR20 / 120m)',
            notes=dict(rule_sha=rule_sha(), n_counted_at_read=n),
        ))
        open(LOOK, 'w').write(str(lid) + '\n')
    res = dict(look=lid, rule_sha=rule_sha(), read_on=today_et(), **read_stats(log, TARGET))
    json.dump(res, open(RESULT, 'w'), indent=1, default=float)
    write_counts(counts_block(log, frozen))
    print(json.dumps(res, indent=1, default=float))
    print('VERDICT:', res['verdict'])


def selftest():
    ok = []
    def chk(nm, c):
        ok.append(bool(c))
        print(('PASS ' if c else 'FAIL ') + nm)

    chk('constants & forward start', FORWARD_FROM == pd.Timestamp('2026-12-16') and TARGET == 60 and KEY == 'pocJoinC4Paper')
    chk('read_gate enforces 60 trades / date / one-shot',
        read_gate(59, '2027-06-01') is not None and read_gate(60, '2027-06-01') is None
        and read_gate(10, '2027-12-31') is None and read_gate(70, '2027-12-31', True) is not None)

    # Frozen append idempotency
    r1 = pd.DataFrame([dict(day=pd.Timestamp('2026-12-16'), ns=1, side=1, entry=25000.0, adr20=600.0, vxn=20.0, c4=0.9, c4_pct=0.8, bucket='top', no_overlap=True, y_adr=0.02, pts=12.0, net_usd=22.0, net_usd_30m=15.0, net_usd_45m=18.0, net_usd_60m=20.0, counted=True, rule_sha='a')])
    L1, F1 = append_frozen(pd.DataFrame(columns=COLS), set(), r1, [pd.Timestamp('2026-12-16')])
    r1_mut = r1.copy(); r1_mut['net_usd'] = -999.0
    L2, F2 = append_frozen(L1, F1, r1_mut, [pd.Timestamp('2026-12-16')])
    chk('frozen at first insert (second pass never mutates)', len(L2) == 1 and L2['net_usd'].iloc[0] == 22.0 and F2 == {'2026-12-16'})

    # Blind counts whitelist & merge preservation
    tmp = tempfile.mkdtemp()
    pc = os.path.join(tmp, 'counts.json')
    json.dump({'otherKey': {'n': 5}}, open(pc, 'w'))
    blk = counts_block(L1, F1, bars_through='2026-12-16', vxn_through='2026-12-15', result_path=os.path.join(tmp, 'none'))
    write_counts(blk, pc)
    merged = json.load(open(pc))
    bad = False
    try:
        write_counts(dict(blk, mean_usd=10.0), pc)
    except AssertionError:
        bad = True
    chk('blind counts whitelist + merge keeps sibling keys', bad and merged['otherKey'] == {'n': 5} and merged[KEY]['n'] == 1)

    # Planted positive & negative read_stats
    rng = np.random.default_rng(42)
    days = pd.bdate_range('2027-01-04', periods=60)
    pos_df = pd.DataFrame(dict(day=days, ns=np.arange(60), net_usd=rng.normal(25.0, 40.0, 60), counted=True))
    neg_df = pd.DataFrame(dict(day=days, ns=np.arange(60), net_usd=rng.normal(-15.0, 40.0, 60), counted=True))
    chk('read_stats: planted positive passes, planted negative fails', read_stats(pos_df)['positive'] and not read_stats(neg_df)['positive'])

    print(f'{sum(ok)}/{len(ok)} checks passed')
    sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    {'selftest': selftest, 'dry': dry_stage, 'log': log_stage, 'counts': counts_stage, 'read': read_stage}.get(cmd, lambda: sys.exit(__doc__))()
