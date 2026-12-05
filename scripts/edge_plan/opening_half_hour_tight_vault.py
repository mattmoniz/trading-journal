"""The tight stop and target (+-0.10 ADR20) for the 09:59 opening rule: ONE look at 2011-2016 (register row 306; FROZEN spec
docs/STRONG_OPEN_NEXT_TESTS_PREREG_20261205.md section 3; family opening_half_hour_20261204). Same events, entry, horizon, costs and
scoring as the registered rule (opening_half_hour_vault.table / rides, hr-022); only the barrier changes. No other barrier is tried.
Stages:
  check   the run's own code path on 2016-2025 (already read: look 876), as a separate command; must reproduce look 876's minute-bar
          counts (926 events, 521 / 397 / 8) and the built-in recount must equal every ride.
  run     2011-02..2016-09-08, ONCE, needs --user-go; the look is logged before a bar is loaded.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_tight_vault.py <stage>"""
import argparse
import gc
import json
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import opening_half_hour_vault as V  # noqa: E402

SPEC, K_TIGHT, ADR_NOW, ADR_MED = V.RULES['IN_BEFORE'], 0.10, 910.4, V.ADR_TODAY
PREREG, CLAIM = 'docs/STRONG_OPEN_NEXT_TESTS_PREREG_20261205.md', 'opening_half_hour_tight_vault_20261205'
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'opening_half_hour_tight_vault')
LOOK876 = dict(n=926, barriers=[521, 397, 8])                                   # the in-sample minute-bar counts the check must reproduce
NS = V.NS


def recount(B, X, k, horizon):
    """Independent first passage from explicit timestamps (a plain loop, no shared code with drop_anticipation.first_passage):
    +1 the trade's target first, -1 its stop first, 0 neither or both in one bar; also the both-in-one-bar flag and bars to the exit."""
    ns, hi, lo, kk = B.ns.to_numpy(), B.high.to_numpy(float), B.low.to_numpy(float), B.contract.to_numpy()
    out, tie, dur = np.zeros(len(X)), np.zeros(len(X), bool), np.full(len(X), np.nan)
    for n, (t0, e, adr, s) in enumerate(zip(X.start_ns.to_numpy(), X.entry.to_numpy(float), X.adr.to_numpy(float), X.s.to_numpy())):
        i = int(np.searchsorted(ns, t0, 'left')); c0 = kk[i]; up, dn = e + k * adr, e - k * adr
        while i < len(ns) and ns[i] < t0 + horizon * NS and kk[i] == c0:
            a, b = hi[i] >= up, lo[i] <= dn
            if a or b:
                dur[n] = (ns[i] - t0) / NS + 1
                if a and b:
                    tie[n] = True
                else:
                    out[n] = s if a else -s
                break
            i += 1
    return out, tie, dur


def evaluate(stage):
    """NQ and ES sessions of the registered rule scored with the tight barrier (and NQ with the registered one, for parity with look 865)."""
    X = {}
    for root in ('NQ', 'ES'):
        B = V.frame(root, stage); E = V.table(B, SPEC['clock'], SPEC['reading'])
        X[root] = V.rides(B, E, SPEC['delay'], K_TIGHT, SPEC['horizon'])
        if root == 'NQ':
            X['NQ_registered'] = V.rides(B, E, SPEC['delay'], SPEC['k'], SPEC['horizon'])
            for d in (1, 2):
                X[f'NQ_late{d}'] = V.rides(B, E, SPEC['delay'] + d, K_TIGHT, SPEC['horizon'])
            Z = X['NQ']; r, tie, dur = recount(B, Z, K_TIGHT, SPEC['horizon']); X['NQ'] = Z.assign(recount=r, tie=tie, bars_to_exit=dur)
        del B; gc.collect()
    return X


def report(X, stage):
    Z = X['NQ']; ev = Z[Z.fifth]; st = V.stat(Z, X['ES'], stage, ADR_NOW); reg = X['NQ_registered']; rg = reg[reg.fifth]
    same = bool((Z.ride == Z.recount).all()); ties = int(ev.tie.sum()); worst = float(np.where(ev.tie, -1.0, ev.ride).mean())
    al = st['every_session']['always long']; lo, sh = st['by_side']['long'], st['by_side']['short']
    usd_med = V.trio(ev, ADR_MED)[2]; stop_now = 2.0 * (K_TIGHT * ADR_NOW + V.Q.COST); stop_reg = 2.0 * (SPEC['k'] * ADR_NOW + V.Q.COST)
    usd_reg = V.trio(rg, ADR_NOW)[2]
    ok = dict(p=st['p'] < V.ALPHA, floor=st['effect'] >= V.FLOOR, halves=st['halves']['first'][1] > 0 and st['halves']['second'][1] > 0, es=st['es'][1] > 0,
              usd=st['usd_today'] > 0, placebo=st['placebo_share_at_or_above'] < 0.05)
    confirmed = all(ok.values()); holm3 = bool(st['p'] < 0.025)
    verdict = ('CONFIRMED' + ('' if holm3 else ' AT THE STATED BAR ONLY (p between 0.025 and 0.05)')) if confirmed else ('NOT SUPPORTED' if st['effect'] <= 0 else 'SAME DIRECTION, UNDER THE BAR')
    print(f"NQ tight (+-{K_TIGHT} ADR20) events {st['n']}: targets minus stops {st['effect']:+.4f} [90% {st['ci90'][0]:+.4f}, {st['ci90'][1]:+.4f}], one-sided p {st['p']:.4f}, "
          f"target / stop / neither {st['barriers']}, smallest detectable {st['mde']:.3f}")
    print(f"   halves {st['halves']['first'][1]:+.4f} (n {st['halves']['first'][0]}) / {st['halves']['second'][1]:+.4f} (n {st['halves']['second'][0]}); ES {st['es'][1]:+.4f} (n {st['es'][0]}); "
          f"placebo at or above {st['placebo_share_at_or_above']:.4f}; without the 5 best days {st['without_5_best_days'][1]:+.4f}")
    print(f"   long {lo[1]:+.4f} (n {lo[0]}; always-long baseline {al:+.4f}) / short {sh[1]:+.4f} (n {sh[0]}; baseline {-al:+.4f})")
    print('   by year: ' + ', '.join(f"{y} {v[1]:+.3f} (n {v[0]})" for y, v in st['by_year'].items()))
    print('   bands: ' + ', '.join(f"{b} {v[1]:+.4f} (n {v[0]})" for b, v in st['bands'].items()))
    print(f"   dollars a trade, 1 MNQ: {st['usd_today']:+.2f} at ADR20 {ADR_NOW:.0f} (one stop {stop_now:.0f} USD = {st['usd_today'] / stop_now:+.4f} of a stop), {usd_med:+.2f} at ADR20 {ADR_MED:.0f}")
    print(f"   registered barrier, same events ({len(rg)}): {rg.ride.mean():+.4f}, {usd_reg:+.2f} USD = {usd_reg / stop_reg:+.4f} of its {stop_reg:.0f} USD stop")
    print(f"   entry 1 / 2 minutes late: " + ' / '.join(f"{X[f'NQ_late{d}'][X[f'NQ_late{d}'].fifth].ride.mean():+.4f}" for d in (1, 2)))
    print(f"   recount equals every ride: {same} ({len(Z)} sessions); bars touching both barriers among events: {ties}; worst case (each scored a stop) {worst:+.4f}; "
          f"median bars to the exit {np.nanmedian(ev.bars_to_exit):.0f}, share over within 10 bars {float((ev.bars_to_exit <= 10).mean()):.3f}")
    print(f"   BAR: {ok} -> {verdict}; count-all-three (Holm, p under 0.025): {holm3}")
    return dict(stat=st, checks=ok, verdict=verdict, holm3=holm3, recount_equal=same, ties=ties, worst_case=worst, usd_median_adr=usd_med, stop_usd=stop_now,
                registered_same_events=dict(n=int(len(rg)), ride=float(rg.ride.mean()), usd=usd_reg, stop_usd=stop_reg),
                late={d: float(X[f'NQ_late{d}'][X[f'NQ_late{d}'].fifth].ride.mean()) for d in (1, 2)}, median_bars_to_exit=float(np.nanmedian(ev.bars_to_exit)))


def log_look(stage, label, notes):
    a, b = V.WINDOWS[stage]
    lk = dict(family=V.FAMILY, dataWindow=('VAULT ' if stage == 'vault' else '') + f'{a}..{b} NQ+ES 1-min bars with bid / ask volume (full-history stitched series)', kind='EXPLORE', tests=1,
              label=label, script='scripts/edge_plan/opening_half_hour_tight_vault.py', prereg=PREREG, claimSlug=CLAIM, ref=f'opening_half_hour_20261204_tight_{stage}1', notes=notes)
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=V.ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged, nothing read: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def look_once(stage, label, notes):
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, f'look_{stage}.txt')
    if not os.path.exists(mk):
        open(mk, 'w').write(str(log_look(stage, label, notes)) + '\n')
    print('look', open(mk).read().strip(), flush=True)


def check():
    look_once('calib', 'Row 306 check: the tight-barrier run path on 2016-2025 (in-sample, already read by look 876): must reproduce its counts; built-in recount', {'in_sample': True, 'k': K_TIGHT})
    X = evaluate('calib'); res = report(X, 'calib'); st = res['stat']
    good = st['n'] == LOOK876['n'] and st['barriers'] == LOOK876['barriers'] and res['recount_equal']
    json.dump(res, open(os.path.join(OUT, 'check.json'), 'w'), indent=1, default=str)
    print('CHECK ' + ('PASSED' if good else 'FAILED') + f": events {st['n']} (look 876: {LOOK876['n']}), barriers {st['barriers']} (look 876: {LOOK876['barriers']}), recount equal {res['recount_equal']}")
    sys.exit(0 if good else 1)


def run(user_go):
    rp = os.path.join(OUT, 'vault_result.json')
    if os.path.exists(rp):
        sys.exit('the 2011-2016 history was already opened for the tight form (' + rp + ')')
    if not user_go:
        sys.exit("refused: needs --user-go with the user's words")
    cp = os.path.join(OUT, 'check.json')
    if not os.path.exists(cp) or os.path.getmtime(cp) < os.path.getmtime(os.path.abspath(__file__)):
        sys.exit('refused: run the check stage first, after the last edit of this script (cv-111)')
    code = {p: V.sha(p) for p in ('scripts/edge_plan/opening_half_hour_tight_vault.py', 'scripts/edge_plan/opening_half_hour_vault.py', 'scripts/edge_plan/opening_half_hour_vault_rules.json', PREREG)}
    look_once('vault', 'Row 306: the 09:59 opening rule with the tight stop and target (+-0.10 ADR20) on 2011-2016, minute bars, one test against the family bar', {'user_go': user_go, 'vault': True, 'k': K_TIGHT, 'code_sha256_16': code})
    X = evaluate('vault'); X['NQ'].to_parquet(os.path.join(OUT, 'vault_NQ_tight.parquet')); X['ES'].to_parquet(os.path.join(OUT, 'vault_ES_tight.parquet'))
    old = json.load(open(os.path.join(V.OUT, 'vault_result.json')))['registered']['IN_BEFORE']; rg = X['NQ_registered']; rg = rg[rg.fifth]
    print(f"parity with look 865 (registered barrier): events {len(rg)} (865: {old['n']}), targets minus stops {rg.ride.mean():+.6f} (865: {old['effect']:+.6f})", flush=True)
    assert len(rg) == old['n'] and abs(rg.ride.mean() - old['effect']) < 1e-12, 'the registered rule does not reproduce look 865: stop'
    res = report(X, 'vault'); res.update(user_go=user_go, code_sha256_16=code)
    json.dump(res, open(rp, 'w'), indent=1, default=str)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['check', 'run']); ap.add_argument('--user-go', default=None); a = ap.parse_args()
    check() if a.stage == 'check' else run(a.user_go)
