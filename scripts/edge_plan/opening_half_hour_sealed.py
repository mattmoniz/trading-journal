"""The opening half hour entered at 09:59 on the HELD-BACK data: the sealed year 2025-05-17..2026-06-14 plus the months after it through
2026-12-04 (register row 298; FROZEN prereg docs/OPENING_HALF_HOUR_FORWARD_PREREG_20261204.md part A; family opening_half_hour_20261204).
ONE look, only on the user's explicit go. Row 296 (look 865) confirmed the rule on 2011-2016; this is the last untouched history, and the
only data at today's index level. About 155 trades: enough to see the effect gone, not enough to prove it alone (prereg A3), so the
verdict has four pre-set zones instead of pass / fail.
The rule is the frozen one, through the frozen functions (opening_half_hour_vault.table / rides; hr-022). Bars are loaded from 2025-01-01:
the sessions before 2025-05-17 give the reference readings only, and no outcome is computed for them.
Stages:
  selftest        synthetic only.
  check           cv-111: this exact code path, end to end, on an explore window of the same shape; must reproduce the frozen full-window
                  path's rows exactly. Records this script's hash. A SEPARATE command from the spend.
  run --user-go   the spend: refused without the user's words, without a check of this exact script, or if a result exists.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_sealed.py <stage>"""
import argparse
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import opening_half_hour_vault as V  # noqa: E402   the frozen rule
import opening_half_hour_forward as F  # noqa: E402   the same pre-set zones and bootstrap as the forward reads

SPEC, REF, FLOOR, ALPHA = F.SPEC, F.REF, F.FLOOR, 0.05
HELD = ('2025-05-17', '2026-12-04')                 # the sealed year + the months after it, end pinned (cv-021); the forward log starts 2026-12-07
SPLIT = V.SEALED[1]                                 # 2026-06-14: the two parts are reported side by side
REF_FROM = '2025-01-01'                             # reference readings only (explore history)
CHECK_WIN, CHECK_REF_FROM, CHECK_SPLIT = ('2023-10-25', '2025-05-16'), '2023-06-12', '2024-11-22'      # an explore window of the same shape
PREREG = 'docs/OPENING_HALF_HOUR_FORWARD_PREREG_20261204.md'
CLAIM = 'opening_half_hour_sealed_20261204'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'opening_half_hour_sealed')
CHECK = os.path.join(OUT, 'check_ok.json')
NAMES = {'CONFIRMED FORWARD': 'CONFIRMED ON ITS OWN', 'TRACKING': 'CONSISTENT WITH ITS HISTORY'}
BAR_COLS = F.BAR_COLS
# Amendment A1 (2026-12-05, written before the look): the tight form (+-0.10 ADR20; confirmed on 2011-2016 by look 883) as a THIRD reading.
# Its own history effect (minute bars 2011-2025 pooled, n 1525: +0.1339 x 926 and +0.1469 x 599); half the alpha; gated by the primary.
K_TIGHT, REF_TIGHT, A_TIGHT, ADR_NOW = 0.10, 0.1390, 0.025, 910.4


def file_hash():
    h = hashlib.sha256()
    for p in (os.path.abspath(__file__),) + tuple(os.path.join(ROOT, x) for x in F.CODE):
        h.update(open(p, 'rb').read())
    return h.hexdigest()


def load(root, a, b, held):
    """stitched minutes of [a, b]. held=False: the window must stay out of the sealed year (check); held=True: only the spend may call it."""
    a, b = pd.Timestamp(a), pd.Timestamp(b); s0, s1 = (pd.Timestamp(x) for x in V.SEALED)
    assert held or b < s0 or a > s1, 'refused: this path may not load the held-back year'
    d = pd.read_parquet(os.path.join(V.STITCHED, f'stitched_1m_{root}.parquet'), columns=BAR_COLS, filters=[('trade_date', '>=', a), ('trade_date', '<=', b)])
    td = pd.to_datetime(d.trade_date); assert len(d) and td.min() >= a and td.max() <= b
    cal = pd.read_parquet(os.path.join(V.STITCHED, f'roll_{root}.parquet'), columns=['trade_date', 'thin_front'])
    return V.frame_from(d, cal[cal.thin_front.astype(bool)].trade_date)


def sessions(B, lo, hi, k=None):
    """The frozen rule's sessions in [lo, hi] with rides. Sessions before lo are the reference only: no outcome is computed for them."""
    E = V.table(B, SPEC['clock'], SPEC['reading'])
    E = E[(E.trade_date >= pd.Timestamp(lo)) & (E.trade_date <= pd.Timestamp(hi))].reset_index(drop=True)
    return V.rides(B, E, SPEC['delay'], SPEC['k'] if k is None else k, SPEC['horizon'])


def shares(x, days, ref):
    """F.boot_shares with the history's effect passed in (the tight form has its own). Same bootstrap, same seed."""
    x = np.asarray(x, float); d = pd.to_datetime(pd.Series(days))
    a, b = V.Q.boot_mean(x, d.to_numpy(), seed=V.SEED), V.Q.boot_mean(x, d.dt.to_period('M').astype(str).to_numpy(), seed=V.SEED)
    f = lambda g: max(float(g(a).mean()), float(g(b).mean()), 1.0 / len(a))          # noqa: E731
    return dict(p0=f(lambda m: m <= 0), p_ref=f(lambda m: m >= ref), p_neg=f(lambda m: m >= 0), ci90=[float(np.percentile(a, 5)), float(np.percentile(a, 95))])


def band_stats(Z, Zy, ref=None, alpha=ALPHA):
    """One band's events: effect, intervals, the four-zone verdict. Zy = the same band on ES."""
    if len(Z) < 10:
        return dict(n=int(len(Z)))
    m = float(Z.ride.mean()); usd = float(2 * ((Z.gross / Z.adr).mean() * V.ADR_TODAY - V.Q.COST)); sh = F.boot_shares(Z.ride, Z.trade_date) if ref is None else shares(Z.ride, Z.trade_date, ref); es = float(Zy.ride.mean()) if len(Zy) else float('nan')
    z = F.zone(m, sh['p0'], sh['p_ref'], sh['p_neg'], alpha, es, usd)
    return dict(n=int(len(Z)), effect=m, ci90=sh['ci90'], p_no_effect=sh['p0'], p_history_effect=sh['p_ref'], barriers=[int((Z.ride > 0).sum()), int((Z.ride < 0).sum()), int((Z.ride == 0).sum())],
                usd_today=usd, usd_actual=float(2 * (Z.gross.mean() - V.Q.COST)), usd_adr_now=float(2 * ((Z.gross / Z.adr).mean() * ADR_NOW - V.Q.COST)), es=[int(len(Zy)), es], ref=REF if ref is None else ref, zone=NAMES.get(z, z))


def tri(Z):
    return [int(len(Z)), float(Z.ride.mean()) if len(Z) else float('nan'), float(2 * (Z.gross.mean() - V.Q.COST)) if len(Z) else float('nan')]


def evaluate(X, Y, split, Xt=None, Yt=None):
    """X / Y: NQ / ES sessions with rides. Primary = the registered events (top / bottom fifth). Secondary (fixed sequence) = the outer tenth:
    it can be called CONFIRMED only if the primary is; otherwise its zone is reported as descriptive."""
    out_ = lambda q: q[(q.p - 0.5).abs() >= F.OUTER]                                # noqa: E731
    Z, Zy = X[X.fifth], Y[Y.fifth]; pr = band_stats(Z, Zy); se = band_stats(out_(X), out_(Y)); s = pd.Timestamp(split)
    if se.get('zone') == 'CONFIRMED ON ITS OWN' and pr.get('zone') != 'CONFIRMED ON ITS OWN':
        se['zone'] = 'CONSISTENT WITH ITS HISTORY'; se['note'] = 'its own interval clears zero, but the primary did not: not called confirmed (fixed sequence)'
    ti = None
    if Xt is not None:                                                           # amendment A1: the tight form on the same events, its own reference, alpha 0.025, gated by the primary
        ti = band_stats(Xt[Xt.fifth], Yt[Yt.fifth], REF_TIGHT, A_TIGHT)
        if ti.get('zone') == 'CONFIRMED ON ITS OWN' and pr.get('zone') != 'CONFIRMED ON ITS OWN':
            ti['zone'] = 'CONSISTENT WITH ITS HISTORY'; ti['note'] = 'its own interval clears zero at 0.025, but the primary did not: not called confirmed (gated by the primary)'
    nx = X[((X.p - 0.5).abs() >= 0.3) & ((X.p - 0.5).abs() < F.OUTER)]; mid = X[(X.p - 0.5).abs() < 0.3]
    rng = np.random.default_rng(V.SEED + 11); pl = np.array([(Z.ride.to_numpy() * rng.choice([-1.0, 1.0], len(Z))).mean() for _ in range(2000)]) if len(Z) else np.array([np.nan])
    return dict(primary=pr, outer_tenth=se, tight=ti, next_tenth=tri(nx), middle=tri(mid), parts={'through ' + str(s.date()): tri(Z[Z.trade_date <= s]), 'after it': tri(Z[Z.trade_date > s])},
                long=tri(Z[Z.s == 1]), short=tri(Z[Z.s == -1]), always_long=float(np.where(X.s == 1, X.ride, -X.ride).mean()) if len(X) else float('nan'),
                coin_flip_share_at_or_above=float((pl >= Z.ride.mean()).mean()) if len(Z) else float('nan'), ref_effect=REF,
                sessions=[int(len(X)), str(X.trade_date.min().date()), str(X.trade_date.max().date())] if len(X) else [0, None, None])


def show(res):
    p, o = res['primary'], res['outer_tenth']
    print(f"sessions with a reading {res['sessions']}")
    for name, r in (('PRIMARY every one-sided opening (the registered fifth)', p), ('SECONDARY only the most one-sided tenth', o)) + ((('TIGHT FORM +-0.10 ADR20, every one-sided opening (amendment A1)', res['tight']),) if res.get('tight') else ()):
        if r.get('n', 0) < 10:
            print(f"{name}: n {r.get('n', 0)} (too few)"); continue
        print(f"{name}: targets minus stops {r['effect']:+.3f} [90% {r['ci90'][0]:+.3f}, {r['ci90'][1]:+.3f}] n {r['n']} target / stop / neither {r['barriers']} | "
              f"p(no effect) {r['p_no_effect']:.4f}, p(history's {r.get('ref', REF):+.4f}) {r['p_history_effect']:.4f} | $ per trade: 1 MNQ as traded {r['usd_actual']:+.2f}, at ADR20 638 {r['usd_today']:+.2f}, at ADR20 910 {r['usd_adr_now']:+.2f} | ES [n, ride] {r['es']} | ZONE: {r['zone']} {r.get('note', '')}")
    print(f"next tenth {res['next_tenth']} | middle three fifths {res['middle']} | parts {res['parts']} | long {res['long']} short {res['short']} | always long {res['always_long']:+.3f} | coin-flip direction at or above {res['coin_flip_share_at_or_above']:.4f}", flush=True)


def log_look(lk):
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged, nothing read: ' + r.stderr[-400:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def check():
    """cv-111: the spend's own code path (load -> sessions -> evaluate -> show) on explore history; rows must equal the frozen full-window path."""
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_check.txt')
    if not os.path.exists(mk):
        open(mk, 'w').write(str(log_look(dict(family=V.FAMILY, dataWindow=f'{CHECK_WIN[0]}..{CHECK_WIN[1]} NQ+ES 1-min bars (explore history already read; end-to-end check of the held-back-year code path)', kind='EXPLORE', tests=0,
                                              label='Row 298 check (cv-111): the held-back-year code path end to end on explore rows, equality with the frozen full-window rule', script='scripts/edge_plan/opening_half_hour_sealed.py',
                                              prereg=PREREG, claimSlug=CLAIM, ref='opening_half_hour_20261204_sealed_check1', notes={'equality_check': True}))) + '\n')
    print('look', open(mk).read().strip(), flush=True); X, T = {}, {}; cols = ['er', 'p', 's', 'fifth', 'adr', 'entry', 'ride', 'gross']
    for root in ('NQ', 'ES'):
        Bw = load(root, CHECK_REF_FROM, CHECK_WIN[1], held=False); X[root] = sessions(Bw, *CHECK_WIN); T[root] = sessions(Bw, *CHECK_WIN, k=K_TIGHT); Bf = V.frame(root, 'calib'); Ef = V.table(Bf, SPEC['clock'], SPEC['reading'])
        for lab, W, k in (('registered', X[root], SPEC['k']), ('tight', T[root], K_TIGHT)):
            full = V.rides(Bf, Ef, SPEC['delay'], k, SPEC['horizon']); full = full[(full.trade_date >= pd.Timestamp(CHECK_WIN[0])) & (full.trade_date <= pd.Timestamp(CHECK_WIN[1]))]
            M = full.merge(W, on='trade_date', suffixes=('_f', '_w'), how='outer', indicator=True)
            same = bool((M._merge == 'both').all() and all(np.allclose(M[c + '_f'].to_numpy(float), M[c + '_w'].to_numpy(float), rtol=0, atol=1e-9) for c in cols))
            print(f'{root} {lab}: sessions {len(M)}, in both {int((M._merge == "both").sum())}, every column equal to the frozen full-window path: {same}'); assert same, 'CHECK FAILED'
        del Bw, Bf
    res = evaluate(X['NQ'], X['ES'], CHECK_SPLIT, T['NQ'], T['ES']); show(res); assert res['tight']['n'] == res['primary']['n']
    assert res['primary']['n'] > 100 and res['primary']['zone'] in ('CONFIRMED ON ITS OWN', 'CONSISTENT WITH ITS HISTORY', 'UNDECIDED', 'WEAKER THAN ITS HISTORY', 'NEGATIVE')
    json.dump(dict(hash=file_hash(), at=pd.Timestamp.now().isoformat(), n=res['primary']['n']), open(CHECK, 'w'))
    print('check PASSED on explore rows (the numbers above are explore history, not the held-back data); script hash recorded')


def run(user_go):
    os.makedirs(OUT, exist_ok=True); rp = os.path.join(OUT, 'sealed_result.json'); mk = os.path.join(OUT, 'look_sealed.txt')
    if os.path.exists(rp):
        sys.exit('refused: the held-back data was already opened for this rule (' + rp + ')')
    if not user_go:
        sys.exit("refused: needs --user-go with the user's words")
    ok = json.load(open(CHECK)) if os.path.exists(CHECK) else {}
    if ok.get('hash') != file_hash():
        sys.exit('refused: run the separate `check` stage on this exact script first (cv-111)')
    if os.path.exists(mk):
        print('resuming under', open(mk).read().strip(), flush=True)                 # spent, crashed before a result was saved: no second look
    else:
        notes = {'user_go': user_go, 'code_sha256': file_hash(), 'rule': SPEC, 'ref_effect': REF, 'amendment_A1': {'tight_k': K_TIGHT, 'ref_tight': REF_TIGHT, 'alpha_tight': A_TIGHT, 'gated_by_primary': True}}
        a = log_look(dict(family=V.FAMILY, dataWindow=f'{V.SEALED[0]}..{V.SEALED[1]}', kind='SEALED', tests=3, label='Row 298: the opening half hour entered at 09:59 on the sealed year, frozen rule of look 865 (primary the fifth, secondary the outer tenth; amendment A1: third the tight +-0.10 ADR20 form at alpha 0.025, gated by the primary)',
                          script='scripts/edge_plan/opening_half_hour_sealed.py', prereg=PREREG, claimSlug=CLAIM, ref='opening_half_hour_20261204_sealed', notes=notes))
        b = log_look(dict(family=V.FAMILY, dataWindow=f'2026-06-15..{HELD[1]} NQ+ES 1-min bars (the months after the sealed year)', kind='EXPLORE', tests=0, label='Row 298: the same look, the months after the sealed year (read together with it, one result)',
                          script='scripts/edge_plan/opening_half_hour_sealed.py', prereg=PREREG, claimSlug=CLAIM, ref='opening_half_hour_20261204_post_sealed', notes=notes))
        open(mk, 'w').write(f'sealed look {a}, post-sealed look {b}\n'); print(open(mk).read().strip(), flush=True)
    X, T = {}, {}
    for root in ('NQ', 'ES'):
        B = load(root, REF_FROM, HELD[1], held=True); X[root] = sessions(B, *HELD); T[root] = sessions(B, *HELD, k=K_TIGHT); del B
        X[root].to_parquet(os.path.join(OUT, f'sealed_{root}.parquet')); T[root].to_parquet(os.path.join(OUT, f'sealed_{root}_tight.parquet'))
    res = evaluate(X['NQ'], X['ES'], SPLIT, T['NQ'], T['ES']); res.update(user_go=user_go, code_sha256=file_hash(), window=HELD)
    json.dump(res, open(rp, 'w'), indent=1, default=str); show(res)


def selftest():
    d = V.vsynth(330, 21); days = sorted(pd.to_datetime(d.trade_date).unique()); lo, hi = days[150], days[-1]
    B = V.frame_from(d); X = sessions(B, lo, hi); full = V.rule_events(B, SPEC); full = full[full.trade_date >= lo].reset_index(drop=True)
    assert len(X) == len(full) > 150 and X.trade_date.min() >= lo and np.allclose(X.ride.to_numpy(float), full.ride.to_numpy(float)) and np.allclose(X.p.to_numpy(float), full.p.to_numpy(float))
    print('S1 sessions in the window equal the frozen rule on the whole frame; nothing before the window start has an outcome')
    res = evaluate(X, X, days[240]); show(res)
    assert res['primary']['zone'] in ('CONSISTENT WITH ITS HISTORY', 'UNDECIDED', 'WEAKER THAN ITS HISTORY', 'NEGATIVE') and sum(res['primary']['barriers']) == res['primary']['n'] and res['parts']['through ' + str(pd.Timestamp(days[240]).date())][0] + res['parts']['after it'][0] == res['primary']['n']
    print('S2 pure noise is not called confirmed; the two parts add up to the primary')
    zs = []
    for seed in range(40, 52):
        Bp = V.frame_from(V.vsynth(390, seed, plant=True)); dd = sorted(Bp.trade_date.unique()); Xp = sessions(Bp, dd[60], dd[-1]); zs.append(evaluate(Xp, Xp, dd[250])['primary'])
    conf = np.mean([z['zone'] == 'CONFIRMED ON ITS OWN' for z in zs]); print('S3 a strong planted carry-on (12 seeds): effect %.3f on average, CONFIRMED ON ITS OWN in %.2f' % (np.mean([z['effect'] for z in zs]), conf)); assert conf >= 0.75
    r = dict(n=80, zone='CONFIRMED ON ITS OWN'); pr = dict(zone='CONSISTENT WITH ITS HISTORY')
    assert NAMES['CONFIRMED FORWARD'] == 'CONFIRMED ON ITS OWN' and F.zone(0.2, 0.01, 0.9, 0.99, ALPHA, 0.1, 50.0) == 'CONFIRMED FORWARD' and F.zone(0.2, 0.06, 0.9, 0.94, ALPHA, 0.1, 50.0) == 'TRACKING' and r['zone'] != pr['zone']
    try:
        load('NQ', '2025-01-01', '2025-06-30', held=False); raise SystemExit('S4 failed: the check path loaded the held-back year')
    except AssertionError:
        pass
    print('S4 the check path refuses any window that touches the held-back year; zone names ok')
    Xt = sessions(B, lo, hi, k=K_TIGHT); r2 = evaluate(X, X, days[240], Xt, Xt); g = dict(n=80, zone='CONFIRMED ON ITS OWN')
    assert r2['tight']['n'] == r2['primary']['n'] and r2['tight']['ref'] == REF_TIGHT and r2['primary'] == res['primary'] and r2['outer_tenth'] == res['outer_tenth'] and r2['tight']['zone'] != 'CONFIRMED ON ITS OWN'
    assert F.zone(0.2, 0.03, 0.9, 0.97, A_TIGHT, 0.1, 50.0) == 'TRACKING' and F.zone(0.2, 0.02, 0.9, 0.98, A_TIGHT, 0.1, 50.0) == 'CONFIRMED FORWARD' and g['zone']
    print('S5 amendment A1: the tight form is scored on the same events with its own reference and alpha 0.025; adding it leaves the primary and the secondary unchanged; noise is not confirmed')
    print('selftest: 5/5 pass')


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['selftest', 'check', 'run']); ap.add_argument('--user-go', default=None); a = ap.parse_args()
    {'selftest': selftest, 'check': check, 'run': lambda: run(a.user_go)}[a.stage]()


if __name__ == '__main__':
    main()
