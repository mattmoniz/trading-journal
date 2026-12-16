"""The good list, round 2, batch B2 (register row 318; FROZEN prereg docs/GOOD_LIST_R2B_PREREG_20261205.md; family / claim
good_list_r2b_20261205). Row 317's recipe on the setups it left without a verdict. POC_JOIN runs the LIVE signal function through
r2b_js_events.mjs; FSR is a port of the live evaluateSweepReversal, checked against it in the self-test.
MPDB = the live pivot helpers through the node worker with the break machine mirrored (parity: `node r2b_js_events.mjs mpdb-parity <from> <to>`); FA = the failed-auction conditions.
Stages: selftest | screenB2a | eventsB2b (triggers only, no outcome) | screenB2b (each screen logs its look first).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/good_list_r2b.py <stage>"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import good_list as G  # noqa: E402
import good_list_r2 as R2  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402

Q = V.Q; FAMILY = CLAIM = 'good_list_r2b_20261205'; PREREG = 'docs/GOOD_LIST_R2B_PREREG_20261205.md'; OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'good_list_r2b')
JS = os.path.join(HERE, 'r2b_js_events.mjs'); POC_R, POC_MODE, THETA_N = 0.0022, 'pct', 60
PRIORITY = ['ONL', 'ONH', 'PD_LOW', 'PD_HIGH', 'IB_LOW', 'IB_HIGH', 'PD_POC', 'PD_VAH', 'PD_VAL', 'FLOOR_PIVOT', 'FLOOR_R1', 'FLOOR_S1', 'OR5_HIGH', 'OR5_LOW']
POKE, LOOK, DRIVE, MIN_DRIVE, IB_MIN, PCTL, TRAIL, TRAIL_MIN = 0.006, 10, 60, 30, 631, 80, 250, 50
CELLS_A = ['POC_JOIN', 'FSR']
CELLS_B = ['MPDB', 'FA_PWH', 'FA_PWL', 'FA_GLINE']
COUNTED_B = ['MPDB', 'FA_GLINE']          # Amendment B1 (before outcomes): FA_PWH (54 fires) and FA_PWL (30) are too rare to judge; described only


# ---------------------------------------------------------------- the sweep rule (port of sweepReversalMerged.evaluateSweepReversal)
def drive_units(hi, lo, ei, is_long, ext, atr):
    if not atr > 0:
        return None
    a = max(0, ei - DRIVE)
    if ei - a < MIN_DRIVE:
        return None
    return float((hi[a:ei].max() - ext) / atr) if is_long else float((ext - lo[a:ei].min()) / atr)


def sweep_eval(levels, hi, lo, price, atr, et_min, blocked, cutoff, tight, poke):
    """bars = arrays ending at the current bar. Returns (level name, 'LONG' / 'SHORT', drive) of the first priority level that triggers, or None."""
    n = len(hi)
    if n < LOOK + MIN_DRIVE or not price > 0:
        return None
    a = n - LOOK; li = a + int(np.argmin(lo[a:])); hj = a + int(np.argmax(hi[a:])); lov, hiv = lo[li], hi[hj]
    for name in PRIORITY:
        p = levels.get(name)
        if p is None or (name in ('IB_LOW', 'IB_HIGH') and et_min < IB_MIN):
            continue
        d = 'LONG' if (lov < p - poke and price > p) else 'SHORT' if (hiv > p + poke and price < p) else None
        if d is None or d in blocked:
            continue
        is_long = d == 'LONG'; ext, ei = (lov, li) if is_long else (hiv, hj); drive = drive_units(hi, lo, ei, is_long, ext, atr)
        if drive is None or (tight and not (cutoff is not None and drive >= cutoff)):
            continue
        return name, d, drive
    return None


def sweep_day(levels, mn, hi, lo, cl, atr, cutoff, tight):
    """One cash session, minute by minute, at most one a direction: [(bar index, side, drive)]."""
    out = []; blocked = set(); poke = POKE * atr
    for t in range(LOOK + MIN_DRIVE - 1, len(mn)):
        a = max(0, t - (LOOK + DRIVE) + 1); lv = levels if mn[t] >= 575 else {k: v for k, v in levels.items() if not k.startswith('OR5')}
        r = sweep_eval(lv, hi[a:t + 1], lo[a:t + 1], cl[t], atr, int(mn[t]) + 1, blocked, cutoff, tight, poke)       # the poll after the bar closes: its minute + 1
        if r:
            out.append((t, 1 if r[1] == 'LONG' else -1, r[2])); blocked.add(r[1])
            if len(blocked) == 2:
                break
    return out


def fsr_events(B):
    sm, Ss = G.sessions(B); P, W, wk = G.profiles(B, Ss); ns = B.ns.to_numpy(); h, l, c = (B[x].to_numpy(float) for x in ('high', 'low', 'close'))
    adr = Q.adr20(B); adr = dict(zip(adr.index.to_numpy(), adr.to_numpy(float))); days = []; ren = {'PDH': 'PD_HIGH', 'PDL': 'PD_LOW'}
    for i, s in enumerate(Ss):
        A = adr.get(s['td'], np.nan); r, on = s['r'], s['on']
        if not (s['ok'] and not s['thin'] and np.isfinite(A) and A > 0 and len(r) >= 60):
            continue
        lv = {ren.get(nm, nm): float(L) for nm, _, L in G.levels_for(i, Ss, P, W, wk, h, l, c) if ren.get(nm, nm) in PRIORITY}; mr = sm[r]; o2 = on[sm[on] < 570]
        if len(o2):
            lv['ONL'], lv['ONH'] = float(l[o2].min()), float(h[o2].max())
        ib, o5 = r[mr < 630], r[mr < 575]
        if len(ib) == 60:
            lv['IB_LOW'], lv['IB_HIGH'] = float(l[ib].min()), float(h[ib].max())
        if len(o5) == 5:
            lv['OR5_LOW'], lv['OR5_HIGH'] = float(l[o5].min()), float(h[o5].max())
        days.append((pd.Timestamp(s['td']), A, lv, mr, h[r], l[r], c[r], ns[r]))
    loose = [[d for _, _, d in sweep_day(lv, mr, hh, ll, cc, A, None, False)] for _, A, lv, mr, hh, ll, cc, _ in days]; hist = []; rows = []
    for (td, A, lv, mr, hh, ll, cc, nn), cand in zip(days, loose):
        cut = float(np.percentile(hist[-TRAIL:], PCTL)) if len(hist) >= TRAIL_MIN else None
        if cut is not None:
            rows += [dict(cell='FSR', ns=int(nn[t]), trade_date=td, adr=A, s=sd, mag=dr) for t, sd, dr in sweep_day(lv, mr, hh, ll, cc, A, cut, True)]
        hist += cand
    print(f'FSR: sessions {len(days)}, loose candidates {sum(len(x) for x in loose)}, events {len(rows)}', flush=True)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- the POC rotation join (the live function, through node)
def poc_events(B, r_of_adr=None, tag=''):
    """Row 318: the live detectSignalEvents per session (pct mode, POC_R). Row 582: r_of_adr=k runs it in 'fixed' mode with R = k x that session's ADR20
    (known at the session start), writing its own poc_in/out files (`tag`) so row 318's saved poc_out.jsonl is never overwritten."""
    sm, Ss = G.sessions(B); ns = B.ns.to_numpy(); o, h, l, c, v = (B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close', 'volume')); adr = Q.adr20(B); adr = dict(zip(adr.index.to_numpy(), adr.to_numpy(float)))
    med = [float(np.median(h[s['a']:s['b']] - l[s['a']:s['b']])) for s in Ss]; os.makedirs(OUT, exist_ok=True); fin, fout = os.path.join(OUT, f'poc_in{tag}.jsonl'), os.path.join(OUT, f'poc_out{tag}.jsonl'); keep = {}
    with open(fin, 'w') as fh:
        for i, s in enumerate(Ss):
            A = adr.get(s['td'], np.nan)
            if not (s['ok'] and not s['thin'] and np.isfinite(A) and A > 0 and i >= 20):
                continue
            a, b = s['a'], s['b']; th = max(0.25, float(np.median(med[max(0, i - THETA_N):i]))); t = str(pd.Timestamp(s['td']).date()); keep[t] = (a, pd.Timestamp(s['td']), A)
            fh.write(json.dumps(dict(t=t, R=POC_R if r_of_adr is None else round(float(r_of_adr * A), 2), mode=POC_MODE if r_of_adr is None else 'fixed', theta=th, o=np.round(o[a:b], 2).tolist(), h=np.round(h[a:b], 2).tolist(), l=np.round(l[a:b], 2).tolist(), c=np.round(c[a:b], 2).tolist(), v=v[a:b].tolist())) + '\n')
    r = subprocess.run(['node', JS, 'poc', fin, fout], cwd=V.ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('node worker failed: ' + r.stderr[-400:])
    rows = []
    for line in open(fout):
        e = json.loads(line); a, td, A = keep[e['t']]; j = a + int(e['i']); m = int(sm[j])
        rows.append(dict(cell='POC_JOIN', ns=int(ns[j]), trade_date=td, adr=A, s=1 if e['d'] == 'UP' else -1, mag=1.0 if 570 <= m < 960 else 0.0))
    os.remove(fin); print(f'POC_JOIN: sessions {len(keep)}, events {len(rows)} ({r.stdout.strip().splitlines()[-1]})', flush=True)
    return pd.DataFrame(rows)


def live_exit_each(B, E, stop=0.04, minutes=60):
    """Per fire (aligned with E): the POC join's live exit shape in ADR20 units, NaN where the 60 bars after the entry are not contiguous.
    Stop `stop` x ADR20 from the next bar's open, else out at the close `minutes` bars later. (Row 581 reads it per fire; live_exit() is its mean.)"""
    ns = B.ns.to_numpy(); o, h, l, c = (B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close')); i = np.searchsorted(ns, E.ns.to_numpy()) + 1; out = []
    for j, s, A in zip(i, E.s.to_numpy(), E.adr.to_numpy(float)):
        if j + minutes >= len(ns) or ns[j + minutes] - ns[j] != minutes * V.NS:
            out.append(np.nan); continue
        e = o[j]; seg_adv = (e - l[j:j + minutes]) if s > 0 else (h[j:j + minutes] - e); hit = seg_adv >= stop * A
        out.append((-stop * A if hit.any() else s * (c[j + minutes - 1] - e)) / A)
    return np.array(out, float)


def live_exit(B, E, stop=0.04, minutes=60):
    """The POC join's live exit shape (described): mean USD per MNQ at ADR 637.9 over the fires with a full 60-bar window."""
    x = live_exit_each(B, E, stop, minutes); x = x[np.isfinite(x)]; return len(x), float(2 * (x.mean() * R2.ADRS[0] - Q.COST)) if len(x) else np.nan


def screen_a():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_screenB2a.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow='2016-09-09..2025-05-16 NQ stitched 1-min bars', kind='EXPLORE', tests=len(CELLS_A), label='Row 318 screen B2a: POC rotation join (the live function) and the failed sweep reversal, two-sided, BH 0.10',
                                                 script='scripts/edge_plan/good_list_r2b.py', prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_screenB2a1', notes=dict(k=R2.K, horizon=R2.HZ, poc_R=POC_R)))) + '\n')
    print('look', open(mk).read().strip(), flush=True)
    B = V.frame('NQ', 'calib'); E = pd.concat([poc_events(B), fsr_events(B)], ignore_index=True); E.to_parquet(os.path.join(OUT, 'events_B2a.parquet')); res = {}
    for cn in CELLS_A:
        Z = V.rides(B, E[E.cell == cn].sort_values('ns').reset_index(drop=True), 0, R2.K, R2.HZ); Z.to_parquet(os.path.join(OUT, f'rides_{cn}.parquet')); res[cn] = R2.stat(Z)
    for cn, q in zip(CELLS_A, R2.bh([res[c]['p'] for c in CELLS_A])):
        r = res[cn]; r['q'] = q; r['survives'] = bool(q < R2.QMAX and abs(r['effect']) >= R2.FLOOR and r['halves'][0] * r['halves'][1] > 0 and r['usd']['637.9'] > 0); r['verdict'] = 'SURVIVES the screen' if r['survives'] else 'does not survive'; R2.show(cn, r)
        Z = pd.read_parquet(os.path.join(OUT, f'rides_{cn}.parquet')); print(f"   {cn} by direction (described): long n {int((Z.s == 1).sum())}, {Z[Z.s == 1].ride.mean():+.3f}; short n {int((Z.s == -1).sum())}, {Z[Z.s == -1].ride.mean():+.3f}")
    Z = pd.read_parquet(os.path.join(OUT, 'rides_POC_JOIN.parquet')); n, usd = live_exit(B, E[E.cell == 'POC_JOIN'])
    print(f"   POC_JOIN cash n {int((Z.mag == 1).sum())}, {Z[Z.mag == 1].ride.mean():+.3f}; overnight n {int((Z.mag == 0).sum())}, {Z[Z.mag == 0].ride.mean():+.3f} | live exit shape (stop 0.04 ADR20, out at 60 min): n {n}, ${usd:+.2f} per MNQ at ADR 637.9")
    json.dump(res, open(os.path.join(OUT, 'screen_B2a.json'), 'w'), indent=1, default=float)


# ---------------------------------------------------------------- batch B2b: major pivot defended break (the live helpers, as of each bar)
def calendar(B):
    """ET calendar date and start minute of every bar, from its UTC start."""
    t = pd.DatetimeIndex(pd.to_datetime(B.ns.to_numpy(), utc=True)).tz_convert('America/New_York')
    return t.tz_localize(None).normalize().to_numpy().astype('datetime64[D]'), (t.hour * 60 + t.minute).to_numpy()


def mpdb_events(B, clean=False):
    """clean=True (Amendment B2): the worker also ends a pivot's machine at the first bar of a different contract."""
    sm, Ss = G.sessions(B); cd, cm = calendar(B); assert (cm == sm).all(); ns = B.ns.to_numpy(); td = B.trade_date.to_numpy(); o, h, l, c = (B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close')); kc = pd.factorize(B.contract.to_numpy())[0]
    adr = Q.adr20(B); adr = dict(zip(adr.index.to_numpy(), adr.to_numpy(float))); okd = {s['td']: bool(s['ok'] and not s['thin']) for s in Ss}
    r = (sm >= 570) & (sm < 960); g = pd.DataFrame({'td': td[r], 'h': h[r], 'l': l[r]}).groupby('td').agg(h=('h', 'max'), l=('l', 'min'))          # the live rolling cash range: 20 cash sessions before the calendar date
    a20 = (g.h - g.l).rolling(20, min_periods=20).mean().shift(1); tds = a20.index.to_numpy().astype('datetime64[D]'); av = a20.to_numpy(float)
    os.makedirs(OUT, exist_ok=True); fin, fout, fatr = (os.path.join(OUT, f) for f in ('mpdb_in.jsonl', 'mpdb_out_clean.jsonl' if clean else 'mpdb_out.jsonl', 'mpdb_atr.json')); cuts = np.flatnonzero(np.r_[True, cd[1:] != cd[:-1], True]); atr = {}
    with open(fin, 'w') as fh:
        for a, b in zip(cuts[:-1], cuts[1:]):
            d = str(cd[a]); j = int(np.searchsorted(tds, cd[a])); atr[d] = float(av[j]) if j < len(av) and np.isfinite(av[j]) else None
            fh.write(json.dumps(dict(d=d, a=int(a), m=cm[a:b].tolist(), k=kc[a:b].tolist(), o=np.round(o[a:b], 2).tolist(), h=np.round(h[a:b], 2).tolist(), l=np.round(l[a:b], 2).tolist(), c=np.round(c[a:b], 2).tolist())) + '\n')
    json.dump(atr, open(fatr, 'w'))
    rr = subprocess.run(['node', JS, 'mpdb', fin, fout, fatr] + (['clean'] if clean else []), cwd=V.ROOT, capture_output=True, text=True)
    if rr.returncode != 0:
        sys.exit('node worker failed: ' + rr.stdout[-300:] + rr.stderr[-400:])
    rows = []
    for line in open(fout):
        e = json.loads(line); j = int(e['e']); A = adr.get(td[j], np.nan)
        if okd.get(td[j], False) and np.isfinite(A) and A > 0:
            rows.append(dict(cell='MPDB', ns=int(ns[j]), trade_date=pd.Timestamp(td[j]), cal=e['t'][:10], adr=A, s=1 if e['d'] == 'LONG' else -1, mag=0.0 if e['glx'] else 1.0, stop=float(e['stop']) * e['cfg']['stopMult'], target=float(e['atr']) * e['cfg']['targetMult'], hold=int(e['cfg']['holdMin'])))
    os.remove(fin); E = pd.DataFrame(rows).drop_duplicates(['ns', 's']).reset_index(drop=True)
    print(f"MPDB: calendar days {len(cuts) - 1}, events {len(E)} ({rr.stdout.strip().splitlines()[-1]})", flush=True)
    return E


def mpdb_live_exit(B, E):
    """The live exit shapes (described): stop / target / hold as the live config sets them, measured from the next bar's open, run past the session (same contract only). n, win share, mean USD per MNQ at ADR 637.9."""
    ns = B.ns.to_numpy(); o, h, l, c = (B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close')); kk = B.contract.to_numpy(); out = []
    for e in E.itertuples():
        j = int(np.searchsorted(ns, e.ns)) + 1
        if j >= len(ns) or ns[j] - e.ns > 5 * V.NS:
            continue
        en = o[j]; end = e.ns + (e.hold + 1) * V.NS; pts = None; i = j
        while i < len(ns) and ns[i] <= end and kk[i] == kk[j]:
            adv = (en - l[i]) if e.s > 0 else (h[i] - en); fav = (h[i] - en) if e.s > 0 else (en - l[i])
            if adv >= e.stop:
                pts = -e.stop; break
            if fav >= e.target:
                pts = e.target; break
            i += 1
        if pts is None:
            pts = e.s * (c[i - 1] - en)
        out.append(pts / e.adr)
    x = np.array(out); return len(x), float((x > 0).mean()) if len(x) else np.nan, float(2 * (x.mean() * R2.ADRS[0] - Q.COST)) if len(x) else np.nan


# ---------------------------------------------------------------- batch B2b: failed auction (acdCandidateBuilder.js + the timeline of acdService.js)
def fa_day(mn, h, l, c, pwh, pwl, gl, orh, orl, first_pick=575):
    """One cash session from 09:30 (minute, high, low, close): [(cell, bar index, side)], each cell at most once, in the live order of precedence.
    first_pick (Amendment B2): the flags build from 09:35 but the chain is evaluated only at bars starting at or after this minute (live: 660)."""
    out = []; seen = set(); ht = hb = lt = lb = lost = rec = False
    for t in range(len(mn)):
        if mn[t] < 575:
            continue
        if gl is not None:
            if not lost and c[t] < gl:
                lost = True
            if lost and not rec and c[t] > gl:
                rec = True
        if pwh is not None:
            ht = ht or h[t] >= pwh; hb = hb or c[t] > pwh
        if pwl is not None:
            lt = lt or l[t] <= pwl; lb = lb or c[t] < pwl
        pick = ('FA_PWH', -1) if (ht and not hb and c[t] < orh) else ('FA_PWL', 1) if (lt and not lb and c[t] > orl) else ('FA_GLINE', 1) if (lost and rec) else None
        if pick and pick[0] not in seen and mn[t] >= first_pick:
            seen.add(pick[0]); out.append((pick[0], t, pick[1]))
    return out


def fa_events(B, first_pick=575, suffix=''):
    sm, Ss = G.sessions(B); cd, cm = calendar(B); ns = B.ns.to_numpy(); o, h, l, c = (B[x].to_numpy(float) for x in ('open', 'high', 'low', 'close')); kk = B.contract.to_numpy()
    adr = Q.adr20(B); adr = dict(zip(adr.index.to_numpy(), adr.to_numpy(float))); wk = G.week_of(Ss); weeks = {}; rows = []; nlev = dict(pw=0, gl=0)
    for i, s in enumerate(Ss):
        if len(s['r']):
            w = weeks.setdefault(wk[i], dict(hi=-np.inf, lo=np.inf, ks=set())); w['hi'] = max(w['hi'], float(h[s['r']].max())); w['lo'] = min(w['lo'], float(l[s['r']].min())); w['ks'].add(s['k'])
    for i, s in enumerate(Ss):
        A = adr.get(s['td'], np.nan); r = s['r']
        if not (s['ok'] and not s['thin'] and np.isfinite(A) and A > 0):
            continue
        w = weeks.get(wk[i] - np.timedelta64(7, 'D')); pw = w is not None and w['ks'] == {s['k']}; sun = (wk[i] - np.timedelta64(1, 'D')).astype('datetime64[D]')
        a, b = np.searchsorted(cd, sun), np.searchsorted(cd, sun, side='right'); g = a + np.flatnonzero(cm[a:b] >= 1080)[:1]; gl = float(o[g[0]]) if len(g) and kk[g[0]] == s['k'] else None
        mr = sm[r]; o5 = r[mr < 575]; orh, orl = (float(h[o5].max()), float(l[o5].min())) if len(o5) else (np.inf, -np.inf); nlev['pw'] += int(pw); nlev['gl'] += int(gl is not None)
        for cell, t, sd in fa_day(mr, h[r], l[r], c[r], w['hi'] if pw else None, w['lo'] if pw else None, gl, orh, orl, first_pick):
            rows.append(dict(cell=cell + suffix, ns=int(ns[r[t]]), trade_date=pd.Timestamp(s['td']), adr=A, s=sd, mag=float(mr[t])))
    print(f"FA: sessions with a prior-week range {nlev['pw']}, with a weekly open {nlev['gl']}, events {len(rows)}", flush=True)
    return pd.DataFrame(rows)


def events_b():
    """Triggers only (no outcome is read): builds and saves batch B2b's events and prints their counts."""
    B = V.frame('NQ', 'calib'); E = pd.concat([mpdb_events(B), fa_events(B)], ignore_index=True); E.to_parquet(os.path.join(OUT, 'events_B2b.parquet'))
    for cn in CELLS_B:
        Z = E[E.cell == cn]; y = Z.trade_date.dt.year.value_counts().sort_index()
        print(f"{cn}: events {len(Z)} | long {int((Z.s == 1).sum())}, short {int((Z.s == -1).sum())} | days {Z.trade_date.nunique()} | by year " + ' '.join(f'{k}:{v}' for k, v in y.items()) + (f" | cash-hours config {int((Z.mag == 1).sum())}, overnight {int((Z.mag == 0).sum())}" if cn == 'MPDB' else ''), flush=True)


def screen_b():
    mk = os.path.join(OUT, 'look_screenB2b.txt'); ev = os.path.join(OUT, 'events_B2b.parquet'); assert os.path.exists(ev), 'run eventsB2b first'
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow='2016-09-09..2025-05-16 NQ stitched 1-min bars', kind='EXPLORE', tests=len(COUNTED_B), label='Row 318 screen B2b: major pivot defended break (as of each bar) and the weekly-open failed auction, two-sided, BH 0.10; the two prior-week failed auctions described (54 and 30 fires)',
                                                 script='scripts/edge_plan/good_list_r2b.py', prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_screenB2b1', notes=dict(k=R2.K, horizon=R2.HZ)))) + '\n')
    print('look', open(mk).read().strip(), flush=True)
    B = V.frame('NQ', 'calib'); E = pd.read_parquet(ev); res = {}
    for cn in CELLS_B:
        Z = V.rides(B, E[E.cell == cn].sort_values('ns').reset_index(drop=True), 0, R2.K, R2.HZ); Z.to_parquet(os.path.join(OUT, f'rides_{cn}.parquet')); res[cn] = R2.stat(Z)
    for cn, q in zip(COUNTED_B, R2.bh([res[c]['p'] for c in COUNTED_B])):
        r = res[cn]; r['q'] = q; r['survives'] = bool(q < R2.QMAX and abs(r['effect']) >= R2.FLOOR and r['halves'][0] * r['halves'][1] > 0 and r['usd']['637.9'] > 0); r['verdict'] = 'SURVIVES the screen' if r['survives'] else 'does not survive'; R2.show(cn, r)
        Z = pd.read_parquet(os.path.join(OUT, f'rides_{cn}.parquet')); print(f"   {cn} by direction (described): long n {int((Z.s == 1).sum())}, {Z[Z.s == 1].ride.mean():+.3f}; short n {int((Z.s == -1).sum())}, {Z[Z.s == -1].ride.mean():+.3f}")
    for cn in [c for c in CELLS_B if c not in COUNTED_B]:
        r = res[cn]; r['verdict'] = 'described only: too rare to judge'; R2.show(cn, r)
    Z = pd.read_parquet(os.path.join(OUT, 'rides_MPDB.parquet')); M = E[E.cell == 'MPDB']; parts = []
    for nm, m in (('cash-hours config', 1.0), ('overnight config', 0.0)):
        n, wr, usd = mpdb_live_exit(B, M[M.mag == m]); parts.append(f"{nm}: recipe n {int((Z.mag == m).sum())}, {Z[Z.mag == m].ride.mean():+.3f}; live exit shape n {n}, wins {wr:.2f}, ${usd:+.2f} per MNQ at ADR 637.9")
    print('   MPDB ' + ' | '.join(parts)); json.dump(res, open(os.path.join(OUT, 'screen_B2b.json'), 'w'), indent=1, default=float)


def selftest():
    rng = np.random.default_rng(11); cases = []; mine = []
    for k in range(400):
        n = int(rng.integers(35, 90)); px = 20000 + np.cumsum(rng.normal(0, 6, n)); hi = px + rng.uniform(0.5, 6, n); lo = px - rng.uniform(0.5, 6, n); price = float(px[-1] + rng.normal(0, 3)); atr = float(rng.uniform(150, 600))
        lv = {nm: float(px[-1] + rng.normal(0, 12)) for nm in PRIORITY if rng.random() < 0.6}; et = int(rng.integers(600, 700)); blocked = [d for d in ('LONG', 'SHORT') if rng.random() < 0.15]; tight = bool(rng.random() < 0.5); cut = float(rng.uniform(0.05, 0.3)) if rng.random() < 0.8 else None
        cases.append(dict(levels=lv, bars=[dict(high=float(a), low=float(b)) for a, b in zip(hi, lo)], price=price, atr20=atr, etMin=et, blocked=blocked, cutoff=cut, tight=tight))
        r = sweep_eval(lv, hi, lo, price, atr, et, set(blocked), cut, tight, 3.0); mine.append([r[0], r[1], r[2]] if r else None)
    os.makedirs(OUT, exist_ok=True); fi, fo = os.path.join(OUT, 'fsr_cases.json'), os.path.join(OUT, 'fsr_js.json'); json.dump(cases, open(fi, 'w'))
    r = subprocess.run(['node', JS, 'fsr', fi, fo], cwd=V.ROOT, capture_output=True, text=True); assert r.returncode == 0, r.stderr[-300:]; js = json.load(open(fo)); os.remove(fi); os.remove(fo)
    same = sum((a is None and b is None) or (a is not None and b is not None and a[0] == b[0] and a[1] == b[1] and abs(a[2] - b[2]) < 1e-9) for a, b in zip(mine, js)); fired = sum(x is not None for x in js)
    assert same == len(cases) and fired > 40, (same, fired)
    mn = np.arange(570, 620); n = len(mn); h = np.full(n, 101.0); l = np.full(n, 99.0); c = np.full(n, 100.0); h[10] = 110.2; c[10] = 108.0; c[11:] = 104.0; h[11:] = 105.0; l[11:] = 103.0   # 09:40 pokes the prior-week high (110) and closes under it but above the OR high (105)
    assert fa_day(mn, h, l, c, 110.0, 90.0, None, 105.0, 99.0) == [('FA_PWH', 11, -1)]                                                             # fires at the first close back under the OR high
    c2 = c.copy(); c2[20] = 111.0; h2 = h.copy(); h2[20] = 111.5; assert fa_day(mn, h2, l, c2, 110.0, 90.0, None, 105.0, 99.0) == [('FA_PWH', 11, -1)]   # a later close above does not undo the fire
    c3 = np.full(n, 100.0); c3[8] = 97.0; c3[9:] = 100.5; assert fa_day(mn, np.full(n, 101.0), np.full(n, 96.5), c3, None, None, 99.0, 105.0, 95.0) == [('FA_GLINE', 9, 1)]   # weekly open 99 lost at 09:38, reclaimed at 09:39
    assert fa_day(mn, np.full(n, 101.0), np.full(n, 96.5), c3, None, 97.0, 99.0, 105.0, 95.0)[0] == ('FA_PWL', 5, 1)                               # the prior-week low test takes precedence
    assert fa_day(mn, np.full(n, 101.0), np.full(n, 96.5), c3, None, None, 99.0, 105.0, 95.0, 600) == [('FA_GLINE', 30, 1)]                         # the same day judged from 10:00: fires at the first bar from then
    print(f'selftest ok: the sweep port equals the live evaluateSweepReversal on {same} of {len(cases)} random cases ({fired} of them fire)')


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'selftest'
    {'selftest': selftest, 'screenB2a': screen_a, 'eventsB2b': events_b, 'screenB2b': screen_b}[st]()
