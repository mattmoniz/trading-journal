"""Row 611: stocks and bonds fall together -> forced selling the next days. FROZEN prereg docs/STOCK_BOND_SELLOFF_PREREG_20261216.md.
Usage: scratch/.venv/bin/python -I -W ignore scripts/edge_plan/stock_bond_selloff.py selftest | run"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import panel as P  # noqa: E402
import validate as QV  # noqa: E402

FAMILY = CLAIM = 'stock_bond_selloff_20261216'; PREREG = 'docs/STOCK_BOND_SELLOFF_PREREG_20261216.md'; OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'stock_bond_selloff')
LO, HI, NSD, MINSD, HOLD = '2016-09-09', '2025-05-16', 60, 40, 3
COST_PTS = {'ES': 0.75, 'NQ': 1.5}; USD = {'ES': 5.0, 'NQ': 2.0}


def signal(es, zn):
    """es, zn: daily return Series on a common index. Returns (down signal, up signal, cushion-control signal, z) booleans known at the close of each row."""
    se = es.rolling(NSD, min_periods=MINSD).std().shift(1); sz = zn.rolling(NSD, min_periods=MINSD).std().shift(1); z = (es / se + zn / sz) / 2
    sd = z.rolling(NSD, min_periods=MINSD).std().shift(1)
    return (es < 0) & (zn < 0) & (z <= -sd), (es > 0) & (zn > 0) & (z >= sd), (es / se <= -1) & (zn > 0), z


def state(sig, ok):
    """Position per session: 1 on the HOLD sessions after a signal row (rows in `ok` order; a signal on row t marks rows t+1..t+HOLD)."""
    s = np.asarray(sig, bool); out = np.zeros(len(s), bool)
    for k in range(1, HOLD + 1):
        out[k:] |= s[:-k]
    return out & np.asarray(ok, bool)


def frames():
    D = {r: P.load(r) for r in ('ES', 'NQ', 'ZN')}
    for r in D:
        d = D[r]; d = d.set_index('trade_date') if 'trade_date' in d.columns else d; D[r] = d[(d.index >= pd.Timestamp(LO) - pd.Timedelta(days=150)) & (d.index <= pd.Timestamp(HI))].sort_index()
    return D


def log_look():
    lk = dict(family=FAMILY, dataWindow=f'{LO}..{HI} ES NQ ZN daily marks (panel)', kind='EXPLORE', tests=2, label='Row 611: short ES / NQ the 3 sessions after stocks and bonds fall together (risk-parity sigma), Holm 2, shift placebo',
              script='scripts/edge_plan/stock_bond_selloff.py', prereg=PREREG, claimSlug=CLAIM, ref='register row 611 run')
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def run():
    os.makedirs(OUT, exist_ok=True); look = log_look(); assert look is not None; print('look', look, flush=True)
    D = frames(); idx = D['ES'].index.intersection(D['ZN'].index).intersection(D['NQ'].index)
    es = D['ES'].ret.where(~D['ES'].ret_break.astype(bool)).reindex(idx); zn = D['ZN'].ret.where(~D['ZN'].ret_break.astype(bool)).reindex(idx)
    dn, up, cush, z = signal(es, zn); res = {}; rows = {}
    iv = {n: pd.read_csv(os.path.join(ROOT, 'scratch', 'iv', f'iv_daily_{n}.csv'), parse_dates=['trade_date']).drop_duplicates('trade_date').set_index('trade_date').close for n in ('VIX', 'VIX9D')}
    term = (iv['VIX9D'] / iv['VIX']).reindex(idx); relv = (D['ES'].volume / D['ES'].volume.rolling(20, min_periods=10).median().shift(1)).reindex(idx)
    for r in ('ES', 'NQ'):
        d = D[r].reindex(idx); ok = (d.mark_kind == 'SCHEDULED') & ~d.roll.astype(bool) & ~d.thin_front.astype(bool) & d.sess_open.notna() & d.mark.notna()
        sd = d.ret.where(~d.ret_break.astype(bool)).rolling(NSD, min_periods=MINSD).std().shift(1); sess = d.mark / d.sess_open - 1; inwin = (idx >= pd.Timestamp(LO)) & ok & sd.notna()
        x_short = (-sess / sd); cost_x = COST_PTS[r] / d.sess_open / sd
        def cell(sg, sign):
            st = state(sg.fillna(False), ok) & inwin; x = (sign * -x_short - cost_x)[st] if sign > 0 else (x_short - cost_x)[st]; g = (sign * -x_short)[st] if sign > 0 else x_short[st]
            return st, x, g
        st, x, g = cell(dn, -1); pos = st.astype(float)
        pp, real, q95 = QV.placebo_p(pos[inwin], (x_short - cost_x)[inwin].fillna(0).to_numpy()); half = pd.Timestamp('2021-01-01')
        px, sdn = float(D[r].mark.iloc[-1]), float(D[r].ret.rolling(NSD).std().iloc[-1])
        res[r] = dict(signals=int((dn & inwin).sum()), n=int(st.sum()), mean_x=float(x.mean()), gross_x=float(g.mean()), p=QV.stationary_boot_p(x.to_numpy()), ci90=QV.block_ci(x.to_numpy()),
                      placebo_p=pp, halves=[float(x[x.index < half].mean()), float(x[x.index >= half].mean())], up_share=float((x > 0).mean()),
                      usd_gross_ref=float(g.mean() * sdn * px * USD[r]), usd_net_ref=float(g.mean() * sdn * px * USD[r] - COST_PTS[r] * USD[r]), ref_price=px, ref_sigma=sdn,
                      by_lag={k: float((x_short - cost_x)[(np.r_[np.zeros(k, bool), dn.fillna(False).to_numpy()[:-k]]) & inwin].mean()) for k in (1, 2, 3)},
                      mirror_long_after_both_up=dict(zip(('n', 'mean_x'), (lambda c: (int(c[0].sum()), float(c[1].mean())))(cell(up, 1)))),
                      cushion_control_short=dict(zip(('n', 'mean_x'), (lambda c: (int(c[0].sum()), float(c[1].mean())))(cell(cush, -1)))),
                      all_days_short=float((x_short - cost_x)[inwin].mean()))
        sig_of = pd.Series(np.nan, index=idx); last = None; dnv = dn.fillna(False).to_numpy()
        src = [max([j for j in range(max(0, i - HOLD), i) if dnv[j]], default=-1) for i in range(len(idx))]
        T = pd.DataFrame({'x': x, 'term': [term.iloc[src[idx.get_loc(t)]] for t in x.index], 'relv': [relv.iloc[src[idx.get_loc(t)]] for t in x.index]})
        res[r]['context'] = {'VIX9D above VIX at the signal': [int((T.term > 1).sum()), float(T.x[T.term > 1].mean())], 'VIX9D below VIX': [int((T.term <= 1).sum()), float(T.x[T.term <= 1].mean())],
                             'signal-day volume above its 20-day median': [int((T.relv > 1).sum()), float(T.x[T.relv > 1].mean())], 'volume below': [int((T.relv <= 1).sum()), float(T.x[T.relv <= 1].mean())]}
        rows[r] = T
    ps = [res[r]['p'] for r in ('ES', 'NQ')]; adj = QV.holm(ps)
    for r, a in zip(('ES', 'NQ'), adj):
        q = res[r]; q['p_holm'] = float(a); both = all(h > 0 for h in q['halves'])
        q['verdict'] = 'PASS' if (q['mean_x'] > 0 and a <= 0.05 and q['placebo_p'] <= 0.05 and both) else ('LEAN' if (q['mean_x'] > 0 and q['p'] <= 0.10 and both) else 'NOT SHOWN')
    json.dump(dict(look=look, results=res), open(os.path.join(OUT, 'read.json'), 'w'), indent=1, default=float)
    for r in ('ES', 'NQ'):
        q = res[r]
        print(f"\n{r}: signal days {q['signals']}, state sessions {q['n']}  SHORT net {q['mean_x']:+.4f} own-sigma a session (before cost {q['gross_x']:+.4f}); p {q['p']:.3f} Holm {q['p_holm']:.3f}; CI90 {[round(v, 3) for v in q['ci90']]}; "
              f"placebo p {q['placebo_p']:.3f}; halves {[round(h, 3) for h in q['halves']]}; winners {q['up_share']:.0%}  -> {q['verdict']}")
        print(f"   at today's price {q['ref_price']:.0f} and daily sigma {q['ref_sigma']:.2%}: ${q['usd_gross_ref']:+.0f} a micro session before cost, ${q['usd_net_ref']:+.0f} after; by lag t+1/2/3 {[round(v, 3) for v in q['by_lag'].values()]}; short on ALL days {q['all_days_short']:+.4f}")
        print(f"   mirror (long after both up): {q['mirror_long_after_both_up']}; cushion control (short after stocks down, bonds up): {q['cushion_control_short']}")
        print(f"   context (n, mean x): {q['context']}")


LEAD_WIN = {'rehearse': ('2016-09-09', '2025-05-16', '2021-01-01'), 'vault': ('2010-03-11', '2016-09-08', '2013-06-10')}


def lead(stage):
    """Row 612 (prereg docs/DIP_BOND_CUSHION_VAULT_PREREG_20261216.md): LONG the 3 sessions after stocks fell >= 1 own-sigma while bonds rose.
    'rehearse' = the already-read 2016-25 window through this exact code path (must reproduce look 1644); 'vault' = the one look at 2010-2016."""
    lo, hi, half = LEAD_WIN[stage]; os.makedirs(OUT, exist_ok=True)
    if stage == 'vault':
        assert os.path.exists(os.path.join(OUT, 'vault_ok.txt')), 'the vault look needs the user word + a passed rehearsal, recorded in vault_ok.txt'
        assert not os.path.exists(os.path.join(OUT, 'vault_read.json')), 'the one vault look is already spent'
    lk = dict(family='dip_bond_cushion_vault_20261216', dataWindow=('VAULT ' if stage == 'vault' else '') + f'{lo}..{hi} ES NQ ZN daily marks (panel)', kind='EXPLORE', tests=2 if stage == 'vault' else 0,
              label=f'Row 612 {stage}: long the 3 sessions after stocks down >= 1 sigma with bonds up; NQ judged, ES beside (Holm 2), shift placebo, halves',
              script='scripts/edge_plan/stock_bond_selloff.py', prereg='docs/DIP_BOND_CUSHION_VAULT_PREREG_20261216.md', claimSlug='dip_bond_cushion_vault_20261216', ref=f'register row 612 {stage}')
    r_ = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    look = json.loads(r_.stdout.strip().splitlines()[-1])['id'] if r_.returncode == 0 else sys.exit('look not logged: ' + r_.stderr[-300:])
    assert look is not None or stage == 'rehearse', 'look not logged'; print('look', look, flush=True)
    D = {}
    for r in ('ES', 'NQ', 'ZN'):
        d = P.load(r, allow=('vault',) if stage == 'vault' else ()); d = d.set_index('trade_date') if 'trade_date' in d.columns else d
        a = pd.Timestamp(lo) - pd.Timedelta(days=150 if stage == 'rehearse' else 0); D[r] = d[(d.index >= a) & (d.index <= pd.Timestamp(hi))].sort_index()
    idx = D['ES'].index.intersection(D['ZN'].index).intersection(D['NQ'].index); assert idx.max() <= pd.Timestamp(hi)
    es = D['ES'].ret.where(~D['ES'].ret_break.astype(bool)).reindex(idx); zn = D['ZN'].ret.where(~D['ZN'].ret_break.astype(bool)).reindex(idx)
    dn, up, cush, z = signal(es, zn); res = {}
    for r in ('NQ', 'ES'):
        d = D[r].reindex(idx); ok = (d.mark_kind == 'SCHEDULED') & ~d.roll.astype(bool) & ~d.thin_front.astype(bool) & d.sess_open.notna() & d.mark.notna()
        sd = d.ret.where(~d.ret_break.astype(bool)).rolling(NSD, min_periods=MINSD).std().shift(1); inwin = (idx >= pd.Timestamp(lo)) & ok & sd.notna()
        xl = (d.mark / d.sess_open - 1) / sd - COST_PTS[r] / d.sess_open / sd
        sc = state(cush.fillna(False), ok) & inwin; sb = state(dn.fillna(False), ok) & inwin; x = xl[sc]
        pp, real, q95 = QV.placebo_p(sc[inwin].astype(float), xl[inwin].fillna(0).to_numpy()); h = pd.Timestamp(half)
        res[r] = dict(signals=int((cush & inwin).sum()), n=int(len(x)), sessions=int(inwin.sum()), mean_x=float(x.mean()), p=QV.stationary_boot_p(x.to_numpy()), ci90=QV.block_ci(x.to_numpy()), placebo_p=pp,
                      halves=[float(x[x.index < h].mean()), float(x[x.index >= h].mean())], winners=float((x > 0).mean()), other=float(xl[inwin & ~sc & ~sb].mean()), both_down=float(xl[sb].mean()),
                      by_lag=[float(xl[(np.r_[np.zeros(k, bool), cush.fillna(False).to_numpy()[:-k]]) & inwin].mean()) for k in (1, 2, 3)],
                      years={int(y): [int(len(g)), round(float(g.mean()), 3)] for y, g in x.groupby(x.index.year)}, median=float(x.median()), without_best5=float(np.sort(x.to_numpy())[:-5].mean()))
    adj = QV.holm([res[r]['p'] for r in ('NQ', 'ES')])
    for r, a in zip(('NQ', 'ES'), adj):
        q = res[r]; q['p_holm'] = float(a); both = all(v > 0 for v in q['halves'])
        q['verdict'] = 'CONFIRMED' if (q['mean_x'] > 0 and a <= 0.05 and q['placebo_p'] <= 0.05 and both) else ('LEAN' if (q['mean_x'] > 0 and q['p'] <= 0.10 and both) else 'NOT CONFIRMED')
    json.dump(dict(look=look, stage=stage, results=res), open(os.path.join(OUT, f'{stage}_read.json'), 'w'), indent=1, default=float)
    for r in ('NQ', 'ES'):
        q = res[r]
        print(f"\n{r} ({stage}): signal days {q['signals']}, long sessions {q['n']} of {q['sessions']}  net {q['mean_x']:+.4f} own-sigma a session; p {q['p']:.4f} Holm {q['p_holm']:.4f}; CI90 {[round(v, 3) for v in q['ci90']]}; placebo p {q['placebo_p']:.3f}; "
              f"halves {[round(v, 3) for v in q['halves']]}; winners {q['winners']:.0%}; median {q['median']:+.3f}; without best 5 {q['without_best5']:+.3f}  -> {q['verdict']}")
        print(f"   other sessions {q['other']:+.4f}; after both-down {q['both_down']:+.4f}; by lag {[round(v, 3) for v in q['by_lag']]}; years {q['years']}")
    return res


def selftest():
    idx = pd.date_range('2020-01-01', periods=200, freq='B'); rng = np.random.default_rng(1); es = pd.Series(rng.normal(0, 0.01, 200), idx); zn = pd.Series(rng.normal(0, 0.003, 200), idx)
    es.iloc[150] = -0.03; zn.iloc[150] = -0.009; es.iloc[160] = -0.03; zn.iloc[160] = 0.009
    dn, up, cush, z = signal(es, zn); assert dn.iloc[150] and not dn.iloc[160] and cush.iloc[160] and not up.iloc[150]
    es2 = es.copy(); es2.iloc[151:] = 0.5; dn2, *_ = signal(es2, zn); assert dn2.iloc[150] == dn.iloc[150]          # later data cannot change an earlier signal
    st = state(np.eye(1, 10, 2, dtype=bool)[0], np.ones(10, bool)); assert list(np.flatnonzero(st)) == [3, 4, 5]
    st = state(np.array([0, 0, 1, 1, 0, 0, 0, 0, 0, 0], bool), np.ones(10, bool)); assert list(np.flatnonzero(st)) == [3, 4, 5, 6]   # overlap = one position
    print('selftest OK')


if __name__ == '__main__':
    a = (sys.argv[1:] or ['selftest'])[0]
    run() if a == 'run' else lead(a) if a in LEAD_WIN else selftest()
