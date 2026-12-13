"""Stat book, live readings (register row 475, step 2). Every 5 minutes on weekdays (cron) it reads today's situation and puts the matching
stat-book line beside each reading: 'IB is narrow today -> on days like this NQ reached 1x extension 41% (random 57%)'.

NQ: LIVE, from the app's own minute view (price_bars_primary, the same source as every live level in the app), prior days included, so
yesterday's levels and today's bars come from ONE contract series (days.build). Freshness checked (hr-014): a stale feed is shown, never hidden.
ES / RTY / ZN: no live feed in the app, so only the context for their next session from the nightly cache (yesterday's shape, VIX).
Every number comes from scratch/statbook/results.json (hr-019). Writes public/statbook_today.json and merges it into learning_monitor.json
as statBookToday (cv-130). Reads no outcome of today (only the situation so far), so no ledger look.
Usage: scratch/.venv/bin/python -I -W ignore scripts/statbook/today.py [--at 'YYYY-MM-DD HH:MM'] [--no-merge]
"""
import os, sys, json, time, argparse, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(REPO, 'scripts', 'ml_meta_labeling'))
import days as DY  # noqa: E402
RES = os.path.join(REPO, 'scratch', 'statbook', 'results.json')
OUTP = os.path.join(REPO, 'public', 'statbook_today.json')


class Book:
    def __init__(self):
        self.R = json.load(open(RES))

    def get(self, root, prefix, split='all'):
        for l in self.R['roots'].get(root, {}).get('lines', []):
            if l['label'].startswith(prefix) and l.get('split', 'all') == split:
                return l
        return None

    def cite(self, root, prefix, vix_t=None):
        """The line for all days and, when it exists, for today's VIX group."""
        a = self.get(root, prefix)
        if a is None: return None
        out = dict(label=a['label'], all=pick(a))
        if vix_t and vix_t != 'na':
            v = self.get(root, prefix, f'vix_t={vix_t}')
            if v is not None and 'real' in v: out['vix'] = dict(pick(v), group=vix_t)
        return out


def pick(l):
    return {k: l[k] for k in ('n', 'real', 'base', 'gap', 'verdict', 'values', 'expect') if k in l}


def db_minutes(lo, hi):
    """The app's NQ minute view, both bounds (cv-009). ts is naive ET."""
    from db import get_connection
    c = get_connection()
    q = """SELECT contract, ts, open::float o, high::float h, low::float l, close::float c, volume::float v FROM price_bars_primary
           WHERE symbol = 'NQ' AND ts >= %s AND ts < %s ORDER BY ts"""
    m = pd.read_sql(q, c, params=(lo, hi)); c.close()
    ts = pd.to_datetime(m.ts)
    m['trade_date'] = (ts + pd.Timedelta(hours=6)).dt.normalize()
    m['et_min'] = (ts.dt.hour * 60 + ts.dt.minute).astype('int16')
    return m, ts


REF = os.path.join(REPO, 'scratch', 'statbook', 'nq_ref.json')


def nq_reference(td, rebuild=False):
    """The prior 252 full NQ sessions' IB width / ADR20 and overnight range / ADR20 (scale-free, so the contract does not matter). Written by
    the nightly full run; the 5-minute run only reads it (no 16-year load every 5 minutes). Rebuilt on the spot if missing or not before td."""
    if not rebuild and os.path.exists(REF):
        r = json.load(open(REF))
        if r['through'] < str(td.date()): return r
    ref = DY.load('NQ').f_all; ref = ref[ref.full & (ref.trade_date < td)].tail(252)
    r = dict(through=str(ref.trade_date.max().date()), ibw=((ref.ib_h - ref.ib_l) / ref.adr20).round(5).tolist(), onr=((ref.on_h - ref.on_l) / ref.adr20).round(5).tolist())
    json.dump(r, open(REF, 'w')); return r


def fmt_pct(x):
    return None if x is None or not np.isfinite(x) else round(float(x), 3)


def attach_outlook(out, t, H, L, C, nb, now, record, provisional=False):
    """The day outlook (row 476, outlook.py): 'days like today' at the checkpoints reached. Frozen in statbook_outlook the first time a
    checkpoint is written (live runs only). A failure is shown on the card, never breaks the readings."""
    try:
        import outlook as OL
        o = OL.outlook_for(t, H, L, C, nb); o['provisional'] = provisional
        if nb > OL.IB:   # what has already played out since 10:30 (headlines drop resolved items)
            tk = DY.SPEC['NQ']['tick']; ibh, ibl = float(np.max(H[:OL.IB])), float(np.min(L[:OL.IB]))
            o['since1030'] = dict(ibUp=bool(np.max(H[OL.IB:nb]) >= ibh + tk), ibDn=bool(np.min(L[OL.IB:nb]) <= ibl - tk),
                                  gapFilled=bool(np.min(L[:nb]) <= t['pd_c'] <= np.max(H[:nb])))
        if score := (json.load(open(OL.SCORE)) if os.path.exists(OL.SCORE) else None): o['forward'] = score
        if os.path.exists(OL.WF):
            w = json.load(open(OL.WF)); o['history'] = {cp: {k: {x: v[x] for x in ('n', 'bss', 'ci', 'passed', 'byEra', 'calib') if x in v}
                                                             for k, v in r.items() if isinstance(v, dict)} for cp, r in w['cps'].items()}
            o['historyWindow'] = w['window']
        if record and not provisional: o['recorded'] = OL.record(o, 'NQ', pd.Timestamp(t['trade_date']), now)
        for x in o['checkpoints']:
            for f in ('probs', 'baseProbs', 'used', 'droppedKeys', 'codes'): x.pop(f, None)
        out['outlook'] = o
    except Exception as e:
        out['outlook'] = dict(error=repr(e)[:300])


def readings_live(B, now, record=False):
    """NQ: everything known at `now` (bars through the last completed minute, cv-118)."""
    lo = (now - pd.Timedelta(days=45)).strftime('%Y-%m-%d'); hi = (now + pd.Timedelta(days=1)).strftime('%Y-%m-%d')
    m, ts = db_minutes(lo, hi)
    m = m[ts <= now.floor('min') - pd.Timedelta(minutes=1)]            # completed bars only
    last_bar = pd.to_datetime(m.ts).max() if len(m) else None
    cal = m.groupby(['trade_date', 'contract']).size().reset_index(name='n').sort_values('n').drop_duplicates('trade_date', keep='last')[['trade_date', 'contract']]
    D = DY.build('NQ', m, cal)
    f = D.f_all
    td = (now + pd.Timedelta(hours=6)).normalize()
    sp = DY.SPEC['NQ']; r0, r1 = sp['rth']; tk = sp['tick']
    et = now.hour * 60 + now.minute
    rows = f[f.trade_date == td]
    out = dict(root='NQ', live=True, tradeDate=str(td.date()), lastBar=str(last_bar) if last_bar is not None else None, readings=[])
    age = (now - last_bar).total_seconds() / 60 if last_bar is not None else None
    in_rth = r0 <= et < r1 and now.dayofweek < 5
    out['stale'] = bool(in_rth and (age is None or age > 3))
    out['ageMin'] = round(age, 1) if age is not None else None
    if rows.empty:   # weekend / before the 18:00 open: the next session's context from the last completed day
        ctx = readings_context(B, 'NQ'); ctx.update(lastBar=out['lastBar'], note='market closed: context for the next session from the last completed day')
        return ctx
    t = rows.iloc[0].copy(); k = int(t.k); out['contract'] = t.contract
    # percentiles need a year of history: the scale-free ratios (IB width / ADR20, overnight range / ADR20) of the prior 252 full sessions come
    # from the nightly cache (same definitions, days.py); 45 days of the live view cover ADR20 and the 20-day means
    ref = nq_reference(td)
    if np.isfinite(t.adr20) and len(ref['ibw']) >= 60:
        t['ibw_pct'] = float((np.array(ref['ibw']) < (t.ib_h - t.ib_l) / t.adr20).mean())
        t['onr_pct'] = float((np.array(ref['onr']) < (t.on_h - t.on_l) / t.adr20).mean())
    vix_t = t.vix_t if isinstance(t.vix_t, str) else 'na'
    adr = t.adr20; out['adr20'] = round(float(adr), 2) if np.isfinite(adr) else None; out['vixGroup'] = vix_t
    R = out['readings']

    def add(key, title, now_txt, prefix, state=None, levels=None):
        R.append(dict(key=key, title=title, now=now_txt, state=state, levels=levels, book=B.cite('NQ', prefix, vix_t)))

    context(R, B, 'NQ', t, vix_t, add)
    # ---- the overnight so far / final
    if np.isfinite(t.get('onr_pct', np.nan)):
        g = 'small' if t.onr_pct < 1 / 3 else ('large' if t.onr_pct >= 2 / 3 else 'middle')
        txt = f"Overnight range {t.on_h - t.on_l:.2f} pts = {(t.on_h - t.on_l) / adr:.2f} of the 20-day range ({g} third{' so far' if (et < r0 or et >= 1080) else ''})"
        if g != 'middle':
            add('onr', 'Overnight range size', txt, f"S10 {'SMALL' if g == 'small' else 'LARGE'} overnight range", state=g)
        else:
            R.append(dict(key='onr', title='Overnight range size', now=txt, state=g, book=None))
    if not (et >= r0 or td.date() < now.normalize().date()) or D.nbar_k[k] == 0:
        if len(m):   # before the open: a PREVIEW of the 09:30 outlook with the last price standing in for the open (not recorded)
            tp = t.copy(); tp['o'] = float(m.c.iloc[-1])
            attach_outlook(out, tp, np.array([]), np.array([]), np.array([]), 0, now, record=False, provisional=True)
        return out
    H = D.Hk[k]; L = D.Lk[k]; C = D.Ck[k]; nb = int(min(D.nbar_k[k], max(0, et - r0)))   # minutes of RTH done
    if nb <= 0: return out
    attach_outlook(out, t, H, L, C, nb, now, record=record)
    H, L, C = H[:nb], L[:nb], C[:nb]; o = t.o
    hi_so, lo_so = float(np.max(H)), float(np.min(L))
    # open location
    if t.on_l < o < t.on_h:
        th, tl = hi_so >= t.on_h, lo_so <= t.on_l
        add('on_in', 'Open inside the overnight range', f"Opened {o:.2f} inside ON {t.on_l:.2f}-{t.on_h:.2f}. ONH touched: {'yes' if th else 'no'}; ONL touched: {'yes' if tl else 'no'}",
            'S08 open INSIDE overnight range -> touches ONH or ONL', state='done' if (th or tl) else 'waiting', levels=dict(onh=t.on_h, onl=t.on_l))
        if th != tl:
            add('on_other', 'One overnight extreme touched: the other one too?', f"{'ONH' if th else 'ONL'} touched; {'ONL' if th else 'ONH'} {'touched' if (tl if th else th) else 'not yet'}",
                f"S09 {'ONH' if th else 'ONL'} touched first", state='waiting')
    if np.isfinite(t.pd_h) and o > t.pd_h:
        back = lo_so <= t.pd_h
        add('above_pdh', 'Opened above yesterday\'s high', f"Open {o:.2f} above PDH {t.pd_h:.2f}; back to it: {'yes' if back else 'not yet'}", 'S13 open ABOVE yesterday\'s high', state='done' if back else 'waiting', levels=dict(pdh=t.pd_h))
    if np.isfinite(t.pd_l) and o < t.pd_l:
        back = hi_so >= t.pd_l
        add('below_pdl', 'Opened below yesterday\'s low', f"Open {o:.2f} below PDL {t.pd_l:.2f}; back to it: {'yes' if back else 'not yet'}", 'S13 open BELOW yesterday\'s low', state='done' if back else 'waiting', levels=dict(pdl=t.pd_l))
    if np.isfinite(t.pd_c) and o != t.pd_c and np.isfinite(adr):
        gp = (o - t.pd_c) / adr; ag = abs(gp)
        b = '<0.10' if ag < 0.1 else ('0.10-0.25' if ag < 0.25 else ('0.25-0.50' if ag < 0.5 else '>0.50'))
        filled = (lo_so <= t.pd_c) if gp > 0 else (hi_so >= t.pd_c)
        add('gap', 'Gap from yesterday\'s close', f"Gap {o - t.pd_c:+.2f} pts ({gp:+.2f} of the 20-day range, bucket {b}); filled: {'yes' if filled else 'not yet'}",
            f"S14 GAP FILL (touch yesterday's close), gap {b}", state='done' if filled else 'waiting', levels=dict(pdc=t.pd_c))
    if np.isfinite(t.pd_vah):
        inside = t.pd_val <= o <= t.pd_vah
        touched = (lo_so <= t.pd_poc <= hi_so)
        add('poc', 'Yesterday\'s POC', f"Open {'inside' if inside else 'outside'} yesterday\'s value {t.pd_val:.2f}-{t.pd_vah:.2f}; POC {t.pd_poc:.2f} touched: {'yes' if touched else 'not yet'}",
            f"S16 yesterday's POC touched (open {'INSIDE' if inside else 'OUTSIDE'} value)", state='done' if touched else 'waiting', levels=dict(poc=t.pd_poc, vah=t.pd_vah, val=t.pd_val))
        if not inside:
            closes = C[29::30]; ins = (closes >= t.pd_val) & (closes <= t.pd_vah)
            armed = any(ins[i] and ins[i - 1] for i in range(1, len(ins)))
            far = t.pd_val if o > t.pd_vah else t.pd_vah
            reached = (lo_so <= far) if o > t.pd_vah else (hi_so >= far)
            add('r80', '80% rule watch', f"Opened outside value; two half-hours closed back inside: {'YES (armed)' if armed else 'not yet'}; far side {far:.2f} {'reached' if reached else 'not reached'}",
                'S15 80% RULE', state='armed' if armed else 'waiting', levels=dict(far=far))
    for n in (5, 15, 30):
        if nb >= n:
            orh, orl = float(np.max(H[:n])), float(np.min(L[:n]))
            u = bool(np.any(H[n:] >= orh + tk)); d = bool(np.any(L[n:] <= orl - tk))
            st = 'both' if (u and d) else ('one' if (u or d) else 'none')
            add(f'or{n}', f'{n}-minute opening range', f"{orl:.2f}-{orh:.2f}: broken {'both sides' if st == 'both' else ('one side' if st == 'one' else 'not yet')}",
                f"S24 {n}-min opening range broken on BOTH sides", state=st, levels=dict(orh=orh, orl=orl))
    # ---- the IB (first hour)
    ib = sp['ib']
    if nb >= ib:
        ibh, ibl = float(np.max(H[:ib])), float(np.min(L[:ib])); W = ibh - ibl
        ext = {f'{x}x': [round(ibh + x * W, 2), round(ibl - x * W, 2)] for x in (0.5, 1, 1.5, 2)}
        pct = t.ibw_pct
        g = 'narrow' if pct < 1 / 3 else ('wide' if pct >= 2 / 3 else 'middle') if np.isfinite(pct) else 'n/a'
        add('ibw', 'IB width', f"IB {ibl:.2f}-{ibh:.2f} = {W:.2f} pts ({W / adr:.2f} of the 20-day range, {g} third)",
            f"S04 {'NARROW' if g == 'narrow' else 'WIDE'} IB" if g in ('narrow', 'wide') else 'S03 reaches 1x IB extension', state=g, levels=ext)
        if np.isfinite(t.ibw_m20) and np.isfinite(t.ibw_s20):
            if W > t.ibw_m20 + t.ibw_s20:
                add('ib1sd', 'IB wider than its 20-day mean + 1 SD', f"{W:.2f} vs {t.ibw_m20 + t.ibw_s20:.2f}", 'S21 WIDE IB (> mean + 1 SD)', state='wide')
            elif W < t.ibw_m20 - t.ibw_s20:
                add('ib1sd', 'IB narrower than its 20-day mean - 1 SD', f"{W:.2f} vs {t.ibw_m20 - t.ibw_s20:.2f}", 'S21 NARROW IB (< mean - 1 SD)', state='narrow')
        u = np.where(H[ib:] >= ibh + tk)[0]; d = np.where(L[ib:] <= ibl - tk)[0]
        iu = u[0] + ib if len(u) else None; idn = d[0] + ib if len(d) else None
        st = 'both' if (iu is not None and idn is not None) else ('one' if (iu is not None or idn is not None) else 'none')
        add('ibbreak', 'IB break so far', {'none': 'IB not broken yet', 'one': f"IB {'high' if iu is not None else 'low'} broken", 'both': 'both IB sides broken'}[st],
            'S01 IB breaks on both sides' if st != 'none' else 'S01 IB holds all day', state=st)
        side = 'above' if C[ib - 1] > (ibh + ibl) / 2 else 'below'
        add('ibmid', 'IB closed vs its midpoint', f"10:30 close {C[ib - 1]:.2f} {side} the midpoint {(ibh + ibl) / 2:.2f}", 'S02 IB close above/below midpoint', state=side)
        first = min([x for x in (iu, idn) if x is not None], default=None)
        if first is not None:
            late = first >= 120
            add('ibtime', 'When the IB first broke', f"first break at {(r0 + first) // 60:02d}:{(r0 + first) % 60:02d} ({'after' if late else 'before'} 11:30)",
                f"S03 first IB break {'AFTER' if late else 'BEFORE'} 11:30", state='late' if late else 'early')
            if iu != idn:
                hf = iu is not None and (idn is None or iu < idn)
                add('ibfirst', f"IB {'high' if hf else 'low'} broke first: the other side too?", f"other side {'broken' if st == 'both' else 'not yet'}",
                    f"S06 IB {'HIGH' if hf else 'LOW'} breaks first", state='done' if st == 'both' else 'waiting')
    # ---- range vs mean + 1 SD
    if np.isfinite(t.rr_m20) and np.isfinite(t.rr_s20):
        thr = t.rr_m20 + t.rr_s20; g = np.maximum.accumulate(H) - np.minimum.accumulate(L); hit = np.where(g >= thr)[0]
        if len(hit):
            tr = hit[0]; when = 'before 12:00' if tr < 150 else 'after 12:00'
            add('rng1sd', 'Range already past its 20-day mean + 1 SD', f"range {hi_so - lo_so:.2f} vs {thr:.2f} (reached at {(r0 + tr) // 60:02d}:{(r0 + tr) % 60:02d}); 0.25 more = {0.25 * adr:.2f} pts beyond the high or low",
                'S20 range hits mean + 1 SD', state=when, levels=dict(up=round(hi_so + 0.25 * adr, 2), dn=round(lo_so - 0.25 * adr, 2)))
        else:
            R.append(dict(key='rng1sd', title='Range vs its 20-day mean + 1 SD', now=f"range {hi_so - lo_so:.2f} of {thr:.2f} so far", state='below', book=B.cite('NQ', 'S20 range hits mean + 1 SD', vix_t)))
    if nb >= 60:
        ih, il = int(np.argmax(H)), int(np.argmin(L))
        add('fh', 'Is the day\'s high or low still the first hour\'s?', f"high {'from the first hour' if ih < 60 else 'made later'}, low {'from the first hour' if il < 60 else 'made later'}",
            'S23 the RTH high OR low is set in the first hour', state='holding' if (ih < 60 or il < 60) else 'neither')
    return out


def px(root, x):
    return f'{x:.4f}'.rstrip('0').rstrip('.') if root == 'ZN' else f'{x:.2f}'


def context(R, B, root, t, vix_t, add):
    """Readings known before the open: yesterday's shape, VIX, weekday, implied move."""
    tk = DY.SPEC[root]['tick']
    if t.get('pd_inside') == 1:
        add('inside', 'Yesterday was an inside day', 'yesterday\'s range sat inside the day before', 'S12 INSIDE DAY yesterday -> today breaks yesterday\'s high or low', state='yes')
    if t.get('pd_poor_h') == 1:
        add('poorh', 'Yesterday left a poor high', f"high {px(root, t.pd_h)} printed in 2+ half-hours", 'S17 POOR HIGH yesterday -> traded through within 1 session', state='yes', levels=dict(pdh=t.pd_h))
    if t.get('pd_poor_l') == 1:
        add('poorl', 'Yesterday left a poor low', f"low {px(root, t.pd_l)} printed in 2+ half-hours", 'S17 POOR LOW yesterday -> traded through within 1 session', state='yes', levels=dict(pdl=t.pd_l))
    if np.isfinite(t.get('pd_sp_ticks', np.nan)) and np.isfinite(t.adr20) and t.pd_sp_ticks * tk >= 0.05 * t.adr20:
        add('sp', 'Single prints in yesterday\'s profile', f"zone {px(root, t.pd_sp_lo)}-{px(root, t.pd_sp_hi)}", 'S18 SINGLE PRINTS', state='yes', levels=dict(lo=t.pd_sp_lo, hi=t.pd_sp_hi))
    if t.get('vix_chg_pct', 0) >= 0.95:
        add('vixspike', 'VIX spiked at its last close', 'the last VIX close-to-close % change was in its top 5% (trailing year)', 'S27 day after a VIX SPIKE (top 5% daily % change) -> RTH range', state='yes')
    imp = {'ES': 'VIX', 'NQ': 'VXN'}.get(root)
    if imp and np.isfinite(t.get('pd_c', np.nan)):
        v = DY.vix_prior([t.trade_date], imp).close.iloc[0]
        if np.isfinite(v):
            pts = t.pd_c * v / 100 / np.sqrt(252)
            add('implied', f'{imp}-implied move today', f"{imp} {v:.2f} -> 1 SD = {pts:.0f} pts ({t.pd_c - pts:.0f} - {t.pd_c + pts:.0f} from yesterday\'s close)",
                f"S26 {root} close-to-close move INSIDE the {imp}-implied 1 SD", state='band', levels=dict(lo=round(t.pd_c - pts, 2), hi=round(t.pd_c + pts, 2)))
    wd = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri'][t.trade_date.dayofweek] if t.trade_date.dayofweek < 5 else None
    if wd:
        hi = B.get(root, 'S25 weekday of the WEEKLY HIGH'); lo = B.get(root, 'S25 weekday of the WEEKLY LOW')
        if hi and lo:
            R.append(dict(key='weekday', title=f'{wd}: share of weeks whose high / low lands today', now=f"high {hi['values'][wd]:.0%}, low {lo['values'][wd]:.0%} (random 20% each)",
                          state=wd, book=None, values=dict(high=float(hi['values'][wd]), low=float(lo['values'][wd]))))


def readings_context(B, root):
    """ES / RTY / ZN: context for the next session from the last completed day in the nightly cache."""
    D = DY.load(root); f = D.f_all[D.f_all.full].reset_index(drop=True)
    last = f.iloc[-1]
    # 'today' = the session after the last completed one: its pd_* are the last day's levels
    nxt = pd.Series(dict(trade_date=last.trade_date + pd.offsets.BDay(1), pd_inside=float(last.h <= f.iloc[-2].h and last.l >= f.iloc[-2].l),
                         pd_poor_h=last.poor_h, pd_poor_l=last.poor_l, pd_h=last.h, pd_l=last.l, pd_c=last.c, pd_sp_ticks=last.sp_ticks,
                         pd_sp_lo=last.sp_lo, pd_sp_hi=last.sp_hi, adr20=float(f.frange.tail(20).mean()), vix_chg_pct=np.nan))
    vx = DY.vix_prior([nxt.trade_date]); vix_t = 'na'
    if np.isfinite(vx.pct.iloc[0]):
        p = vx.pct.iloc[0]; vix_t = 'lowVIX' if p < 1 / 3 else ('midVIX' if p < 2 / 3 else 'highVIX'); nxt['vix_chg_pct'] = vx.chg_pct.iloc[0]
    behind = (pd.Timestamp.now().normalize() - last.trade_date).days
    out = dict(root=root, live=False, basedOn=str(last.trade_date.date()), forSession=str(nxt.trade_date.date()), vixGroup=vix_t, readings=[],
               stale=bool(behind > 4), daysBehind=int(behind),
               note='no live feed for this market in the app: context for its next session from the last completed day')
    R = out['readings']

    def add(key, title, now_txt, prefix, state=None, levels=None):
        R.append(dict(key=key, title=title, now=now_txt, state=state, levels=levels, book=B.cite(root, prefix, vix_t)))
    context(R, B, root, nxt, vix_t, add)
    return out



# ---- HEADLINES (user 2026-12-12: 'It should have headline the more impactful items of the day'). Every live item that beats its baseline
# (stat-book verdict real / small lean vs random; outlook line better than usual in the history check and leaning beyond 2 SE) is ranked by
# how far it moves the odds from usual: probability items by |p - usual| in points, size items by half the relative change in range
# (a display ranking only, decides nothing). Worded toward the likely outcome; finished items (already touched / broken) drop out.
HL_TOP = 4
HL_MIN = 0.05   # display floor: an item must move the odds by 5 points (or the range by 10 %) to be a headline
DONE_STATES = {'done', 'both'}


def _p(x):
    return f'{round(100 * x)}%'


def _x(x):
    return f'{x:.2f}x'


def _lean_cls(p, b, n):
    return n > 0 and 0 < b < 1 and abs(p - b) > 2 * np.sqrt(b * (1 - b) / n)


def headlines(mk):
    """Top items of the day for one market's readings (+ the NQ day outlook)."""
    H = []
    o = mk.get('outlook') or {}
    cps = o.get('checkpoints') or []
    dt_shown = False; hl_keys = set(); gone = o.get('since1030') or {}
    if cps and not o.get('provisional'):
        x = cps[-1]; src = f"Day outlook {x['clock']} ({x['n']} days like this)"
        d = x.get('dayType') or {}; p, b = d.get('p'), d.get('base')
        if d.get('hist') == 'skill' and p and b and all(v is not None for v in p + b):
            j = int(np.argmax(np.array(p) - np.array(b)))
            if j != 1 and _lean_cls(p[j], b[j], x['n']):
                mp = x['more']['pts']
                H.append(dict(impact=p[j] - b[j], src=src, kind='size', dir='less' if j == 0 else 'more',
                              text=f"Likely a {'quiet' if j == 0 else 'big'} day: {_p(p[j])} {'quiet' if j == 0 else 'big'} (usually {_p(b[j])}); "
                                   f"{'range' if x['cp'] == 'open' else 'more range from here'} about {mp[1]} pts"))
                dt_shown = True
        for l in x.get('lines') or []:
            if l.get('hist') != 'skill' or l['key'] in ('onh', 'onl', 'pdh', 'pdl', 'gf'):   # touch lines at the open are mostly distance
                continue
            if (l['key'] == 'hin' and gone.get('ibUp')) or (l['key'] == 'lin' and gone.get('ibDn')) or (l['key'] == 'brk' and (gone.get('ibUp') or gone.get('ibDn'))) \
                    or (l['key'] == 'gf2' and gone.get('gapFilled')):
                continue   # already played out
            if l['key'] == 'brk':
                pp, bb = np.array(l['p'] or [np.nan] * 4, float), np.array(l['base'] or [np.nan] * 4, float)
                if not np.all(np.isfinite(pp)): continue
                j = int(np.argmax(pp - bb))
                if _lean_cls(pp[j], bb[j], l['n']):
                    H.append(dict(impact=pp[j] - bb[j], src=src, kind='odds', text=f"First hour {BRK_HL[j]}: {_p(pp[j])} (usually {_p(bb[j])})"))
                continue
            if not l.get('lean') or l.get('p') is None: continue
            p1, b1 = l['p'], l['base']; yes = p1 >= 0.5
            t = OUTLOOK_HL.get(l['key'])
            if not t: continue
            H.append(dict(impact=abs(p1 - b1), src=src, kind='odds',
                          text=f"{t[0] if yes else t[1]}: {_p(p1 if yes else 1 - p1)} (usually {_p(b1 if yes else 1 - b1)})")); hl_keys.add(l['key'])
    for r in mk.get('readings') or []:
        if r.get('state') in DONE_STATES: continue
        if r.get('key') == 'weekday':
            continue
        bk = (r.get('book') or {}).get('all') or {}
        if bk.get('verdict') not in ('HOLDS', 'PARTLY') or bk.get('real') is None or bk.get('base') is None: continue
        if dt_shown and r['key'] in ('onr', 'ib1sd', 'ibw'): continue   # already inside the day outlook's match
        if r['key'] == 'fh' and hl_keys & {'hin', 'lin'}: continue      # the outlook's own high / low line is the more specific one
        f = READING_HL.get(r['key'])
        if not f: continue
        t = f(r, bk['real'], bk['base'])
        if not t: continue
        size = 'ADR20' in (r['book'].get('label') or '') and 'share' not in (r['book'].get('label') or '')
        imp = abs(bk['real'] - bk['base']) / bk['base'] / 2 if size else abs(bk['real'] - bk['base'])
        H.append(dict(impact=imp, src=f"Stat book {(r['book'].get('label') or '')[:3]} (n {bk.get('n')}, {'real' if bk['verdict'] == 'HOLDS' else 'small'} lean vs random)",
                      kind='size' if size else 'odds', dir=('more' if bk['real'] > bk['base'] else 'less') if size else None, text=t))
    wd = next((r for r in mk.get('readings') or [] if r.get('key') == 'weekday'), None)
    if wd and wd.get('values'):
        k, v = max(wd['values'].items(), key=lambda kv: abs(kv[1] - 0.2))
        if abs(v - 0.2) >= 0.08:
            H.append(dict(impact=abs(v - 0.2), src='Stat book S25 (weekly high / low by weekday; reference)', kind='odds',
                          text=f"{wd['state']}: the week's {k} lands today in {_p(v)} of weeks (20% if evenly spread)"))
    # one size story: the day outlook's day type (tested on several readings at once) leads; a stat-book size item pointing the SAME way is
    # redundant, one pointing the OTHER way is kept as a 'but' inside the headline (it is information the match does not use)
    dth = next((h for h in H if h['kind'] == 'size' and h['src'].startswith('Day outlook')), None)
    if dth:
        other = [h for h in H if h['kind'] == 'size' and h is not dth]
        against = [h for h in other if h.get('dir') and h['dir'] != dth['dir'] and h['impact'] >= HL_MIN]
        if against:
            a = max(against, key=lambda h: h['impact'])
            dth['text'] += f"; but: {a['text'][0].lower() + a['text'][1:]} (not part of this match)"; dth['caution'] = a['src']
        H = [h for h in H if not (h['kind'] == 'size' and h is not dth)]
    H = [h for h in H if h['impact'] >= HL_MIN]
    H.sort(key=lambda h: -h['impact'])
    for h in H: h['impact'] = round(float(h['impact']), 3)
    return H[:HL_TOP]


BRK_HL = ['holds on both sides', 'breaks up only', 'breaks down only', 'breaks both sides']
OUTLOOK_HL = {'hin': ("The day's high is probably already in", "The day's high is probably still to come"),
              'lin': ("The day's low is probably already in", "The day's low is probably still to come"),
              'gf2': ('The gap probably fills after 10:30', 'The gap probably stays open'),
              'up': ('Closes above the open', 'Closes below the open'), 'up2': ('Closes above the 10:30 price', 'Closes below the 10:30 price')}


def _rel(r, b):
    return 'more' if r > b else 'less'


READING_HL = {
    'vixspike': lambda r, R, B: f"{'Bigger' if R > B else 'Smaller'} day likely after the VIX spike: range runs {_x(R)} the 20-day average (random days {_x(B)})",
    'onr': lambda r, R, B: f"{'Quieter' if R < B else 'Bigger'} day likely ({r['state']} overnight range): range {_x(R)} the 20-day average (usually {_x(B)})",
    'ib1sd': lambda r, R, B: f"{'Quieter' if R < B else 'Bigger'} day likely ({r['state']} first hour vs its 20-day spread): range {_x(R)} (usually {_x(B)})",
    'ibw': lambda r, R, B: (f"A full 1x first-hour extension is {'unlikely' if R < 0.5 else 'likely'} ({r['state']} first hour): {_p(R)} (random {_p(B)})"),
    'ibtime': lambda r, R, B: (f"Late first-hour break: a 1x extension came only {_p(R)} (random {_p(B)})" if r['state'] == 'late' else None),
    'ibfirst': lambda r, R, B: f"{r['title'].split(':')[0]}: the other side breaks too {_p(R)} (random {_p(B)})",
    'ibbreak': lambda r, R, B: (f"The first hour almost always breaks: it held all day only {_p(R)} (random {_p(B)})" if r['state'] == 'none' else None),
    'rng1sd': lambda r, R, B: (f"Range already past its 20-day mean + 1 SD: another 0.25 day-range came {_p(R)} (random {_p(B)})" if r['state'] != 'below' else None),
    'fh': lambda r, R, B: (f"The day's high or low is probably the first hour's: {_p(R)} (random {_p(B)})" if r['state'] == 'holding' else None),
    'gap': lambda r, R, B: f"Gap fill (back to yesterday's close): {_p(R)} (random {_p(B)})",
    'below_pdl': lambda r, R, B: f"Opened below yesterday's low: trades back to it {_p(R)} (random {_p(B)})",
    'above_pdh': lambda r, R, B: f"Opened above yesterday's high: trades back to it {_p(R)} (random {_p(B)})",
    'poorh': lambda r, R, B: f"Yesterday's poor high gets traded through within a session {_p(R)} (random {_p(B)})",
    'poorl': lambda r, R, B: f"Yesterday's poor low gets traded through within a session {_p(R)} (random {_p(B)})",
    'inside': lambda r, R, B: f"After an inside day, today breaks yesterday's high or low {_p(R)} (random {_p(B)})",
    'poc': lambda r, R, B: f"Yesterday's POC gets touched {_p(R)} (random {_p(B)})",
    'on_in': lambda r, R, B: f"An overnight extreme gets touched {_p(R)} (random {_p(B)})",
}


# ---- MORNING EDITION (user 2026-12-12: 'It should be published at 8am'). The first run at or after 08:00 ET on a weekday (the 5-minute cron)
# freezes that morning's headlines + the pre-open outlook preview for NQ: public/statbook_morning.json (shown on the card all day, unchanged,
# beside the live headlines), one line appended to scratch/statbook/morning_editions.jsonl (the record), and a phone push through the user's
# own Home Assistant webhook when HA_ALERT_WEBHOOK_URL is set in .env (the same channel as server/services/alertNotifier.js; skipped otherwise).
MORNING = os.path.join(REPO, 'public', 'statbook_morning.json')
MORNING_LOG = os.path.join(REPO, 'scratch', 'statbook', 'morning_editions.jsonl')
MORNING_FROM, MORNING_TO = 8 * 60, 9 * 60 + 30


def _env(key):
    try:
        for line in open(os.path.join(REPO, '.env')):
            if line.startswith(key + '='): return line.split('=', 1)[1].strip().strip('"').strip("'") or None
    except OSError: pass
    return os.environ.get(key)


def push_phone(title, message):
    url = _env('HA_ALERT_WEBHOOK_URL')
    if not url: return dict(ok=False, note='HA_ALERT_WEBHOOK_URL not set: shown on the card only')
    import urllib.request
    try:
        req = urllib.request.Request(url, data=json.dumps(dict(title=title, message=message, source='trading-journal')).encode(), headers={'content-type': 'application/json'}, method='POST')
        with urllib.request.urlopen(req, timeout=8) as r: return dict(ok=200 <= r.status < 300, note=None if r.status < 300 else f'HA webhook returned {r.status}')
    except Exception as e:
        return dict(ok=False, note=repr(e)[:160])


def morning_edition(out, now, persist):
    """Returns today's morning edition (made now if due), or None."""
    nq = out['markets'].get('NQ') or {}
    if not nq.get('live') or not nq.get('tradeDate'): return None
    td = nq['tradeDate']
    try: ex = json.load(open(MORNING)) if os.path.exists(MORNING) else None
    except Exception: ex = None
    if ex and ex.get('tradeDate') == td: return ex
    et = now.hour * 60 + now.minute
    if now.dayofweek >= 5 or not (MORNING_FROM <= et < MORNING_TO) or str(now.date()) != td: return None
    o = nq.get('outlook') or {}; pre = (o.get('checkpoints') or [None])[0] if o.get('provisional') else None
    ed = dict(tradeDate=td, published=now.strftime('%Y-%m-%d %H:%M'), lastBar=nq.get('lastBar'), stale=nq.get('stale'), headlines=nq.get('headlines') or [],
              preview=None if not pre else {k: pre.get(k) for k in ('narrative', 'dayType', 'more', 'n', 'nBase', 'matchedOn', 'dropped', 'today')})
    hl = ed['headlines']
    msg = '\n'.join(f"{i + 1}. {h['text']}" for i, h in enumerate(hl)) or "Nothing moves today's odds much from an ordinary day."
    if pre and isinstance((pre.get('dayType') or {}).get('p'), list) and all(x is not None for x in pre['dayType']['p']):
        p = pre['dayType']['p']; msg += f"\nPre-open match ({pre['n']} days, last price as the open): quiet {p[0]:.0%} / normal {p[1]:.0%} / big {p[2]:.0%}."
    if nq.get('stale'): msg = 'PRICE FEED STALE: check before trusting.\n' + msg
    ed['message'] = msg
    if persist:
        ed['push'] = push_phone(f'NQ morning outlook {td}', msg)
        tmp = MORNING + f'.{os.getpid()}.tmp'; json.dump(ed, open(tmp, 'w')); os.replace(tmp, MORNING)
        with open(MORNING_LOG, 'a') as f: f.write(json.dumps(ed) + '\n')
    return ed


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--at'); ap.add_argument('--no-merge', action='store_true')
    ap.add_argument('--nq-only', action='store_true', help='the 5-minute run: refresh NQ live, keep the other markets from the last full run'); a = ap.parse_args()
    now = pd.Timestamp(a.at) if a.at else pd.Timestamp.now(tz='America/New_York').tz_localize(None)
    B = Book()
    out = dict(generated=now.strftime('%Y-%m-%d %H:%M'), bookBuilt=B.R.get('built'), row=475, markets={})
    prev = {}
    if a.nq_only and os.path.exists(OUTP):
        try: prev = json.load(open(OUTP)).get('markets', {})
        except Exception: prev = {}
    if not a.nq_only and not a.at:
        nq_reference((now + pd.Timedelta(hours=6)).normalize(), rebuild=True)
    jobs = [('NQ', lambda: readings_live(B, now, record=not a.at))] + [(r, (lambda r=r: readings_context(B, r))) for r in ('ES', 'RTY', 'ZN')]
    for root, fn in jobs:
        if a.nq_only and root != 'NQ' and root in prev:
            out['markets'][root] = prev[root]; continue
        try:
            out['markets'][root] = fn()
            try: out['markets'][root]['headlines'] = headlines(out['markets'][root])
            except Exception as e: out['markets'][root]['headlines'] = None; out['markets'][root]['headlineError'] = repr(e)[:200]
        except Exception as e:
            out['markets'][root] = dict(root=root, error=repr(e)[:300], readings=[])
    try: out['morning'] = morning_edition(out, now, persist=not a.at)
    except Exception as e: out['morning'] = dict(error=repr(e)[:200])
    tmp = OUTP + f'.{os.getpid()}.tmp'; json.dump(out, open(tmp, 'w'), default=lambda x: None if (isinstance(x, float) and not np.isfinite(x)) else (float(x) if isinstance(x, (np.floating, np.integer)) else str(x)))
    os.replace(tmp, OUTP)
    if not a.no_merge:
        sys.path.insert(0, HERE); import stats as ST
        print('merged' if ST.merge_monitor('statBookToday', OUTP) else 'MERGE FAILED')
    print({r: (len(v.get('readings', [])), v.get('error')) for r, v in out['markets'].items()})


if __name__ == '__main__':
    main()
