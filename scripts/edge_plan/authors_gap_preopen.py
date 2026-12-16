#!/usr/bin/env python3
"""Row 521 (docs/AUTHORS_GAP_PREOPEN_PREREG_20261214.md): does entering the gap reversal (row 519) BEFORE 09:30 improve it?
The user 2026-12-14 09:0x: 'You can fire before 930 if that improves results ... if it's just a 930 thing, then just wire that.'
Signal at T: the gap measured with the close of the bar that starts T-1 (known at T; cv-118) against the prior 16:00 close (row 519's gap_table, same contract).
Entry at the open of the bar that starts at T; exit unchanged (close of the bar that starts 09:59). Side = against the gap measured at T.
Counted (entry-price-only control, hr-042): on the days the T-signal fires, the paired improvement side x (09:30 open - T open) x usd, i.e. the early entry
minus the 09:30 entry with the same side and the same exit. T in 09:15, 09:25, 09:29; NQ, row 519's T3 range-sized signal (cut = row 519's pct_cut). Holm 0.10.
Stages: selftest | run (logs the look first)."""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import authors_gap_reversal as AG  # noqa: E402   row 519's frozen rule (hr-022)
import noise_band_momentum as NB  # noqa: E402
import screen_lib as L  # noqa: E402
import validate as QV  # noqa: E402

ROOT = NB.ROOT; FAMILY = CLAIM = 'authors_gap_preopen_20261214'; PREREG = 'docs/AUTHORS_GAP_PREOPEN_PREREG_20261214.md'; SCRIPT = 'scripts/edge_plan/authors_gap_preopen.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'authors_gap_preopen')
COUNTED = [555, 565, 569]          # 09:15, 09:25, 09:29 entries (minutes after midnight ET)
BESIDE = [540, 560]                # 09:00, 09:20 described only


def preopen(root, days):
    """open / close in points for minutes 08:59..09:29 of each grid day (trade_date = the day; the Globex session belongs to the next trade date)."""
    B = L.load(root, NB.LO[root], NB.HI); t = L.TICK[root] if root in L.TICK else NB.SPEC[root]['micro']['tick']
    P = B[(B.et >= 539) & (B.et <= 570)][['trade_date', 'et', 'open', 'close', 'contract']].copy(); P['open'] *= t; P['close'] *= t
    di = pd.Index(days); P = P[P.trade_date.isin(di)]
    O = P.pivot_table(index='trade_date', columns='et', values='open', aggfunc='first').reindex(di)
    C = P.pivot_table(index='trade_date', columns='et', values='close', aggfunc='first').reindex(di)
    K = P[P.et == 570].set_index('trade_date').contract.reindex(di)
    return O, C, K


def book(g, idx, A, O, C, T, signal='T3', cut=None):
    """Trades with the signal measured at T (close of bar T-1), entry at bar T's open, exit at the 09:59 bar's close. Also the 09:30 leg with the same side."""
    G = AG.gap_table(g); rows = []
    for d in idx:
        day = g['days'][d]; pc = G['pc'][d]
        if not np.isfinite(pc): continue
        try: sig, eT = C.at[day, T - 1], O.at[day, T]
        except KeyError: continue
        x, e930 = g['close'][d][AG.X0959], g['open'][d][AG.E0]
        if not all(np.isfinite(v) for v in (sig, eT, x, e930)): continue
        gp = sig / pc - 1.0
        if signal == 'T1':
            if not abs(gp) > AG.THR: continue
        else:
            z = abs(sig - pc) / A[d]
            if not (np.isfinite(z) and np.isfinite(cut[d]) and z > cut[d]): continue
        s = -int(np.sign(gp)); rows.append((day, s, gp, eT, e930, x, s * (x - eT), s * (x - e930), s * (e930 - eT)))
    return pd.DataFrame(rows, columns=['day', 'side', 'gap', 'entry', 'e930', 'exit', 'pts', 'pts930', 'improve'])


def summ(v, days):
    v = np.asarray(v, float)
    if len(v) < 3: return dict(n=int(len(v)), mean=float(v.mean()) if len(v) else None, p_one=1.0, t=0.0, halves=[0.0, 0.0])
    t = QV.hac_mean_test(v); h = pd.DatetimeIndex(days) < pd.Timestamp(NB.HALF)
    return dict(n=int(len(v)), mean=float(v.mean()), t=t['t'], p_one=t['p_one'], halves=[float(v[h].mean()) if h.any() else 0.0, float(v[~h].mean()) if (~h).any() else 0.0])


def measure(root):
    g, F, idx, days, sp = AG.setup(root); A = NB.adr20(g, F); z, cut = AG.pct_cut(g, idx, A); O, C, K = preopen(root, g['days'][idx])
    o930 = O[570].to_numpy(); mine = g['open'][idx, 0]; ok = np.isfinite(o930) & np.isfinite(mine)
    assert np.allclose(o930[ok], mine[ok]), 'pre-open store and grid disagree at 09:30'   # same bars, same units
    res = dict(root=root, check_0930_rows=int(ok.sum()))
    for sig in ('T3', 'T1'):
        res[sig] = {}
        for T in COUNTED + BESIDE:
            b = book(g, idx, A, O, C, T, sig, cut); u, c = sp['usd'], sp['cost']
            res[sig][f'{T // 60:02d}:{T % 60:02d}'] = dict(improve=summ(b.improve * u, b.day), early=summ(b.pts * u - c, b.day), at_0930_same_days=summ(b.pts930 * u - c, b.day), long=int((b.side > 0).sum()))
    return res


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='2016-09-29..2025-05-16 NQ and ES 1-minute bars; nothing later', kind='EXPLORE', tests=3, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM,
                            ref='authors gap preopen 20261214', label='Row 521: gap reversal entered before 09:30 (09:15 / 09:25 / 09:29) vs the 09:30 entry, same side and exit: paired entry improvement, NQ range-sized signal, 3 counted one-sided tests'))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    res = dict(look=int(open(mk).read().strip())); res['NQ'] = measure('NQ'); res['ES'] = measure('ES')
    keys = [f'{T // 60:02d}:{T % 60:02d}' for T in COUNTED]; hp = QV.holm([res['NQ']['T3'][k]['improve']['p_one'] for k in keys])
    for k, p in zip(keys, hp):
        r = res['NQ']['T3'][k]['improve']; r['holm_p'] = float(p)
        r['verdict'] = 'BETTER' if (p <= 0.10 and r['mean'] is not None and r['mean'] > 0 and all(h > 0 for h in r['halves'])) else 'NOT BETTER'
    better = [k for k in keys if res['NQ']['T3'][k]['improve']['verdict'] == 'BETTER']
    res['wire_entry'] = better[0] if better else '09:30'
    json.dump(res, open(rp, 'w'), indent=1, default=str)
    print('wire entry:', res['wire_entry'], '| check rows', res['NQ']['check_0930_rows'])
    for root in ('NQ', 'ES'):
        for sig in ('T3', 'T1'):
            for k, v in res[root][sig].items():
                im, e, a = v['improve'], v['early'], v['at_0930_same_days']
                print(f"{root} {sig} {k}: improve ${im['mean'] if im['mean'] is None else round(im['mean'], 2)} (t {im['t']:+.2f}{', Holm ' + format(im['holm_p'], '.4f') + ' ' + im['verdict'] if 'holm_p' in im else ''}) | early ${e['mean'] if e['mean'] is None else round(e['mean'], 2)} n {e['n']} halves {[round(h, 2) for h in e['halves']]} | 09:30 same days ${a['mean'] if a['mean'] is None else round(a['mean'], 2)}")


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    g, d = AG.synth(0.03); days = g['days']; di = pd.Index(days)
    O = pd.DataFrame(np.nan, index=di, columns=range(539, 571)); C = O.copy()
    for m in range(539, 571): O.loc[days[d], m] = 10300.0 - (570 - m); C.loc[days[d], m] = 10300.0 - (570 - m) + 0.5
    A = np.full(len(days), 100.0); cut = np.full(len(days), 1.0)
    b = book(g, [d], A, O, C, 565, 'T3', cut); r = b.iloc[0]
    chk('signal at 09:25 uses the 09:24 bar close; gap up -> short', r.side == -1 and abs(r.gap - (C.at[days[d], 564] / 10000.0 - 1)) < 1e-12)
    chk('entry = the 09:25 bar open; exit = the 09:59 bar close; the 09:30 leg uses the 09:30 grid open', r.entry == O.at[days[d], 565] and r.exit == g['close'][d][29] and r.e930 == g['open'][d][0])
    chk('improve = side x (09:30 open - early open) = pts(early) - pts(09:30)', abs(r.improve - (r.pts - r.pts930)) < 1e-9 and abs(r.improve - (-1) * (r.e930 - r.entry)) < 1e-9)
    chk('T1 needs |gap at T| > 2%', len(book(g, [d], A, O, C, 565, 'T1', cut)) == 1)
    C2 = C.copy(); C2.loc[days[d], 564] = np.nan; chk('a missing signal bar drops the day', len(book(g, [d], A, O, C2, 565, 'T3', cut)) == 0)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1]]()
