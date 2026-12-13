"""Stat book DAY OUTLOOK (register row 476, FROZEN prereg docs/STATBOOK_OUTLOOK_PREREG_20261212.md).

'Days like today': at 09:30 ('open') and 10:30 ('ib') find the past NQ sessions that matched today on several readings AT ONCE (stacking single
stats double counts: a narrow IB and a small overnight range are mostly the same days), dropping the least important reading until MIN_N days
match, and report how those days went next to how ALL prior days went. Every live outlook is frozen in table statbook_outlook and graded nightly.

ONE feature function (codes_for) and ONE outcome function (outcomes_for) serve the history table, the walk-forward check and the live reading
(hr-022). Thirds are causal: each value against the PRIOR 252 rows of the table (pct_vs; hr-003). Informational only: nothing trades on it.

Usage (scratch/.venv/bin/python -I -W ignore scripts/statbook/outlook.py ...):
  table      rebuild scratch/statbook/outlook_days_NQ.parquet from the nightly cache (outcome-blind for the codes; outcomes stored for matching)
  walk       the one EXPLORE walk-forward check (logs its look first) -> scratch/statbook/outlook_wf.json
  grade      grade finished live outlooks in statbook_outlook -> scratch/statbook/outlook_score.json (FORWARD look, tests=0)
  nightly    table + grade
  selftest   prefix invariance (causality) + live-path parity on recent days
"""
import os, sys, json, subprocess, argparse
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(REPO, 'scripts', 'quant')); sys.path.insert(0, os.path.join(REPO, 'scripts', 'ml_meta_labeling'))
import days as DY  # noqa: E402

SB = os.path.join(REPO, 'scratch', 'statbook')
TBL = os.path.join(SB, 'outlook_days_NQ.parquet'); WF = os.path.join(SB, 'outlook_wf.json'); SCORE = os.path.join(SB, 'outlook_score.json')
FAMILY = 'statbook_outlook_20261212'; PREREG = 'docs/STATBOOK_OUTLOOK_PREREG_20261212.md'
MIN_N = 30; REF_N = 252; REF_MIN = 60; IB = 60; WF_FROM = '2017-01-03'
CPS = {'open': 0, 'ib': IB}
CP_CLOCK = {'open': '09:30', 'ib': '10:30'}
ORDER = {'open': ['loc_on', 'onr', 'gap', 'loc_pd', 'vix'],
         'ib': ['ibw', 'ibpos', 'loc_on', 'onr', 'gap', 'vix', 'loc_pd']}
FEAT_NAME = {'loc_on': 'where the open sits in the overnight range', 'loc_pd': "open vs yesterday's range", 'onr': 'overnight range size', 'gap': 'gap',
             'vix': 'VIX group', 'ibw': 'first-hour width', 'ibpos': 'where 10:30 sits in the first hour'}
FEAT_WORD = {'loc_on': ['opened in the bottom third of the overnight range', 'opened in the middle of the overnight range', 'opened in the top third of the overnight range'],
             'loc_pd': ["opened below yesterday's low", "opened inside yesterday's range", "opened above yesterday's high"],
             'onr': ['small overnight range', 'middle-sized overnight range', 'large overnight range'],
             'gap': ['no real gap', 'middle gap up', 'big gap up', 'middle gap down', 'big gap down'],
             'vix': ['low VIX', 'middle VIX', 'high VIX'],
             'ibw': ['narrow first hour', 'middle-width first hour', 'wide first hour'],
             'ibpos': ['10:30 price in the bottom third of the first hour', '10:30 price in the middle of the first hour', '10:30 price in the top third of the first hour']}
FEATS = ['loc_on', 'loc_pd', 'onr', 'gap', 'vix', 'ibw', 'ibpos']
# outcome key -> (checkpoint, label, kind, needs: today's condition on codes / state)
OUT = {'dt': ('both', 'day type', 'class3'),
       'onh': ('open', 'reaches the overnight high', 'bin'), 'onl': ('open', 'reaches the overnight low', 'bin'),
       'pdh': ('open', "trades at yesterday's high", 'bin'), 'pdl': ('open', "trades at yesterday's low", 'bin'),
       'gf': ('open', "fills the gap (back to yesterday's close)", 'bin'), 'up': ('open', 'closes above the open', 'bin'),
       'brk': ('ib', 'first-hour break', 'class4'), 'hin': ('ib', "the day's high is already in (made in the first hour)", 'bin'),
       'lin': ('ib', "the day's low is already in (made in the first hour)", 'bin'),
       'gf2': ('ib', "fills the gap after 10:30", 'bin'), 'up2': ('ib', 'closes above the 10:30 price', 'bin')}
DT_WORD = ['quiet', 'normal', 'big']; BRK_WORD = ['no break either side', 'breaks up only', 'breaks down only', 'breaks both sides']
VIXC = {'lowVIX': 0, 'midVIX': 1, 'highVIX': 2}


def pct_vs(ref, x):
    """Share of the reference values strictly below x (the trailing_pct definition of days.py), NaN if under REF_MIN usable values."""
    ref = np.asarray(ref, float); ref = ref[np.isfinite(ref)]
    return float((ref < x).mean()) if (len(ref) >= REF_MIN and np.isfinite(x)) else np.nan


def third(p):
    return -1 if not np.isfinite(p) else (0 if p < 1 / 3 else (2 if p >= 2 / 3 else 1))


def raw_for(t, H, L, C, adr):
    """Scale-free raw values of one session from its row t (o, on_h, on_l, pd_c) and RTH arrays (partial is fine). NaN where not known yet."""
    r = dict(onr=(t['on_h'] - t['on_l']) / adr, absgap=abs(t['o'] - t['pd_c']) / adr, gsign=float(np.sign(t['o'] - t['pd_c'])),
             ibw=np.nan, ibpos=np.nan)
    if len(H) >= IB:
        ibh, ibl = float(np.max(H[:IB])), float(np.min(L[:IB])); r['ibw'] = (ibh - ibl) / adr
        r['ibpos'] = (C[IB - 1] - ibl) / (ibh - ibl) if ibh > ibl else 0.5
    return r


def codes_for(t, raw, ref):
    """THE feature function. t: o, on_h, on_l, pd_h, pd_l, vix_t; raw from raw_for; ref: dict of reference arrays (prior REF_N rows) for onr,
    absgap, ibw. Returns feature -> int code (-1 = unknown)."""
    o = t['o']
    w = t['on_h'] - t['on_l']; q = (o - t['on_l']) / w if (np.isfinite(o) and w > 0) else np.nan   # where the open sits in the overnight range
    c = dict(loc_on=-1 if not np.isfinite(q) else (0 if q < 1 / 3 else (2 if q > 2 / 3 else 1)),
             loc_pd=-1 if not (np.isfinite(o) and np.isfinite(t['pd_h'])) else (2 if o > t['pd_h'] else (0 if o < t['pd_l'] else 1)),
             onr=third(pct_vs(ref['onr'], raw['onr'])), vix=VIXC.get(t['vix_t'], -1) if isinstance(t['vix_t'], str) else -1)
    g = third(pct_vs(ref['absgap'], raw['absgap']))
    c['gap'] = -1 if g < 0 else (0 if g == 0 else ((1 if g == 1 else 2) if raw['gsign'] > 0 else (3 if g == 1 else 4)))
    c['ibw'] = third(pct_vs(ref['ibw'], raw['ibw']))
    p = raw['ibpos']; c['ibpos'] = -1 if not np.isfinite(p) else (0 if p < 1 / 3 else (2 if p > 2 / 3 else 1))
    return c


def outcomes_for(t, H, L, C, tick, adr, rng_ref):
    """THE outcome function: the full RTH session after each checkpoint. Returns key -> value (NaN = not defined that day)."""
    hi, lo = float(np.max(H)), float(np.min(L)); o = t['o']; rng = (hi - lo) / adr
    y = dict(dt=third(pct_vs(rng_ref, rng)), more_open=rng)
    y['onh'] = float(hi >= t['on_h']) if t['on_l'] < o < t['on_h'] else np.nan
    y['onl'] = float(lo <= t['on_l']) if t['on_l'] < o < t['on_h'] else np.nan
    y['pdh'] = float(lo <= t['pd_h'] <= hi); y['pdl'] = float(lo <= t['pd_l'] <= hi)
    y['gf'] = float(lo <= t['pd_c'] <= hi) if o != t['pd_c'] else np.nan
    y['up'] = float(C[-1] > o)
    ibh, ibl = float(np.max(H[:IB])), float(np.min(L[:IB]))
    u = bool(np.any(H[IB:] >= ibh + tick)); d = bool(np.any(L[IB:] <= ibl - tick))
    y['brk'] = 3 if (u and d) else (1 if u else (2 if d else 0))
    y['hin'] = float(int(np.argmax(H)) < IB); y['lin'] = float(int(np.argmin(L)) < IB)
    early = float(np.min(L[:IB])) <= t['pd_c'] <= float(np.max(H[:IB]))
    y['gf2'] = np.nan if (o == t['pd_c'] or early) else float(float(np.min(L[IB:])) <= t['pd_c'] <= float(np.max(H[IB:])))
    y['up2'] = float(C[-1] > C[IB - 1])
    y['more_ib'] = rng - (ibh - ibl) / adr
    return y


def build_table(D=None):
    """One row per full non-sealed NQ session: raw values, causal codes (each against the prior REF_N rows), outcomes."""
    D = D or DY.load('NQ'); s = D.s; tick = DY.SPEC['NQ']['tick']; rows = []
    raws = []
    for i in range(len(s)):
        t = s.iloc[i]; raws.append(raw_for(t, D.H[i], D.L[i], D.C[i], t.adr20))
    R = pd.DataFrame(raws); rng = ((s.h - s.l) / s.adr20).to_numpy()
    for i in range(len(s)):
        t = s.iloc[i]; a = max(0, i - REF_N)
        ref = dict(onr=R.onr.to_numpy()[a:i], absgap=R.absgap.to_numpy()[a:i], ibw=R.ibw.to_numpy()[a:i])
        c = codes_for(t, raws[i], ref)
        y = outcomes_for(t, D.H[i], D.L[i], D.C[i], tick, t.adr20, rng[a:i])
        rows.append(dict(trade_date=t.trade_date, era=t.era, adr20=t.adr20, rng=rng[i], o=t.o, on_h=t.on_h, on_l=t.on_l, pd_h=t.pd_h, pd_l=t.pd_l,
                         pd_c=t.pd_c, vix_t=t.vix_t, **raws[i], **{'c_' + k: v for k, v in c.items()}, **y))
    out = pd.DataFrame(rows)
    tmp = TBL + f'.{os.getpid()}.tmp'; out.to_parquet(tmp); os.replace(tmp, TBL)
    return out


def load_table():
    return pd.read_parquet(TBL)


def refs_before(T, td):
    """The reference arrays for a day: the prior REF_N table rows strictly before td (the same rows build_table used)."""
    p = T[T.trade_date < td].tail(REF_N)
    return dict(onr=p.onr.to_numpy(), absgap=p.absgap.to_numpy(), ibw=p.ibw.to_numpy(), rng=p.rng.to_numpy())


def match(F, today, order, min_n=MIN_N):
    """F: dict feature -> int array over the pool. Drop readings from the END of `order` until >= min_n rows match. Unknown (-1) readings are
    dropped first. Returns (mask, used, dropped)."""
    n = len(next(iter(F.values()))) if F else 0
    used = [f for f in order if today.get(f, -1) >= 0]; dropped = [f for f in order if f not in used]
    while used:
        m = np.ones(n, bool)
        for f in used: m &= F[f] == today[f]
        if m.sum() >= min_n: return m, used, dropped
        dropped = [used[-1]] + dropped; used = used[:-1]
    return np.ones(n, bool), [], dropped


def keys_for(cp):
    return [k for k, v in OUT.items() if v[0] in (cp, 'both')]


def shares(v, k):
    v = v[v >= 0]
    return (np.bincount(v.astype(int), minlength=k) / len(v)) if len(v) else np.full(k, np.nan)


def summarise(P, m, cp):
    """Outlook (rows m of pool P) and base (all of P) per outcome. class outcomes -> share vectors, bin -> probability."""
    pr, bs, nn = {}, {}, {}
    for k in keys_for(cp):
        kind = OUT[k][2]; v = np.asarray(P[k], float)
        if kind.startswith('class'):
            K = int(kind[-1]); pr[k] = shares(v[m], K).tolist(); bs[k] = shares(v, K).tolist(); nn[k] = int((v[m] >= 0).sum())
        else:
            g = v[m]; g = g[np.isfinite(g)]; b = v[np.isfinite(v)]
            pr[k] = float(g.mean()) if len(g) else None; bs[k] = float(b.mean()) if len(b) else None; nn[k] = int(len(g))
    mk = 'more_' + cp; g = np.asarray(P[mk], float)
    more = dict(q=[float(x) for x in np.nanquantile(g[m], [0.25, 0.5, 0.75])], base=[float(x) for x in np.nanquantile(g, [0.25, 0.5, 0.75])])
    return pr, bs, nn, more


def brier(kind, p, y):
    if p is None or (isinstance(y, float) and not np.isfinite(y)) or y is None or y < 0: return None
    if kind.startswith('class'):
        K = int(kind[-1]); e = np.zeros(K); e[int(y)] = 1
        return float(np.sum((np.asarray(p, float) - e) ** 2)) if np.all(np.isfinite(p)) else None
    return float((p - y) ** 2)


def lean(p, b, n):
    if p is None or b is None or n < 1 or b <= 0 or b >= 1: return 0
    se = np.sqrt(b * (1 - b) / n)
    return 1 if p - b > 2 * se else (-1 if b - p > 2 * se else 0)


def log_look(kind, tests, window, label):
    lk = dict(family=FAMILY, dataWindow=window, kind=kind, tests=tests, label=label, script='scripts/statbook/outlook.py', prereg=PREREG, claimSlug=FAMILY)
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def skill_of(b):
    """b: DataFrame of per-day (out, base) Brier. Skill = mean(base - out) with its 90% block CI; BSS = 1 - mean(out) / mean(base)."""
    from validate import block_ci
    d = (b.base - b.out).to_numpy()
    if len(d) < 30: return dict(n=int(len(d)))
    ci = block_ci(d, reps=1000)
    return dict(n=int(len(d)), skill=float(d.mean()), ci=ci, bss=float(1 - b.out.mean() / b.base.mean()), passed=bool(ci[0] > 0), below=bool(ci[1] < 0))


def walk():
    """The ONE EXPLORE walk-forward check (prereg section 3): every day from WF_FROM gets the outlook built only from the days before it."""
    T = load_table(); idx = np.where(T.trade_date >= pd.Timestamp(WF_FROM))[0]
    look = log_look('EXPLORE', 2 + 2 * len(OUT), f'NQ 1-min {WF_FROM}..{T.trade_date.max().date()} walk-forward (pool 2010 on; sealed 2025-05-17..2026-06-14 left out)',
                    'stat book day outlook: walk-forward Brier skill vs base rate (prereg section 3)')
    V = {k: T[k].to_numpy(float) for k in list(OUT) + ['more_open', 'more_ib']}; Fa = {f: T['c_' + f].to_numpy() for f in FEATS}
    era = T.era.to_numpy(); out = dict(look=look, built=pd.Timestamp.now().strftime('%Y-%m-%d %H:%M'), window=[WF_FROM, str(T.trade_date.max().date())], cps={})
    for cp in CPS:
        recs = []; drops = []
        for i in idx:
            today = {f: int(Fa[f][i]) for f in ORDER[cp]}
            F = {f: Fa[f][:i] for f in ORDER[cp]}
            m, used, dropped = match(F, today, ORDER[cp]); drops.append(len(dropped))
            pr, bs, nn, _ = summarise({k: v[:i] for k, v in V.items()}, m, cp)
            for k in keys_for(cp):
                y = V[k][i]; bo = brier(OUT[k][2], pr[k], y); bb = brier(OUT[k][2], bs[k], y)
                if bo is not None and bb is not None:
                    top = int(np.nanargmax(pr[k])) if k == 'dt' else None
                    recs.append(dict(i=i, era=era[i], k=k, out=bo, base=bb, top=top, ptop=(pr[k][top] if top is not None else None), y=y))
        R = pd.DataFrame(recs); res = {}
        for k in keys_for(cp):
            res[k] = skill_of(R[R.k == k])
        dt = R[R.k == 'dt']
        res['dt']['byEra'] = {e: skill_of(dt[dt.era == e]) for e in ('E2', 'E3')}
        # calibration of the day-type call: when the outlook's top class had >= 50%, how often it happened (vs its base share)
        res['dt']['calib'] = {DT_WORD[c]: dict(n=int(((dt.top == c) & (dt.ptop >= 0.5)).sum()),
                                               hit=float((dt[(dt.top == c) & (dt.ptop >= 0.5)].y == c).mean()) if ((dt.top == c) & (dt.ptop >= 0.5)).any() else None)
                              for c in range(3)}
        res['_dropped_mean'] = float(np.mean(drops)); out['cps'][cp] = res
        print(cp, {k: (v.get('n'), round(v['skill'], 4) if 'skill' in v else None, [round(x, 4) for x in v.get('ci', [])], v.get('passed')) for k, v in res.items() if isinstance(v, dict)}, flush=True)
    json.dump(out, open(WF, 'w'), indent=1)
    return out


def wf_status(wf, cp, k):
    v = (wf or {}).get('cps', {}).get(cp, {}).get(k, {})
    return 'skill' if v.get('passed') else ('none' if 'skill' in v else None)


def outlook_for(t, H, L, C, nb, T=None, wf=None):
    """Live outlook for one session (t = the day's row from days.build, RTH arrays, nb = completed RTH minutes). Uses the checkpoints reached."""
    T = load_table() if T is None else T
    if wf is None and os.path.exists(WF): wf = json.load(open(WF))
    td = pd.Timestamp(t['trade_date']); P = T[T.trade_date < td]; ref = refs_before(T, td); adr = float(t['adr20'])
    raw = raw_for(t, H[:nb], L[:nb], C[:nb], adr); c = codes_for(t, raw, ref)
    cps = ['open'] + (['ib'] if nb >= IB else [])
    early_fill = nb >= IB and float(np.min(L[:IB])) <= t['pd_c'] <= float(np.max(H[:IB]))
    res = []
    for cp in cps:
        F = {f: P['c_' + f].to_numpy() for f in ORDER[cp]}
        m, used, dropped = match(F, c, ORDER[cp]); pr, bs, nn, more = summarise(P, m, cp)
        lines = []
        for k in keys_for(cp):
            if k == 'dt': continue
            if k in ('onh', 'onl') and c['loc_on'] != 1: continue
            if k == 'gf' and c['gap'] == 0: continue
            if k == 'gf2' and (c['gap'] == 0 or early_fill): continue
            if k == 'brk':
                lines.append(dict(key=k, label=OUT[k][1], classes=BRK_WORD, p=pr[k], base=bs[k], n=nn[k], hist=wf_status(wf, cp, k))); continue
            lines.append(dict(key=k, label=OUT[k][1], p=pr[k], base=bs[k], n=nn[k], lean=lean(pr[k], bs[k], nn[k]), hist=wf_status(wf, cp, k)))
        dt_ok = wf_status(wf, cp, 'dt')
        res.append(dict(cp=cp, clock=CP_CLOCK[cp], codes={f: c[f] for f in ORDER[cp]}, today=[FEAT_WORD[f][c[f]] for f in ORDER[cp] if c[f] >= 0],
                        matchedOn=[FEAT_NAME[f] for f in used], dropped=[FEAT_NAME[f] for f in dropped], n=int(m.sum()), nBase=int(len(P)),
                        dayType=dict(p=pr['dt'], base=bs['dt'], hist=dt_ok), more=dict(pts=[round(q * adr) for q in more['q']], basePts=[round(q * adr) for q in more['base']]),
                        lines=lines, probs=pr, baseProbs=bs, used=used, droppedKeys=dropped))
        res[-1]['narrative'] = narrative(res[-1])
    return dict(adr20=round(adr, 2), checkpoints=res, wfLook=(wf or {}).get('look'))


def narrative(o):
    """Plain sentences from the numbers; only lines the history check backed get into the story (prereg section 5)."""
    s = []; d = o['dayType']; p, b = d['p'], d['base']
    who = 'Days like this' if o['matchedOn'] else 'All days'
    if d['hist'] == 'skill' and all(x is not None and np.isfinite(x) for x in p):
        s.append(f"{who} were quiet {p[0]:.0%}, normal {p[1]:.0%}, big {p[2]:.0%} (all days {b[0]:.0%} / {b[1]:.0%} / {b[2]:.0%}).")
    else:
        s.append('Day type: this match was no better than an ordinary day in the history check.' if d['hist'] == 'none' else 'Day type: history check not run yet.')
    mp, bp = o['more']['pts'], o['more']['basePts']
    s.append(f"{'Range for the session' if o['cp'] == 'open' else 'More range from here'}: about {mp[1]} pts (middle half {mp[0]}-{mp[2]}); all days {bp[1]} pts.")
    picks = []
    for l in o['lines']:
        if l['key'] == 'brk':
            if l['hist'] == 'skill' and l['p'] and np.all(np.isfinite(l['p'])):
                j = int(np.argmax(np.array(l['p']) - np.array(l['base'])))
                picks.append((abs(l['p'][j] - l['base'][j]), f"First hour: {BRK_WORD[j]} {l['p'][j]:.0%} (usually {l['base'][j]:.0%})."))
            continue
        if l['hist'] == 'skill' and l['lean'] != 0:
            picks.append((abs(l['p'] - l['base']), f"{l['label'][0].upper() + l['label'][1:]}: {l['p']:.0%} (usually {l['base']:.0%})."))
    picks.sort(key=lambda x: -x[0])
    s += [x[1] for x in picks[:3]] or ['Nothing else stands out from an ordinary day.']
    return s


def record(o, root, td, now):
    """Freeze each checkpoint's outlook the first time it is written (prereg section 4)."""
    from db import get_connection
    c = get_connection(); cur = c.cursor(); n = 0
    for x in o['checkpoints']:
        cur.execute("""INSERT INTO statbook_outlook (root, trade_date, checkpoint, made_at, codes, matched_on, dropped, n_match, n_base, probs, base)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                    (root, str(td.date()), x['cp'], now.to_pydatetime(), json.dumps(x['codes']), x['used'], x['droppedKeys'], x['n'], x['nBase'],
                     json.dumps(x['probs']), json.dumps(x['baseProbs'])))
        n += cur.rowcount
    c.commit(); c.close(); return n


def jsonable(d):
    return {k: (None if (v is None or (isinstance(v, float) and not np.isfinite(v))) else (float(v) if isinstance(v, (np.floating, np.integer, float, int)) else v)) for k, v in d.items()}


def db_days(lo, hi):
    """The app's NQ minute view (the live source) built into days, one contract per day (the same calendar rule as today.py)."""
    import today as TD
    m, ts = TD.db_minutes(lo, hi)
    cal = m.groupby(['trade_date', 'contract']).size().reset_index(name='n').sort_values('n').drop_duplicates('trade_date', keep='last')[['trade_date', 'contract']]
    return DY.build('NQ', m, cal)


def grade(now=None, log=True):
    """Grade finished live outlooks from the same bar source they were made from; write the running forward score."""
    from db import get_connection
    now = now or pd.Timestamp.now(tz='America/New_York').tz_localize(None)
    c = get_connection(); q = pd.read_sql("SELECT id, trade_date, checkpoint, probs FROM statbook_outlook WHERE root = 'NQ' AND graded_at IS NULL ORDER BY trade_date", c)
    graded = 0
    if len(q):
        q['trade_date'] = pd.to_datetime(q.trade_date)
        over = (q.trade_date < now.normalize()) | ((q.trade_date == now.normalize()) & (now.hour * 60 + now.minute >= 16 * 60 + 15))
        done = q[over]
        if len(done):
            D = db_days((done.trade_date.min() - pd.Timedelta(days=45)).strftime('%Y-%m-%d'), (done.trade_date.max() + pd.Timedelta(days=1)).strftime('%Y-%m-%d'))
            f = D.f_all; T = load_table(); tick = DY.SPEC['NQ']['tick']; cur = c.cursor()
            for r in done.itertuples():
                row = f[f.trade_date == r.trade_date]
                if row.empty: continue
                t = row.iloc[0]; k = int(t.k)
                if D.nbar_k[k] < 0.9 * D.T:   # half day / missing bars: recorded, not scored
                    cur.execute("UPDATE statbook_outlook SET outcome = %s, graded_at = %s WHERE id = %s", (json.dumps({'skip': f'short session ({int(D.nbar_k[k])} bars)'}), now.to_pydatetime(), r.id)); continue
                y = outcomes_for(t, D.Hk[k], D.Lk[k], D.Ck[k], tick, t.adr20, refs_before(T, r.trade_date)['rng'])
                br = {}
                for key in keys_for(r.checkpoint):
                    bo = brier(OUT[key][2], (r.probs or {}).get(key), y[key])
                    bb = brier(OUT[key][2], (base_of(c, r.id) or {}).get(key), y[key])
                    if bo is not None and bb is not None: br[key] = dict(out=bo, base=bb)
                cur.execute("UPDATE statbook_outlook SET outcome = %s, brier = %s, graded_at = %s WHERE id = %s", (json.dumps(jsonable(y)), json.dumps(br), now.to_pydatetime(), r.id))
                graded += 1
            c.commit()
    g = pd.read_sql("SELECT trade_date, checkpoint, brier FROM statbook_outlook WHERE root = 'NQ' AND brier IS NOT NULL", c); c.close()
    score = dict(built=now.strftime('%Y-%m-%d %H:%M'), firstRead=40, cps={})
    for cp in CPS:
        gc = g[g.checkpoint == cp]; res = {}
        for key in keys_for(cp):
            b = pd.DataFrame([x[key] for x in gc.brier if key in x])
            res[key] = skill_of(b) if len(b) else dict(n=0)
        score['cps'][cp] = dict(days=int(len(gc)), early=bool(len(gc) < 40), lines=res)
    json.dump(score, open(SCORE, 'w'), indent=1)
    if graded and log:
        log_look('FORWARD', 0, f'live statbook_outlook rows graded {now.date()} ({graded} rows)', 'stat book day outlook: nightly forward grading (decides nothing until the first read)')
    print('graded', graded, {cp: v['days'] for cp, v in score['cps'].items()})
    return score


def base_of(c, rid):
    cur = c.cursor(); cur.execute('SELECT base FROM statbook_outlook WHERE id = %s', (rid,)); r = cur.fetchone(); return r[0] if r else None


def selftest():
    T = load_table(); rng = np.random.default_rng(7); n = len(T)
    samp = rng.choice(np.arange(REF_N + 10, n), 200, replace=False)
    rawk = ('onr', 'absgap', 'gsign', 'ibw', 'ibpos')

    def recode(TT, i):
        t = TT.iloc[i]; return codes_for(t, {k: t[k] for k in rawk}, refs_before(TT, t.trade_date))
    bad = sum(any(recode(T, i)[f] != T['c_' + f].iat[i] for f in FEATS) for i in samp)
    print(f'1. codes recomputed with the shared function: {200 - bad}/200 equal'); assert bad == 0
    cut = n // 2; T2 = T.copy()
    for col in ('onr', 'absgap', 'ibw', 'rng'): T2.loc[cut:, col] = rng.permutation(T2[col].to_numpy()[cut:]) * 3
    early = samp[samp < cut]; bad = sum(any(recode(T2, i)[f] != T['c_' + f].iat[i] for f in FEATS) for i in early)
    print(f'2. future rows scrambled: {len(early) - bad}/{len(early)} earlier codes unchanged'); assert bad == 0
    # teeth: a lookahead reference (rows AFTER the day) must change codes
    leak = sum(any(codes_for(T.iloc[i], {k: T[k].iat[i] for k in rawk}, dict(onr=T2.onr.to_numpy()[i + 1:i + 1 + REF_N], absgap=T2.absgap.to_numpy()[i + 1:i + 1 + REF_N],
               ibw=T2.ibw.to_numpy()[i + 1:i + 1 + REF_N]))[f] != T['c_' + f].iat[i] for f in FEATS) for i in samp[samp >= cut - REF_N][:50])
    print(f'3. teeth: a reference taken from LATER scrambled rows changes {leak}/50 codes'); assert leak > 0
    F = dict(a=np.array([0, 0, 0, 1, 1] * 20), b=np.array([0, 1, 2, 0, 1] * 20))
    m, used, dropped = match(F, dict(a=0, b=2), ['a', 'b'], 25)
    assert used == ['a'] and dropped == ['b'] and m.sum() == 60, (used, dropped, m.sum())
    m, used, dropped = match(F, dict(a=0, b=-1), ['a', 'b'], 15); assert used == ['a'] and dropped == ['b']
    print('4. match(): relaxes from the end and skips unknown readings: OK')
    now = pd.Timestamp.now(); D = db_days((now - pd.Timedelta(days=80)).strftime('%Y-%m-%d'), (now + pd.Timedelta(days=1)).strftime('%Y-%m-%d'))
    f = D.f_all; agree = tot = 0
    for r in T.tail(20).itertuples():
        row = f[(f.trade_date == r.trade_date) & f.full]
        if row.empty: continue
        t = row.iloc[0]; k = int(t.k); ref = refs_before(T, r.trade_date)
        c = codes_for(t, raw_for(t, D.Hk[k], D.Lk[k], D.Ck[k], t.adr20), ref)
        same = [f2 for f2 in FEATS if c[f2] == getattr(r, 'c_' + f2)]; agree += len(same); tot += len(FEATS)
        if len(same) < len(FEATS): print('   ', r.trade_date.date(), {f2: (c[f2], getattr(r, 'c_' + f2)) for f2 in FEATS if f2 not in same})
    print(f'5. live path (app minute view) vs nightly cache, last 20 days: {agree}/{tot} codes agree (different bar sources)')
    assert tot == 0 or agree / tot >= 0.85


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('cmd', choices=['table', 'walk', 'grade', 'nightly', 'selftest']); a = ap.parse_args()
    if a.cmd in ('table', 'nightly'):
        T = build_table(); print('table', len(T), T.trade_date.min().date(), '->', T.trade_date.max().date(), flush=True)
    if a.cmd == 'walk': walk()
    if a.cmd in ('grade', 'nightly'): grade()
    if a.cmd == 'selftest': selftest()


if __name__ == '__main__':
    main()
