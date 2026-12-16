#!/usr/bin/env python3
"""Row 568: the ONE look at row 557's silver lead (short 1 SIL 11:55 -> 12:00 London) on the held-back months 2025-05-17..2026-12-14.
FROZEN plan docs/SILVER_AUCTION_HELD_BACK_PREREG_20261214.md; the user's go 2026-12-14: "Yes spend silvers back months".
Every piece is row 557's own function (silver_auction_last5.table / xof / CLOCK / SIL, clock_step.load / stat / context, gold_clock_times.adr20; hr-022).
Stages: check (cv-111: this code path on 2019-01-01..2025-05-16 must equal row 557's saved half; records the hash) | run --user-go "<words>" (the spend).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/silver_auction_held_back.py <check|run --user-go "...">"""
import argparse, hashlib, json, os, subprocess, sys
from math import erf, sqrt
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant'), os.path.join(ROOT, 'scripts', 'edge_plan')): sys.path.insert(0, p)
import silver_auction_last5 as SA  # noqa: E402
import gold_clock_times as G  # noqa: E402
import clock_step as CS  # noqa: E402

FAMILY = CLAIM = 'silver_auction_last5_held_back_20261214'; PREREG = 'docs/SILVER_AUCTION_HELD_BACK_PREREG_20261214.md'; SCRIPT = 'scripts/gold_crude/silver_auction_held_back.py'
OUT = os.path.join(ROOT, 'scratch', 'gold_crude', 'silver_auction_held_back'); CHECK = os.path.join(OUT, 'check.json')
SEALED, HELD, WARM, SPLIT = ('2025-05-17', '2026-06-14'), ('2025-05-17', '2026-12-14'), '2025-03-01', '2026-06-15'
CHECK_WIN, CHECK_WARM, OLD_END, ALPHA, FEE_RT = ('2019-01-01', '2025-05-16'), '2018-10-01', '2025-05-16', 0.05, 1.60
HASHED = ('silver_auction_held_back.py', 'silver_auction_last5.py', 'gold_clock_times.py', os.path.join('..', 'edge_plan', 'clock_step.py'), os.path.join('..', 'quant', 'validate.py'), os.path.join('..', 'quant', 'quote_fills.py'))
jd = SA.jd


def file_hash():
    h = hashlib.sha256()
    for f in HASHED: h.update(open(os.path.join(HERE, f), 'rb').read())
    return h.hexdigest()


def saved_half():
    r = json.load(open(os.path.join(ROOT, 'scratch', 'gold_crude', 'silver_auction_last5', 'result.json')))['beside']['halves']['2019-2025']; return int(r['n']), float(r['mean'])


def log_look(lk):
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged, nothing read: ' + r.stderr[-400:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def quote_net(lo, hi):
    """Real quote fills (described): sell the bid at 11:55:00, buy the ask at 11:59:55 London, $1,000 a point, fee 1.60 (scripts/quant/quote_fills.py)."""
    r = subprocess.run([sys.executable, '-I', '-W', 'ignore', 'scripts/quant/quote_fills.py', 'SI', 'Europe/London', '11:55', '11:59', '-1', '1000', str(FEE_RT), lo, 'XLON', hi, '55'], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: return dict(error=r.stderr[-300:])
    Q = pd.read_parquet(os.path.join(ROOT, 'scratch', 'quant', 'quote_fills_SI.parquet')); Q = Q[(Q.date >= pd.Timestamp(lo)) & (Q.date <= pd.Timestamp(hi))]
    if not len(Q): return dict(n=0)
    x = (Q.fill_usd - FEE_RT).to_numpy(float); return dict(n=int(len(x)), net=float(x.mean()), t=float(x.mean() / x.std(ddof=1) * np.sqrt(len(x))), mid_gross=float(Q.mid_usd.mean()),
                                                          spread_ticks_median=float(Q.spr0.median() / 0.005), printed=r.stdout.strip().splitlines()[-3:])


def evaluate(warm, lo, hi, split):
    assert pd.Timestamp(hi) <= pd.Timestamp(HELD[1]), 'end pinned at ' + HELD[1]
    d = CS.load('SI', warm, hi); A = G.adr20(d); T = SA.table(d, A, *SA.CLOCK, lo, hi); x = SA.xof(T); c = CS.stat(x)
    if c.get('mean', 0) > 0 and c.get('p_one', 1) <= ALPHA: v = 'HELD UP'
    elif c.get('mean', 0) > 0: v = 'NOT TOLD APART'
    else: v = 'REVERSED'
    pts = T[-5] - T[0]; net_bar = pts * SA.SIL['usd_per_pt'] - SA.SIL['cost']; days = pd.DatetimeIndex(T.index); h = days < pd.Timestamp(split)
    out = dict(counted=c, verdict=v, beside=dict(sealed_year=CS.stat(x[h]), months_after=CS.stat(x[~h]), usd_bar=dict(gross=float((pts * SA.SIL['usd_per_pt']).mean()), net_at_11_60=float(net_bar.mean())),
                                                  usd_quote_filled=quote_net(lo, hi), by_quarter={str(k): [int(len(g)), round(float(g.mean()), 5)] for k, g in x.groupby(days.to_period('Q'))},
                                                  context_described_no_verdict=CS.context(d, T, x, 'VIX')))
    return json.loads(jd(out)), T.assign(x=x)


def check():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_check.txt')
    if not os.path.exists(mk):
        open(mk, 'w').write(str(log_look(dict(family=FAMILY, kind='EXPLORE', tests=0, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_check',
                                              dataWindow=f'{CHECK_WIN[0]}..{CHECK_WIN[1]} SI 1-min bars + SI ticks (already read by row 557 / the Gemini audit; end-to-end check)',
                                              label="Row 568 check (cv-111): the held-back code path on row 557's 2019-25 half; n and mean must equal the saved half"))))
    d = CS.load('SI', CHECK_WARM, CHECK_WIN[1]); A = G.adr20(d); x = SA.xof(SA.table(d, A, *SA.CLOCK, *CHECK_WIN)); hn, hm = saved_half()
    ok = len(x) == hn and abs(float(x.mean()) - hm) < 1e-12
    print(f'code path {CHECK_WIN}: {len(x)} days mean {x.mean():.7f} | saved {hn} / {hm:.7f} | equal {ok}')
    ev, _ = evaluate('2024-01-02', '2024-04-01', '2024-07-31', '2024-06-01')     # the whole spend path (quotes, context) on old data
    q = ev['beside']['usd_quote_filled']; print('spend path on old data:', ev['counted'].get('n'), 'days; quote fills', json.dumps({k: q.get(k) for k in ('n', 'net', 'spread_ticks_median', 'error')}))
    ok = ok and q.get('n', 0) > 0
    se = float(x.std(ddof=1)) / sqrt(390); cdf = lambda v: 0.5 * (1 + erf(v / sqrt(2)))  # noqa: E731
    print('power at the saved 2019-25 size / full size / half: ' + ' / '.join(f'{1 - cdf(1.6449 - m / se):.0%}' for m in (hm, 0.0073678, hm / 2)))
    print('check', 'PASSED' if ok else 'FAILED')
    if ok: open(CHECK, 'w').write(jd(dict(hash=file_hash(), at=pd.Timestamp.now().isoformat(), se=se)))
    sys.exit(0 if ok else 1)


def run(user_go):
    os.makedirs(OUT, exist_ok=True); rp, mk = os.path.join(OUT, 'result.json'), os.path.join(OUT, 'look_held.txt')
    if os.path.exists(rp): sys.exit('refused: already opened')
    if not user_go: sys.exit("refused: needs --user-go with the user's words")
    if (json.load(open(CHECK)) if os.path.exists(CHECK) else {}).get('hash') != file_hash(): sys.exit('refused: run `check` on this exact code first (cv-111)')
    if not os.path.exists(mk):
        notes = {'user_go': user_go, 'code_sha256': file_hash(), 'alpha': ALPHA}
        a = log_look(dict(family=FAMILY, dataWindow=f'{SEALED[0]}..{SEALED[1]} SI 1-min bars', kind='SEALED', tests=1, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_sealed', notes=notes,
                          label="Row 568: silver's last five minutes before the 12:00 London auction (row 557, unchanged) on the held-back year"))
        open(mk, 'w').write(f'sealed look {a}\n')
        b = log_look(dict(family=FAMILY, dataWindow=f'{SPLIT}..{HELD[1]} SI 1-min bars', kind='EXPLORE', tests=0, script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_post_sealed', notes=notes,
                          label='Row 568: the same look, the months after the sealed year (read together, one result)'))
        open(mk, 'w').write(f'sealed look {a}, post-sealed look {b}\n')
    print(open(mk).read().strip(), flush=True)
    res, T = evaluate(WARM, *HELD, SPLIT); res = dict(user_go=user_go, window=HELD, looks=open(mk).read().strip(), code_sha256=file_hash(), **res)
    T.drop(columns=['t_fire'], errors='ignore').to_parquet(os.path.join(OUT, 'days.parquet')); open(rp, 'w').write(jd(res)); print(jd(res))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['check', 'run']); ap.add_argument('--user-go', default=None); a = ap.parse_args()
    check() if a.stage == 'check' else run(a.user_go)
