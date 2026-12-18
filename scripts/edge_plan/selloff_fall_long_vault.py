"""Row 630 (docs/SELLOFF_BIG_FALL_LONG_VAULT_PREREG_20261217.md): LONG 1 MNQ 10:00 -> 15:59 after a big overnight fall (ON <= -0.2279 ADR20) while NQ's prior cash close is
>= 10% below its highest prior close of the last 252 sessions. ONE frozen check on the 2010-2016 vault (primary, blind) + 2026-06-15..12-16 (described, not blind).
Definitions are imported from the explore scripts (globex_shorts_day_direction.session_table, fall_regime_split.chained_index / dd_from_high), never re-typed.
Stages:  check                -> cv-111: the vault code path on explore rows (2016-09-09..2025-05-16), equal to the explore table on ON / R2 / qualifying days (no outcome shown)
         vault --user-go "..." -> logs the look, then loads the vault ONCE and writes the verdict
         recent               -> 2026-06-15..12-16, described (logs its own look)
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/selloff_fall_long_vault.py <stage>"""
import hashlib
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import fall_regime_split as F  # noqa: E402
import globex_shorts_day_direction as G  # noqa: E402
import screen_lib as SL  # noqa: E402
import validate as VA  # noqa: E402
from zn_auction_concession import iv_close  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'selloff_fall_long_vault')
PREREG, FAMILY, CLAIM = 'docs/SELLOFF_BIG_FALL_LONG_VAULT_PREREG_20261217.md', 'selloff_fall_long_vault_20261217', 'selloff_big_fall_bounce_20261217'
ON_CUT, DD_CUT, COST = -0.22788461538461538, -0.10, 2.0          # ON cut = row 629's frozen 20% quantile; $2 round trip per MNQ
VAULT = ('2010-01-01', '2016-09-08')
RECENT = ('2026-06-15', '2026-12-16')
SEALED = ('2025-05-17', '2026-06-14')
TICK = 0.25


def file_hash():
    return hashlib.sha256(open(os.path.abspath(__file__), 'rb').read()).hexdigest()[:16]


def log_look(window, label, notes, ref, kind='EXPLORE'):
    lk = SL.log_look(dict(family=FAMILY, dataWindow=window, kind=kind, tests=1, label=label, script='scripts/edge_plan/selloff_fall_long_vault.py', prereg=PREREG,
                          claimSlug=CLAIM, ref=ref, notes=notes))
    assert lk is not None, 'the look was not logged: nothing is read'
    return lk


def bars_from_screen(B):
    """screen_lib frame (et minutes, integer ticks) -> the explore bar shape (hm = ET hhmm of the bar's START, prices in points). Bars from 16:30 to 17:59 are dropped so a
    session starts at 18:00 as in the explore (the old 16:30 reopen). Only bars whose ET calendar date differs from their trade date are dropped, so the explore era's own
    16:30-16:59 after-close bars stay."""
    b = pd.DataFrame({'trade_date': pd.to_datetime(B.trade_date), 'contract': B.contract, 'hm': (B.et // 60) * 100 + B.et % 60,
                      'open': B.open * TICK, 'high': B.high * TICK, 'low': B.low * TICK, 'close': B.close * TICK})
    etd = pd.to_datetime(B.ns, utc=True).dt.tz_convert('America/New_York').dt.tz_localize(None).dt.normalize()
    pre = (b.hm >= 1630) & (b.hm < 1800) & (etd.values != b.trade_date.values)      # a bar before 18:00 that already belongs to the NEXT trade date (old 16:30 reopen)
    return b[~pre].reset_index(drop=True)


def build(b, dd_min_periods=200, n=252):
    """Session table + the sell-off reading, with the explore's own functions."""
    S = G.session_table(b); idx = F.chained_index(S, b)
    S['dd'] = F.dd_from_high(idx, n=n, min_periods=dd_min_periods)
    S['fall'] = S.ON <= ON_CUT; S['sell'] = S.dd <= DD_CUT; S['q'] = S.fall & S.sell
    return S


def kept_per_year(b, S):
    allx = b.groupby(b.trade_date.dt.year).trade_date.nunique(); kept = S.groupby(S.index.year).size()
    return pd.DataFrame({'dates': allx, 'kept': kept}).fillna(0).astype(int).assign(share=lambda x: (x.kept / x.dates).round(3))


def check():
    """cv-111: the vault path on explore rows; compare with the explore table (row 629's)."""
    os.makedirs(OUT, exist_ok=True); lk = os.path.join(OUT, 'look_check.txt')
    if not os.path.exists(lk):
        open(lk, 'w').write(str(log_look('NQ 2016-09-09..2025-05-16 (explore, already read by row 629)', 'row 630 check (cv-111): the vault code path on explore rows vs the explore table, equality only',
                                         {'equality_check': True}, 'register row 630')))
    print('look', open(lk).read().strip(), flush=True)
    b = bars_from_screen(SL.load('NQ', '2016-09-09', '2025-05-16')); S = build(b)
    E, _, _ = F.table(); E = E[E.index <= pd.Timestamp('2025-05-16')]
    E['q'] = (E.ON <= ON_CUT) & (E.dd <= DD_CUT)
    common = S.index.intersection(E.index); cmp_from = pd.Timestamp('2018-01-01'); c2 = common[common >= cmp_from]
    # prices must be identical; ADR20 may differ because screen_lib.load drops thin-front roll days from the rolling 20-session window (found 12-17 09:10, prereg note)
    px_bad = int(sum((~np.isclose(S.loc[common, c], E.loc[common, c], atol=1e-9)).sum() for c in ('o18', 'c0929', 'o1000', 'c1559', 'hi', 'lo')))
    adr_rel = (S.loc[common, 'adr'] / E.loc[common, 'adr'] - 1).abs()
    q_agree = float((S.loc[c2, 'q'] == E.loc[c2, 'q']).mean()); dd_diff = float((S.loc[c2, 'dd'] - E.loc[c2, 'dd']).abs().max())
    res = dict(hash=file_hash(), common=len(common), only_vault_path=len(S.index.difference(E.index)), only_explore=len(E.index.difference(S.index)), price_mismatch=px_bad,
               adr_rel_diff_median=round(float(adr_rel.median()), 4), adr_rel_diff_p99=round(float(adr_rel.quantile(0.99)), 4), q_agree_from_2018=round(q_agree, 4), dd_max_abs_diff_from_2018=round(dd_diff, 5), q_days_path=int(S.loc[c2, 'q'].sum()), q_days_explore=int(E.loc[c2, 'q'].sum()))
    print(json.dumps(res), flush=True)
    assert px_bad == 0 and q_agree >= 0.95, 'the vault path does not reproduce the explore table: nothing is spent'
    json.dump(res, open(os.path.join(OUT, 'check.json'), 'w'), indent=1); print('check OK', flush=True)


def stats(D, adr_now):
    x = D.R2.to_numpy(float); n = len(x)
    out = dict(n=n)
    if n < 2: return out
    pts_now = x * adr_now; usd_now = pts_now * 2 - COST; usd_then = (D.R2 * D.adr).to_numpy() * 2 - COST
    out.update(R2=float(x.mean()), sd=float(x.std(ddof=1)), down=float((x < 0).mean()), pts_now=float(pts_now.mean()), usd_now=float(usd_now.mean()), usd_then=float(usd_then.mean()),
               med_R2=float(np.median(x)))
    if n >= 5:
        out['ci90'] = VA.block_ci(x, level=0.90); out['hac'] = VA.hac_mean_test(x)
        out['ci90_usd_now'] = VA.block_ci(usd_now, level=0.90)
    return out


def stretches(D):
    q = D[D.q]; rows = []
    if not len(q): return rows
    pos = {d: i for i, d in enumerate(D.index)}; grp, last = 0, None
    for d in q.index:
        if last is not None and pos[d] - pos[last] > 60: grp += 1
        rows.append((grp, d)); last = d
    g = pd.DataFrame(rows, columns=['g', 'd']).set_index('d').join(q[['R2', 'adr']])
    return [dict(first=str(x.index.min().date()), last=str(x.index.max().date()), n=len(x), R2=round(float(x.R2.mean()), 3), down=round(float((x.R2 < 0).mean()), 2)) for _, x in g.groupby('g')]


def context(D):
    """Described only: prior-close VIX9D/VIX >= 1 and VXN/VIX above its prior 250-day median, on qualifying days."""
    q = D[D.q].copy(); out = {}
    for nm, ser in (('vix9d_vix', iv_close('VIX9D') / iv_close('VIX')), ('vxn_vix', iv_close('VXN') / iv_close('VIX'))):
        ser = ser.dropna(); pos = ser.index.searchsorted(q.index, 'left') - 1; ok = pos >= 0
        v = pd.Series(np.where(ok, ser.values[np.clip(pos, 0, None)], np.nan), index=q.index)
        cut = 1.0 if nm == 'vix9d_vix' else None
        if cut is None:
            med = ser.rolling(250, min_periods=125).median(); m = pd.Series(np.where(ok, med.values[np.clip(pos, 0, None)], np.nan), index=q.index); hi = v > m
        else:
            hi = v >= cut
        for lbl, msk in (('high', hi & v.notna()), ('low', (~hi) & v.notna())):
            X = q[msk]; out[f'{nm}_{lbl}'] = dict(n=len(X), R2=round(float(X.R2.mean()), 3) if len(X) else None, down=round(float((X.R2 < 0).mean()), 2) if len(X) else None)
    return out


def report(D, adr_now, label):
    q = D[D.q]; base = D[D.fall]
    r = dict(window=label, sessions=len(D), dd_known=int(D.dd.notna().sum()), sell_sessions=int(D.sell.sum()), fall_days=int(D.fall.sum()), adr_now=adr_now,
             main=stats(q, adr_now), base_all_falls=stats(base, adr_now), dd15=stats(D[D.fall & (D.dd <= -0.15)], adr_now), not_sell_falls=stats(D[D.fall & (D.dd > DD_CUT)], adr_now),
             stretches=stretches(D), context=context(D))
    if r['main']['n'] >= 10:
        h = len(q) // 2; r['halves'] = [round(float(q.R2.iloc[:h].mean()), 3), round(float(q.R2.iloc[h:].mean()), 3)]
    return r


def verdict(m):
    if m['n'] < 20: return 'TOO FEW'
    if m['R2'] > 0 and m['ci90'][0] > 0 and m['usd_now'] > 0: return 'PASS'
    if m['R2'] > 0 and m['hac']['p_one'] <= 0.10: return 'LEAN'
    return 'NOT CONFIRMED'


def adr_today():
    """The rule's own range function on the latest stitched session (full-session ADR20)."""
    b = pd.read_parquet(G.BARS, columns=['open', 'high', 'low', 'close', 'contract', 'trade_date'], filters=[('trade_date', '>=', pd.Timestamp(RECENT[0])), ('trade_date', '<=', pd.Timestamp(RECENT[1]))])
    et = b.index.tz_convert('America/New_York'); b['hm'] = et.hour * 100 + et.minute
    g = b.groupby('trade_date'); rng = (g.high.max() - g.low.min())
    return float(rng.iloc[-20:].mean()), str(rng.index[-1].date())


def show(r):
    print(json.dumps(r, indent=1, default=str), flush=True)


def vault(user_go):
    os.makedirs(OUT, exist_ok=True); rp, lk, ck = (os.path.join(OUT, f) for f in ('vault_result.json', 'look_vault.txt', 'check.json'))
    if os.path.exists(rp): sys.exit('the 2010-2016 vault was already opened for row 630 (' + rp + ')')
    if not user_go: sys.exit("refused: needs --user-go with the user's words")
    if not os.path.exists(ck) or json.load(open(ck))['hash'] != file_hash(): sys.exit('refused: run the check stage on this exact file first (cv-111)')
    look = int(open(lk).read()) if os.path.exists(lk) else log_look(f'NQ {VAULT[0]}..{VAULT[1]} 1-min bars (vault)', 'row 630: LONG 10:00-15:59 after a big overnight fall in a >= 10% sell-off, ONE frozen vault check',
                                                                    {'user_go': user_go, 'vault': True}, 'register row 630 vault')
    open(lk, 'w').write(str(look)); print('look', look, flush=True)
    b = bars_from_screen(SL.load('NQ', VAULT[0], VAULT[1], vault=True)); S = build(b)
    kp = kept_per_year(b, S); print(kp.to_string(), flush=True)
    full = kp[(kp.index > int(VAULT[0][:4])) & (kp.index < int(VAULT[1][:4]))]
    if (full.share < 0.85).any():
        json.dump(dict(look=look, stopped='fewer than 85% of a full year\'s sessions kept', kept=kp.to_dict()), open(rp, 'w'), indent=1); sys.exit('STOPPED before any outcome: session build lost too many days')
    adr_now, adr_day = adr_today(); r = report(S, adr_now, f'vault {VAULT[0]}..{VAULT[1]}'); r.update(look=look, user_go=user_go, adr_day=adr_day, verdict=verdict(r['main']), hash=file_hash())
    S.to_parquet(os.path.join(OUT, 'vault_days.parquet')); json.dump(r, open(rp, 'w'), indent=1, default=str); show(r)


def recent():
    os.makedirs(OUT, exist_ok=True); rp, lk = os.path.join(OUT, 'recent_result.json'), os.path.join(OUT, 'look_recent.txt')
    if os.path.exists(rp): sys.exit('already run: ' + rp)
    look = int(open(lk).read()) if os.path.exists(lk) else log_look(f'NQ {RECENT[0]}..{RECENT[1]} (not blind: row 628 look 1699 saw the live book on these days)',
                                                                    'row 630 secondary: the same long on 2026-06-15..12-16, described; 1-year high = high since 2026-06-15 (sealed not read)', {'blind': False},
                                                                    'register row 630 recent')
    open(lk, 'w').write(str(look)); print('look', look, flush=True)
    b = pd.read_parquet(G.BARS, columns=['open', 'high', 'low', 'close', 'contract', 'trade_date'], filters=[('trade_date', '>=', pd.Timestamp(RECENT[0])), ('trade_date', '<=', pd.Timestamp(RECENT[1]))])
    assert pd.to_datetime(b.trade_date).min() > pd.Timestamp(SEALED[1]), 'sealed window read'
    et = b.index.tz_convert('America/New_York'); b['hm'] = et.hour * 100 + et.minute; b = b.reset_index(drop=True)
    S = build(b, dd_min_periods=1)
    adr_now, adr_day = adr_today(); r = report(S, adr_now, f'2026 {RECENT[0]}..{RECENT[1]}'); r.update(look=look, adr_day=adr_day, verdict_described=verdict(r['main']))
    r['days'] = [dict(d=str(d.date()), ON=round(float(x.ON), 3), dd=round(float(x.dd), 3), R2=round(float(x.R2), 3), pts=round(float(x.R2 * x.adr), 1)) for d, x in S[S.q].iterrows()]
    S.to_parquet(os.path.join(OUT, 'recent_days.parquet')); json.dump(r, open(rp, 'w'), indent=1, default=str); show(r)


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['check']: check()
    elif a[:1] == ['vault']: vault(a[a.index('--user-go') + 1] if '--user-go' in a else None)
    elif a[:1] == ['recent']: recent()
    else: sys.exit(__doc__)
