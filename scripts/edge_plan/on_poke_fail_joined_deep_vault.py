#!/usr/bin/env python3
"""Register row 668 (ONE counted test on held-back years; prereg docs/ON_POKE_FAIL_JOINED_DEEP_VAULT_20261217.md): row 666's poke-and-fail, kept only
when ES also pokes its own overnight extreme (arm 'joined') AND the NQ poke is deep (depth >= 0.0965 ADR20, the fixed explore cut), on NQ 2010-03-11..2016-09-08.
The events come from the same real code as rows 666/667 (failed_breaks.find / refusals / context / score; hr-022).
Stages, each its own command (cv-111, hr-023):
  check            the same build + filter on the explore years must reproduce row 667's joined-deep events exactly (268 at 0.0965, +$85.6). Records the code hash.
  count            2010-2016 events built WITHOUT outcomes (no score): counts only, and the power from the explore spread.
  vault --user-go  the ONE look: refused without the user's words, without a check of this exact code, without a count, or if a result exists.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/on_poke_fail_joined_deep_vault.py <stage>"""
import hashlib, json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import failed_breaks as FB  # noqa: E402
ROOT = FB.V.ROOT
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'on_poke_fail_joined_deep_vault')
EXPLORE = os.path.join(ROOT, 'scratch', 'edge_plan', 'on_poke_fail_gates', 'events_readings.parquet')
VLO, VHI, VHALF = '2010-03-11', '2016-09-08', '2013-07-01'
CUT, ALPHA = 0.0965, 0.05                       # FROZEN (prereg): the explore deepest-third cut of the joined pokes (0.096493), a fixed number
FAMILY = CLAIM = 'on_poke_fail_joined_deep_vault_20261217'
PREREG = 'docs/ON_POKE_FAIL_JOINED_DEEP_VAULT_20261217.md'; SCRIPT = 'scripts/edge_plan/on_poke_fail_joined_deep_vault.py'
CODE = [os.path.abspath(__file__)] + [os.path.join(HERE, f) for f in ('failed_breaks.py', 'grind_shakeout.py', 'screen_lib.py')]


def code_hash():
    h = hashlib.sha256()
    for p in CODE: h.update(open(p, 'rb').read())
    return h.hexdigest()


def log_look(lk):
    """the id, or exit; callers write the marker only AFTER this returns (an empty marker once skipped a log)."""
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged, nothing read: ' + r.stderr[-400:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def build(lo, hi, vault, scored):
    """Row 666's events on [lo, hi] (same calls, same order). scored=False stops before any outcome is computed."""
    FB.WIN['S1'] = (570, 900)
    B = FB.L.load('NQ', lo, hi, vault=vault); Vv = FB.GS.volumes('NQ', lo, hi); ES = FB.L.load('ES', lo, hi, vault=vault)
    Z = FB.GS.cash(B, Vv); T = FB.L.sessions(B, mask=(B.et >= FB.C0) & (B.et <= FB.C1), min_bars=300); R = FB.refs(B, Z, T); del B
    E = FB.find(Z, T, R, 'S1'); Ev = FB.context(Z, FB.refusals(E, R, ES, {}), R); Ev['risk_adr'] = Ev.risk / Ev.adr; del ES
    Ev['poke_depth_adr'] = (Ev.level - (Ev.stop + 1)) / Ev.adr                     # row 667's reading, verbatim
    if scored:
        Ev = FB.score(Z, Ev)
    assert Ev.trade_date.min() >= pd.Timestamp(lo) and Ev.trade_date.max() <= pd.Timestamp(hi)
    return Ev


def keep(Ev):
    return Ev[(Ev.arm == 'joined') & (Ev.poke_depth_adr >= CUT)]


def S(X, half):
    x = X.gross.to_numpy(); r = FB.L.summary(x, np.full(len(X), FB.COST_NOW), X.trade_date.to_numpy(), half, (), X.adr.to_numpy())
    w = X.pnl_why; r.update(n=int(len(X)), target=float((w == 'target').mean()), stop=float((w == 'stop').mean()), timed=float((w == 'time').mean()),
                           usd_at_910=float((x.mean() - FB.COST_NOW) * FB.ADR_NOW * 2.0),
                           after_era_cost=float((x - 1.5 * 4 / X.adr.to_numpy()).mean()))   # adr is in NQ ticks: 1.5 points = 6 ticks at the era's own range
    return r


def check():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_check.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        _id = str(log_look(dict(family=FAMILY, dataWindow=f'NQ+ES {FB.LO}..{FB.HI} 1-min bars (explore, already read by rows 666/667; reproduction check)', kind='EXPLORE', tests=0,
                                              label='Row 668 check (cv-111): the vault code path on explore rows must reproduce row 667 joined-deep exactly', script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY + '_check',
                                              notes={'equality_check': True})))
        open(mk, 'w').write(_id + '\n')
    print('look', open(mk).read().strip(), flush=True)
    Ev = keep(build(FB.LO, FB.HI, False, True)); Ref = pd.read_parquet(EXPLORE); Ref = Ref[(Ref.arm == 'joined') & (Ref.poke_depth_adr >= CUT)]
    a = Ev.sort_values('trade_date').reset_index(drop=True); b = Ref.sort_values('trade_date').reset_index(drop=True)
    same = len(a) == len(b) and (a.trade_date.to_numpy() == b.trade_date.to_numpy()).all() and np.allclose(a.gross.to_numpy(float), b.gross.to_numpy(float), atol=1e-12)
    r = S(a, FB.HALF); print(f"explore joined + deep: n {r['n']} (reference {len(b)}), after cost {r['mean']:+.4f} ADR20, ~${r['usd_at_910']:+.2f} a trade; identical to row 667's events: {same}")
    assert same and len(a) >= 260, 'CHECK FAILED'                                # 268 at the frozen 0.0965 (the 269th sits at 0.096493)
    json.dump(dict(hash=code_hash(), at=pd.Timestamp.now().isoformat(), n=int(len(a)), mean=r['mean'], sd=float((a.gross - FB.COST_NOW).std())), open(os.path.join(OUT, 'check_ok.json'), 'w'))
    print('check PASSED (explore numbers, already read); code hash recorded')


def count():
    os.makedirs(OUT, exist_ok=True); ok = json.load(open(os.path.join(OUT, 'check_ok.json'))); mk = os.path.join(OUT, 'look_count.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        _id = str(log_look(dict(family=FAMILY, dataWindow=f'VAULT NQ+ES {VLO}..{VHI} 1-min bars: event COUNT only, no outcome computed', kind='EXPLORE', tests=0,
                                              label='Row 668 count (hr-023): 2010-2016 poke-and-fail events built without score(); counts + power only', script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY + '_count',
                                              notes={'outcome_blind': True})))
        open(mk, 'w').write(_id + '\n')
    print('look', open(mk).read().strip(), flush=True)
    Ev = build(VLO, VHI, True, False); assert 'gross' not in Ev.columns and 'pnl_why' not in Ev.columns
    K = keep(Ev); n = int(len(K)); sd = ok['sd']; mde = (1.645 + 0.842) * sd / np.sqrt(max(n, 1)); half_eff = ok['mean'] / 2
    pw = lambda eff: float(1 - __import__('scipy.stats', fromlist=['norm']).norm.cdf(1.645 - eff / (sd / np.sqrt(n))))
    res = dict(all_pokes=int(len(Ev)), joined=int((Ev.arm == 'joined').sum()), kept=n, kept_halves=[int((K.trade_date < pd.Timestamp(VHALF)).sum()), int((K.trade_date >= pd.Timestamp(VHALF)).sum())],
               by_year=K.trade_date.dt.year.value_counts().sort_index().to_dict(), long=int((K.f == 1).sum()), short=int((K.f == -1).sum()),
               mde80_adr=float(mde), mde80_usd=float(mde * FB.ADR_NOW * 2), power_full_effect=pw(ok['mean']), power_half_effect=pw(half_eff), hash=code_hash())
    json.dump(res, open(os.path.join(OUT, 'count.json'), 'w'), indent=1, default=int); print(json.dumps(res, default=int))


def vault(user_go):
    rp, mk = os.path.join(OUT, 'vault_result.json'), os.path.join(OUT, 'look_vault.txt')
    if os.path.exists(rp): sys.exit('refused: the 2010-2016 look of row 668 was spent (' + rp + ')')
    if not user_go: sys.exit("refused: needs --user-go with the user's words")
    ok = json.load(open(os.path.join(OUT, 'check_ok.json'))); cn = json.load(open(os.path.join(OUT, 'count.json')))
    if ok.get('hash') != code_hash() or cn.get('hash') != code_hash(): sys.exit('refused: run check and count on this exact code first (cv-111)')
    if os.path.exists(mk) and open(mk).read().strip() not in ('', 'None'): print('resuming under', open(mk).read().strip(), flush=True)
    else:
        _id = str(log_look(dict(family=FAMILY, dataWindow=f'VAULT NQ+ES {VLO}..{VHI} 1-min bars (never opened for this trade)', kind='EXPLORE', tests=1,
                                              label='Row 668: the ONE 2010-2016 look, poke-and-fail joined by ES with depth >= 0.0965 ADR20', script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
                                              notes={'user_go': user_go, 'code_sha256': code_hash(), 'cut': CUT, 'events_counted': cn['kept']})))
        open(mk, 'w').write(_id + '\n')
        print('look', open(mk).read().strip(), flush=True)
    Ev = build(VLO, VHI, True, True); Ev.to_parquet(os.path.join(OUT, 'vault_events.parquet')); K = keep(Ev); assert len(K) == cn['kept']
    r = S(K, VHALF); passed = bool(r['mean'] > 0 and r['p_one'] <= ALPHA and min(r['halves']) > 0)
    desc = {'all_pokes': S(Ev, VHALF), 'all_joined': S(Ev[Ev.arm == 'joined'], VHALF), 'joined_shallow': S(Ev[(Ev.arm == 'joined') & (Ev.poke_depth_adr < CUT)], VHALF),
            'refused_deep': S(Ev[(Ev.arm == 'refused') & (Ev.poke_depth_adr >= CUT)], VHALF), 'kept_long': S(K[K.f == 1], VHALF), 'kept_short': S(K[K.f == -1], VHALF)}
    res = dict(main=r, passed=passed, verdict='HELD ON 2010-2016' if passed else 'NOT CONFIRMED ON 2010-2016', desc=desc, user_go=user_go, look=open(mk).read().strip(), code_sha256=code_hash())
    json.dump(res, open(rp, 'w'), indent=1, default=float)
    print(f"COUNTED joined + deep 2010-2016: n {r['n']} after cost {r['mean']:+.4f} ADR20 (90% {r['ci90'][0]:+.4f}..{r['ci90'][1]:+.4f}) p {r['p_one']:.3f}; halves {r['halves'][0]:+.4f} / {r['halves'][1]:+.4f}; "
          f"target {r['target']:.3f} stop {r['stop']:.3f} time {r['timed']:.3f}; ~${r['usd_at_910']:+.2f} a trade at ADR20 910; at the era's own cost {r['after_era_cost']:+.4f} -> {res['verdict']}")
    print('  by year', r.get('by_year'))
    for k, v in desc.items(): print(f"  {k}: n {v['n']} after cost {v['mean']:+.4f} (p {v['p_one']:.3f}) ~${v['usd_at_910']:+.2f}")


if __name__ == '__main__':
    a = sys.argv[1:]
    if a == ['check']: check()
    elif a == ['count']: count()
    elif a[:1] == ['vault'] and len(a) == 3 and a[1] == '--user-go': vault(a[2])
    else: print(__doc__)
