#!/usr/bin/env python3
"""Row 569: the ONE look at row 560's silver monthly-level lead on the held-back months (trades 2025-05-17..2026-07-31). FROZEN plan
docs/SILVER_MONTH_HELD_BACK_PREREG_20261214.md; the user's go 2026-12-14: "Yes spend silvers back months". Stage M's own functions with silver registered by stage_m_si (hr-022).
Stages: check (cv-111: row 560's window through this code must equal its saved 219 / +31.16; records the hash) | run --user-go "<words>" (the spend).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/silver_month_held_back.py <check|run --user-go "...">"""
import argparse, hashlib, json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import stage_m_si as MS  # noqa: E402  (registers SI on stage M)
M, stage_e = MS.M, MS.stage_e
FAMILY = CLAIM = 'gold_rule_silver_held_back_20261214'; PREREG = 'docs/SILVER_MONTH_HELD_BACK_PREREG_20261214.md'; SCRIPT = 'scripts/gold_crude/silver_month_held_back.py'
OUT = os.path.join(MS.REPO, 'scratch', 'gold_crude', 'silver_month_held_back'); CHECK = os.path.join(OUT, 'check.json')
D0, REP, KEEP, SEAL_END, D1, ALPHA = pd.Timestamp('2025-03-01'), pd.Timestamp('2025-05-01'), pd.Timestamp('2025-05-17'), pd.Timestamp('2026-06-14'), pd.Timestamp('2026-07-31'), 0.05
HASHED = ('silver_month_held_back.py', 'stage_m_si.py', 'stage_m.py', 'stage_e.py')


def file_hash():
    h = hashlib.sha256()
    for f in HASHED: h.update(open(os.path.join(HERE, f), 'rb').read())
    return h.hexdigest()


def window_trades(root):
    """Trades 2025-05-17..2026-07-31: bars from 2025-03-01 (levels / ADR20), months scanned from their first day, trades before KEEP dropped. Opens the sealed guard ONLY here."""
    M.SEALED = (pd.Timestamp('2100-01-01'), pd.Timestamp('2100-01-02'))
    T, sp, counts = M.trades_for(root, snapped=True, d0=D0, rep=REP, d1=D1, ts_lo=M.session_start_utc(D0), ts_hi=pd.Timestamp(D1 + pd.Timedelta(days=1), tz='UTC'))
    return T[T.date >= KEEP].reset_index(drop=True), counts


def verdict(t):
    m = t.get('mean_day', float('nan'))
    return 'HELD UP' if (m > 0 and t.get('p', 1) <= ALPHA) else 'NOT TOLD APART' if m > 0 else 'REVERSED'


def check():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_check.txt')
    if not os.path.exists(mk):
        open(mk, 'w').write(str(M.log_look(dict(family=FAMILY, kind='EXPLORE', tests=0, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_check',
                                                dataWindow='SI 2011-05-27..2025-05-16 (already read by row 560); end-to-end check', label="Row 569 check (cv-111): row 560's window through this code must equal its saved result"))))
    T, _, _ = M.trades_for('SI', snapped=True, **M.main_window('SI')); F = T[T.fresh]; saved = json.load(open(MS.RESULT))['market']['fresh']
    ok = len(F) == saved['trades'] and abs(float(F.net.mean()) - saved['net_a_trade']) < 1e-9
    print(f"row 560 window via this code: {len(F)} trades net {F.net.mean():.4f} | saved {saved['trades']} / {saved['net_a_trade']:.4f} | equal {ok}")
    sd = saved['sd']; n = 17; se = sd / np.sqrt(n); from math import erf, sqrt
    pw = 1 - 0.5 * (1 + erf((1.6449 - saved['net_a_trade'] / se) / sqrt(2))); print(f'power at +{saved["net_a_trade"]:.2f} with ~{n} trades: {pw:.0%}')
    print('check', 'PASSED' if ok else 'FAILED')
    if ok: open(CHECK, 'w').write(json.dumps(dict(hash=file_hash(), at=pd.Timestamp.now().isoformat(), power=pw)))
    sys.exit(0 if ok else 1)


def run(user_go):
    os.makedirs(OUT, exist_ok=True); rp, mk = os.path.join(OUT, 'result.json'), os.path.join(OUT, 'look_held.txt')
    if os.path.exists(rp): sys.exit('refused: already opened')
    if not user_go: sys.exit("refused: needs --user-go with the user's words")
    if (json.load(open(CHECK)) if os.path.exists(CHECK) else {}).get('hash') != file_hash(): sys.exit('refused: run `check` on this exact code first (cv-111)')
    if not os.path.exists(mk):
        notes = {'user_go': user_go, 'code_sha256': file_hash(), 'alpha': ALPHA}
        a = M.log_look(dict(family=FAMILY, kind='SEALED', tests=1, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_sealed', notes=notes, dataWindow='2025-05-17..2026-06-14 SI 1-min bars',
                            label="Row 569: gold's fresh monthly level rule on silver (row 560, unchanged) on the held-back year"))
        open(mk, 'w').write(f'sealed look {a}\n')
        b = M.log_look(dict(family=FAMILY, kind='EXPLORE', tests=0, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_post_sealed', notes=notes, dataWindow='2026-06-15..2026-07-31 SI 1-min bars (+ GC fire dates / sides only, no gold outcome)',
                            label='Row 569: the same look on 2026-06-15..07-31 (before row 560 recent window), read together'))
        open(mk, 'w').write(f'sealed look {a}, post-sealed look {b}\n')
    print(open(mk).read().strip(), flush=True)
    T, counts = window_trades('SI'); F = T[T.fresh].reset_index(drop=True); t = stage_e.test(F); v = verdict(t)
    G, _ = window_trades('GC'); GF = G[G.fresh]; gside = {(pd.Timestamp(d), int(s)) for d, s in zip(GF.date, GF.side)}   # gold fire dates and sides only (no gold outcome read)
    same = np.array([(pd.Timestamp(d), int(s)) in gside for d, s in zip(F.date, F.side)])
    sealed = F.date <= SEAL_END
    res = dict(user_go=user_go, looks=open(mk).read().strip(), code_sha256=file_hash(), window=['2025-05-17', '2026-07-31'], counts=counts, test=t, verdict=v, fresh=stage_e.describe(F),
               beside=dict(sealed_year=stage_e.describe(F[sealed].reset_index(drop=True)), after=stage_e.describe(F[~sealed].reset_index(drop=True)),
                           gold_same_way=dict(n=int(same.sum()), net=float(F.net[same].mean()) if same.any() else None), other=dict(n=int((~same).sum()), net=float(F.net[~same].mean()) if (~same).any() else None),
                           trades=[dict(date=str(pd.Timestamp(r.date).date()), level=r.level, side=int(r.side), net=round(float(r.net), 2), gold_same_way=bool(s)) for r, s in zip(F.itertuples(), same)]))
    F.assign(gold_same_way=same).to_parquet(os.path.join(OUT, 'trades.parquet'), index=False); open(rp, 'w').write(json.dumps(res, indent=1, default=float)); print(json.dumps(res, indent=1, default=float))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['check', 'run']); ap.add_argument('--user-go', default=None); a = ap.parse_args()
    check() if a.stage == 'check' else run(a.user_go)
