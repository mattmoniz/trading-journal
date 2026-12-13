"""Register row 485: the expiry-week package, FORWARD PAPER LOG. FROZEN prereg docs/EXPIRY_WEEK_PACKAGE_FORWARD_PREREG_20261213.md (12:00 ET 2026-12-13).
User 2026-12-13: 'enter daily at certain points ... not hold overnight'; 'You can bypass that 9:35 rule for this' (entries at the 09:30 open).

  scratch/.venv/bin/python -I -W ignore scripts/mining/expiry_week_forward.py selftest     # rule math + calendar on synthetic days (reads no bars)
  scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/mining/expiry_week_forward.py check     # loader parity on ALREADY-READ 2024-01..2025-05-16 (EXPLORE look, tests 0)
  scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/mining/expiry_week_forward.py nightly   # rebuild the log from 2026-12-14 (run_daily_calibration.sh)

Paper only: places no order and decides nothing until the formal read (prereg section 4: no p-value before it). Prices come from the stat book's own
loader (scripts/statbook/days.py load(), the building block under deepseek_pack.day_table(); hr-022); 'check' proves the two paths agree.
NQ and ES are computed separately; neither reads the other.
"""
import os, sys, json, subprocess
import numpy as np, pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path[:0] = [os.path.join(REPO, 'scripts', 'statbook'), os.path.join(REPO, 'scripts', 'mining')]
import days as DY  # noqa: E402
import calendar_vault as CV  # noqa: E402  (row 484 costs COST_PTS / USD_PT; day_rows for the parity check)

FAMILY = 'expiry_week_package_forward_20261213'
PREREG = 'docs/EXPIRY_WEEK_PACKAGE_FORWARD_PREREG_20261213.md'
START = pd.Timestamp('2026-12-14')
OUT = os.path.join(REPO, 'scratch', 'calendar_vault', 'forward')
LOG = os.path.join(OUT, 'expiry_week_log.csv')
SUMMARY = os.path.join(OUT, 'expiry_week_summary.json')
ROOTS = ('NQ', 'ES')
STALE_DAYS = 4            # prereg section 3
AGAINST_MIN_N = 12        # prereg section 4: early 'against' flag
FORMAL_WEEKS = 24         # prereg section 4: the one formal read
ARMS = {'A': 'morning long, 09:30 open -> 11:29 close (Mon-Thu of expiry week)',
        'B': 'expiry-Friday short, 09:30 open -> 15:59 close',
        'C1': 'described: Friday short 09:30 open -> 09:59 close',
        'C2': 'described: Friday add-on short at the 10:29 close when B is in profit there, -> 15:59 close',
        # Addendum A (prereg section 8, before any forward session; described only, counted tests unchanged): the user 2026-12-13 ~12:10
        'K1A': 'described: morning long only once the 09:30-10:00 half hour closes ABOVE the open, entry the 09:59 close -> 11:29 close',
        'K1B': 'described: Friday short only once the 09:30-10:00 half hour closes BELOW the open, entry the 09:59 close -> 15:59 close',
        'ONT': 'described: expiry-week Monday-night long, the 18:00 bar close -> the 01:59 bar close (Globex session into Tuesday)',
        # Addendum B (prereg section 9, 2026-12-13 13:02, before any forward session; described only): the EXACT Sim1 rules of register row 487
        'K1A_S': 'described: K1A with the Sim1 safety stop (server/config/expiryWeekTrades.json x ADR20 below the entry; NQ 0.25, ES 0.50)',
        'K1B_S': 'described: K1B with the Sim1 safety stop (server/config/expiryWeekTrades.json x ADR20 above the entry; 0.50 both markets)'}
NOT_MET = {'C2': 'B not in profit at the 10:29 close', 'K1A': 'the 09:30-10:00 half hour did not close above the open',
           'K1B': 'the 09:30-10:00 half hour did not close below the open', 'ONT': 'overnight bars missing at 18:00 or 01:59'}
NOT_MET |= {'K1A_S': NOT_MET['K1A'], 'K1B_S': NOT_MET['K1B']}
SIM1_CONFIG = os.path.join(REPO, 'server', 'config', 'expiryWeekTrades.json')
ADR_NEXT = os.path.join(OUT, 'adr20_next.json')     # read by server/services/expiryWeekOrders.js (row 487): the stat book's ADR20 for the next session


def stop_adr():
    """{(arm, root): stop multiple} from the ONE config the Sim1 service also reads."""
    c = json.load(open(SIM1_CONFIG))
    return {tuple(c['paperArm'][k]): float(v) for k, v in c['stopAdr'].items()}
ON_0159 = 479             # overnight clock (days.on_clock): 18:00 = 0, 01:59 = 479
COUNTED = [('A', 'NQ'), ('B', 'NQ')]
I_0959, I_1029, I_1129 = 29, 59, 119   # RTH minute index (0 = the 09:30 bar); C[i] = that bar's close
COLS = ['root', 'arm', 'date', 'dow', 'expiry_friday', 'status', 'side', 'entry', 'exit', 'pts_gross', 'pts_net', 'adr20', 'adr_net', 'usd_net', 'contract', 'note']


def expiry_friday_of(d):
    """The calendar rule (prereg section 2): the Friday ending d's Mon-Fri week, if it is dated the 15th-21st; else None."""
    fri = d + pd.Timedelta(days=4 - d.dayofweek)
    return fri if 15 <= fri.day <= 21 else None


def calendar_keys(lo, hi):
    keys = []
    for d in pd.bdate_range(lo, hi):
        fri = expiry_friday_of(d)
        if fri is not None:
            arms = ('A', 'K1A', 'K1A_S') + (('ONT',) if d.dayofweek == 1 else ()) if d.dayofweek <= 3 else ('B', 'C1', 'C2', 'K1B', 'K1B_S')
            keys += [(d, a, fri) for a in arms]
    return keys


def legs_for(arm, o, C, OC=None):
    """o: the 09:30 bar's open; C: the day's RTH closes, forward-filled (len 390); OC: the overnight closes INTO that day (len 930, 18:00 = 0).
    Returns [(side, entry, exit)] or [] when the arm does not trigger."""
    if arm == 'A':
        return [(+1, o, C[I_1129])]
    if arm == 'B':
        return [(-1, o, C[-1])]
    if arm == 'C1':
        return [(-1, o, C[I_0959])]
    if arm == 'C2':
        return [(-1, C[I_1029], C[-1])] if C[I_1029] < o else []
    if arm == 'K1A':
        return [(+1, C[I_0959], C[I_1129])] if C[I_0959] > o else []
    if arm == 'K1B':
        return [(-1, C[I_0959], C[-1])] if C[I_0959] < o else []
    if arm == 'ONT':
        return [(+1, OC[0], OC[ON_0159])] if OC is not None and np.isfinite(OC[0]) and np.isfinite(OC[ON_0159]) else []
    raise ValueError(arm)


def stopped_legs(arm, o, C, H, L, adr, mult):
    """K1A_S / K1B_S: the K1 leg with a safety stop mult x adr from the entry (the 09:59 close, = the 10:00 market fill), walked over the bars AFTER
    the entry bar through the exit bar. Hit when a bar's low (long) / high (short) reaches the stop; filled AT the stop (inside continuous RTH
    minutes a bar cannot open beyond a stop the previous bar did not reach; cv-030). Returns [(side, entry, exit, stopped)] or []."""
    base = legs_for(arm[:-2], o, C)
    if not base:
        return []
    side, en, ex = base[0]
    last = I_1129 if arm == 'K1A_S' else len(C) - 1
    sp = en - side * mult * adr
    path = L[I_0959 + 1:last + 1] if side > 0 else H[I_0959 + 1:last + 1]
    hit = np.flatnonzero(path <= sp) if side > 0 else np.flatnonzero(path >= sp)
    return [(side, en, sp, True)] if len(hit) else [(side, en, ex, False)]


def score(root, side, entry, exit_, adr):
    g = side * (exit_ - entry); n = g - CV.COST_PTS[root]
    return dict(pts_gross=round(g, 2), pts_net=round(n, 2), adr20=round(adr, 2), adr_net=round(n / adr, 4), usd_net=round(n * CV.USD_PT[root], 2))


def build_rows(root, D, keys):
    assert D.T == 390, (root, D.T)
    s = D.s; assert s.trade_date.is_unique
    pos = {pd.Timestamp(d): i for i, d in enumerate(s.trade_date)}
    fa = D.f_all.set_index('trade_date')
    stops = stop_adr()
    rows = []
    for d, arm, fri in keys:
        base = dict(root=root, arm=arm, date=d.date().isoformat(), dow=d.day_name()[:3], expiry_friday=fri.date().isoformat(), side='', entry=np.nan, exit=np.nan,
                    pts_gross=np.nan, pts_net=np.nan, adr20=np.nan, adr_net=np.nan, usd_net=np.nan, contract='', note='')
        if d not in pos:
            if d in fa.index:
                r = fa.loc[[d]].iloc[0]
                rows.append(base | dict(status='INCOMPLETE', contract=r.contract, note=f'nbar {int(r.nbar)}/390, overnight bars {int(r.on_n)}, prior-day bars {r.pd_nbar}'))
            else:
                rows.append(base | dict(status='NO_SESSION', note='no front-contract RTH bars in the stat book cache (holiday, feed or roll gap)'))
            continue
        i = pos[d]; t = s.iloc[i]; note = ''
        if arm in ('K1A_S', 'K1B_S'):
            mult = stops[(arm, root)]
            legs = stopped_legs(arm, float(t.o), D.C[i], D.H[i], D.L[i], float(t.adr20), mult)
            if legs:
                note = f"stop {mult} ADR20 {'HIT' if legs[0][3] else 'not hit'}"; legs = [legs[0][:3]]
        else:
            legs = legs_for(arm, float(t.o), D.C[i], D.OC[i])
        if not legs:
            rows.append(base | dict(status='NO_TRIGGER', contract=t.contract, adr20=round(float(t.adr20), 2), note=NOT_MET[arm]))
            continue
        side, en, ex = legs[0]
        rows.append(base | dict(status='SCORED', side='long' if side > 0 else 'short', entry=en, exit=ex, contract=t.contract, note=note) | score(root, side, en, ex, float(t.adr20)))
    return rows


def summarize(log, last_data, run_date):
    S = dict(built=pd.Timestamp.now(tz='America/New_York').strftime('%Y-%m-%d %H:%M'), prereg=PREREG, family=FAMILY, start=START.date().isoformat(),
             note='Paper log only. No p-value and no verdict before the formal read (prereg section 4).', arms=ARMS, markets={})
    for root in ROOTS:
        lg = log[log.root == root]; ld = last_data.get(root)
        stale = ld is None or (run_date - ld).days > STALE_DAYS
        m = dict(lastData=None if ld is None else ld.date().isoformat(), stale=bool(stale), statusCounts=lg.status.value_counts().to_dict(), arms={})
        for arm in ARMS:
            g = lg[(lg.arm == arm) & (lg.status == 'SCORED')]
            n = int(len(g))
            a = dict(n=n, counted=(arm, root) in COUNTED)
            if n:
                a |= dict(meanPts=round(float(g.pts_net.mean()), 2), meanAdr=round(float(g.adr_net.mean()), 4), meanUsd=round(float(g.usd_net.mean()), 2),
                          sumPts=round(float(g.pts_net.sum()), 2), sumUsd=round(float(g.usd_net.sum()), 2), win=round(float((g.pts_net > 0).mean()), 3),
                          worstPts=round(float(g.pts_net.min()), 2))
            a['read'] = 'nothing yet' if n == 0 else ('running with the history' if a['meanAdr'] > 0 else 'running against the history')
            a['againstFlag'] = bool(n >= AGAINST_MIN_N and a.get('sumPts', 0) < 0)
            m['arms'][arm] = a
        sc = lg[lg.status == 'SCORED']
        per = sc.groupby('expiry_friday').agg(nb=('arm', lambda x: int((x == 'B').sum())), na=('arm', lambda x: int((x == 'A').sum())))
        m['expiryWeeksCounted'] = int(((per.nb > 0) | (per.na >= 2)).sum())       # prereg section 4: B scored, or at least 2 scored mornings
        m['formalReadDue'] = bool(m['expiryWeeksCounted'] >= FORMAL_WEEKS)
        S['markets'][root] = m
    return S


def log_look(kind, window, label, ref):
    lk = dict(family=FAMILY, dataWindow=window, kind=kind, tests=0, label=label, script='scripts/mining/expiry_week_forward.py', prereg=PREREG, claimSlug=FAMILY, ref=ref)
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged, nothing read: ' + r.stderr[-400:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def cutoff_date(now):
    """The last session the log may score: today only after 16:15 ET, so a daytime run never writes a half-built session."""
    return now.normalize() if now.hour * 60 + now.minute >= 16 * 60 + 15 else now.normalize() - pd.Timedelta(days=1)


def outcome_keys(log):
    g = log[log.status.isin(['SCORED', 'NO_TRIGGER'])]
    return set(zip(g.root, g.date, g.arm, g.status, g.pts_net.round(2).astype(str)))


def nightly():
    now = pd.Timestamp.now(tz='America/New_York').tz_localize(None)
    cut = cutoff_date(now)
    prev = pd.read_csv(LOG) if os.path.exists(LOG) else pd.DataFrame(columns=COLS)
    Ds = {r: DY.load(r) for r in ROOTS}
    last = {r: pd.Timestamp(Ds[r].f_all.trade_date.max()) for r in ROOTS}
    rows = []
    for r in ROOTS:
        hi = min(last[r], cut)
        rows += build_rows(r, Ds[r], calendar_keys(START, hi) if hi >= START else [])
    log = pd.DataFrame(rows, columns=COLS)
    added = outcome_keys(log) - outcome_keys(prev)
    lid = None
    if added:                                                              # the house forward pattern (statbook/outlook.py grade): one FORWARD look when outcomes are added
        hi_all = max(min(last[r], cut) for r in ROOTS)
        lid = log_look('FORWARD', f'forward {START.date()}..{hi_all.date()} NQ+ES RTH, expiry-week days only ({len(added)} new outcome rows)',
                       'Row 485 expiry-week package: nightly paper log (decides nothing until the formal read)', f'{FAMILY} through {hi_all.date()}')
    os.makedirs(OUT, exist_ok=True)
    log.to_csv(LOG, index=False)
    S = summarize(log, last, now.normalize()); S['look'] = lid; S['cutoff'] = cut.date().isoformat()
    json.dump(S, open(SUMMARY, 'w'), indent=1)
    write_adr_next(Ds, cut, now)
    for r, m in S['markets'].items():
        arms = ', '.join(f"{a} n {v['n']}" + (f" {v['meanPts']:+.1f} pts" if v['n'] else '') for a, v in m['arms'].items())
        print(f"{r}: last data {m['lastData']}{' STALE' if m['stale'] else ''}; {arms}; weeks {m['expiryWeeksCounted']}/{FORMAL_WEEKS}; statuses {m['statusCounts']}")
        if m['stale']:
            print(f'WARNING {r}: stat book cache is more than {STALE_DAYS} days behind; expiry-week days after {m["lastData"]} are not being logged')
    print('look', lid, '| wrote', LOG, 'and', SUMMARY)


def adr_next(f, cut):
    """The stat book's ADR20 for the session after the last completed one (= days.py rolling(20).mean().shift(1) on the front series, one row on)."""
    g = f[f.trade_date <= cut].sort_values('trade_date')
    fr = g.frange.tail(20)
    if len(fr) < 20 or not np.isfinite(fr).all():
        return None
    last = g.iloc[-1]
    return dict(basedOn=pd.Timestamp(last.trade_date).date().isoformat(), contract=str(last.contract), adr20=round(float(fr.mean()), 2))


def write_adr_next(Ds, cut, now):
    out = dict(built=now.strftime('%Y-%m-%d %H:%M'), note='Row 487: the stat book ADR20 for the next session (mean of the last 20 full-session ranges, front series). '
               'expiryWeekOrders.js refuses to trade if basedOn is not before today or is more than 4 calendar days old (GUARD_ADR_STALE).',
               markets={r: adr_next(Ds[r].f_all, cut) for r in ROOTS})
    tmp = ADR_NEXT + '.tmp'; json.dump(out, open(tmp, 'w'), indent=1); os.replace(tmp, ADR_NEXT)
    print('adr20 next:', {r: v for r, v in out['markets'].items()})


def check():
    """Parity on already-read years: this logger's prices vs deepseek_pack.day_table's half-hour columns (two paths, cv-020), and the calendar
    rule vs expiry_friday_profile.expiry_week (differs only on weeks whose Friday had no session)."""
    import expiry_friday_profile as EP
    lo, hi = '2024-01-01', '2025-05-16'
    lid = log_look('EXPLORE', f'{lo}..{hi} NQ+ES RTH (already read, looks 1346/1350/1352): loader parity, no new information',
                   "Row 485 code check: the forward logger's prices vs deepseek_pack.day_table half-hours on already-read years", f'{FAMILY} parity check {lo}..{hi}')
    print('look', lid if lid is not None else '(already logged under this ref)')
    for root in ROOTS:
        D = DY.load(root); f = CV.day_rows(root, lo, hi).set_index('date')
        rows = pd.DataFrame(build_rows(root, D, calendar_keys(lo, hi))); sc = rows[rows.status == 'SCORED'].copy()
        sc['g_adr'] = sc.pts_gross / sc.adr20; d = pd.to_datetime(sc.date)
        want = {'A': f[[f'hh{i:02d}_adr' for i in range(4)]].sum(axis=1), 'B': -f.open_to_close_adr, 'C1': -f.hh00_adr}
        worst = {}
        for arm, ref in want.items():
            m = sc.arm == arm
            diff = (sc.g_adr[m].to_numpy() - ref.reindex(d[m]).to_numpy())
            assert np.isfinite(diff).all(), (root, arm, 'a scored day missing from day_table')
            worst[arm] = float(np.abs(diff).max())
            assert worst[arm] < 5e-4, (root, arm, worst[arm])          # day_table rounds each half-hour to 4 decimals and adr20 to 2
        k1 = sc[sc.arm == 'K1A']; fd = f.reindex(pd.to_datetime(k1.date))
        assert (fd.hh00_adr.to_numpy() > 0).all() and np.abs(k1.g_adr.to_numpy() - fd[['hh01_adr', 'hh02_adr', 'hh03_adr']].sum(axis=1).to_numpy()).max() < 5e-4
        nk1 = int(((f.hh00_adr > 0) & f.index.isin(pd.to_datetime(rows[rows.arm == 'K1A'].date))).sum())
        assert nk1 == len(k1), (root, 'K1A fires', nk1, len(k1))        # day_table rounding could flip a hh00 of exactly 0: none expected
        on = sc[sc.arm == 'ONT']; mn = pd.read_parquet(os.path.join(REPO, 'scratch', 'statbook', f'min_{root}.parquet'), columns=['trade_date', 'et_min', 'contract', 'c'])
        mn['trade_date'] = pd.to_datetime(mn.trade_date); mn = mn[mn.trade_date.isin(pd.to_datetime(on.date)) & mn.et_min.isin([1080, 119])]
        px = mn.pivot_table(index=['trade_date', 'contract'], columns='et_min', values='c')
        ref = px.reindex(list(zip(pd.to_datetime(on.date), on.contract)))
        bad = int((np.abs(on.entry.to_numpy() - ref[1080].to_numpy()) > 1e-6).sum() + (np.abs(on.exit.to_numpy() - ref[119].to_numpy()) > 1e-6).sum())
        assert bad <= max(1, len(on) // 50), (root, 'ONT vs raw minute closes', bad, len(on))
        m2 = sc[sc.arm == 'C2']
        assert (m2.entry < sc[sc.arm == 'B'].set_index('date').entry.reindex(m2.date).to_numpy()).all()
        ew = set(f.index[EP.expiry_week(f.reset_index())].map(lambda x: x.date().isoformat()))
        mine = set(sc[sc.arm == 'A'].date)
        print(f"{root}: scored A {(sc.arm == 'A').sum()} B {(sc.arm == 'B').sum()} C1 {(sc.arm == 'C1').sum()} C2 {len(m2)} K1A {len(k1)} K1B {(sc.arm == 'K1B').sum()} ONT {len(on)} (raw-minute mismatches {bad}); worst |diff| ADR20 {worst};"
              f" calendar vs expiry_week: only-mine {sorted(mine - ew)} only-theirs {sorted(ew - mine)}; statuses {rows.status.value_counts().to_dict()}")
        assert not (ew - mine), 'the calendar rule missed an expiry-week day the history counted'
    print('CHECK OK')


class _FakeDays:
    pass


def selftest():
    k = calendar_keys('2026-12-14', '2026-12-25')
    assert [(d.date().isoformat(), a) for d, a, _ in k] == [('2026-12-14', 'A'), ('2026-12-14', 'K1A'), ('2026-12-14', 'K1A_S'),
                                                           ('2026-12-15', 'A'), ('2026-12-15', 'K1A'), ('2026-12-15', 'K1A_S'), ('2026-12-15', 'ONT'),
                                                           ('2026-12-16', 'A'), ('2026-12-16', 'K1A'), ('2026-12-16', 'K1A_S'), ('2026-12-17', 'A'), ('2026-12-17', 'K1A'), ('2026-12-17', 'K1A_S'),
                                                           ('2026-12-18', 'B'), ('2026-12-18', 'C1'), ('2026-12-18', 'C2'), ('2026-12-18', 'K1B'), ('2026-12-18', 'K1B_S')], k
    assert expiry_friday_of(pd.Timestamp('2027-01-11')) == pd.Timestamp('2027-01-15')
    assert expiry_friday_of(pd.Timestamp('2027-01-18')) is None                       # Friday the 22nd
    assert expiry_friday_of(pd.Timestamp('2027-02-15')) == pd.Timestamp('2027-02-19')  # Presidents' Day Monday: kept by the calendar, the bars say NO_SESSION
    up, down = np.linspace(100, 139, 390), np.linspace(100, 61, 390)
    assert legs_for('A', 99.0, up) == [(1, 99.0, up[119])]
    assert legs_for('B', 100.0, down) == [(-1, 100.0, down[-1])] and legs_for('C1', 100.0, down) == [(-1, 100.0, down[29])]
    assert legs_for('C2', 100.5, down) == [(-1, down[59], down[-1])] and legs_for('C2', 99.0, up) == []
    assert legs_for('K1A', 100.0, up) == [(1, up[29], up[119])] and legs_for('K1A', 100.0, down) == []
    assert legs_for('K1B', 100.0, down) == [(-1, down[29], down[-1])] and legs_for('K1B', 100.0, up) == []
    # Addendum B stopped legs: entry the 09:59 close, stop walked from the 10:00 bar on (a dip inside the entry bar itself does not count)
    Lu, Hd = up - 0.5, down + 0.5
    Lu2 = Lu.copy(); Lu2[29] = 0.0
    assert stopped_legs('K1A_S', 100.0, up, up + 0.5, Lu2, 500.0, 0.25) == [(1, up[29], up[119], False)]
    Lu3 = Lu.copy(); Lu3[60] = up[29] - 130.0
    assert stopped_legs('K1A_S', 100.0, up, up + 0.5, Lu3, 500.0, 0.25) == [(1, up[29], up[29] - 125.0, True)]
    Lu4 = Lu.copy(); Lu4[200] = 0.0                                                  # after the 11:29 exit bar: ignored
    assert stopped_legs('K1A_S', 100.0, up, up + 0.5, Lu4, 500.0, 0.25)[0][3] is False
    Hd2 = Hd.copy(); Hd2[300] = down[29] + 260.0
    assert stopped_legs('K1B_S', 100.0, down, Hd2, down - 0.5, 500.0, 0.50) == [(-1, down[29], down[29] + 250.0, True)]
    assert stopped_legs('K1B_S', 100.0, down, Hd, down - 0.5, 500.0, 0.50) == [(-1, down[29], down[-1], False)]
    assert stopped_legs('K1A_S', 100.0, down, Hd, down - 0.5, 500.0, 0.25) == [] and stopped_legs('K1B_S', 100.0, up, up + 0.5, Lu, 500.0, 0.5) == []
    sa = stop_adr(); assert sa == {('K1A_S', 'NQ'): 0.25, ('K1A_S', 'ES'): 0.5, ('K1B_S', 'NQ'): 0.5, ('K1B_S', 'ES'): 0.5}, sa
    on = np.linspace(200, 210, 930); on_gap = on.copy(); on_gap[0] = np.nan
    assert legs_for('ONT', 100.0, up, on) == [(1, on[0], on[479])] and legs_for('ONT', 100.0, up, on_gap) == [] and legs_for('ONT', 100.0, up) == []
    s1 = score('NQ', -1, 100.0, 90.0, 500.0); assert (s1['pts_net'], s1['usd_net'], s1['adr_net']) == (8.5, 17.0, 0.017), s1
    s2 = score('ES', +1, 100.0, 101.0, 95.0); assert (s2['pts_net'], s2['usd_net']) == (0.1, 0.5), s2
    D = _FakeDays(); D.T = 390
    D.s = pd.DataFrame({'trade_date': pd.to_datetime(['2026-12-14', '2026-12-15', '2026-12-18']), 'o': [100.0, 100.0, 100.5], 'adr20': [500.0] * 3, 'contract': ['NQH27'] * 3})
    D.C = np.vstack([up, down, down]); D.OC = np.vstack([on, on, on]); D.H = D.C + 0.5; D.L = D.C - 0.5
    D.f_all = pd.DataFrame({'trade_date': pd.to_datetime(['2026-12-14', '2026-12-15', '2026-12-16', '2026-12-18']), 'contract': ['NQH27'] * 4,
                            'nbar': [390, 390, 120, 390], 'on_n': [900] * 4, 'pd_nbar': [390.0] * 4})
    rows = pd.DataFrame(build_rows('NQ', D, calendar_keys('2026-12-14', '2026-12-18')), columns=COLS)
    st = dict(zip(rows.date + ' ' + rows.arm, rows.status))
    assert st == {'2026-12-14 A': 'SCORED', '2026-12-14 K1A': 'SCORED', '2026-12-14 K1A_S': 'SCORED', '2026-12-15 A': 'SCORED', '2026-12-15 K1A': 'NO_TRIGGER',
                  '2026-12-15 K1A_S': 'NO_TRIGGER', '2026-12-15 ONT': 'SCORED',
                  '2026-12-16 A': 'INCOMPLETE', '2026-12-16 K1A': 'INCOMPLETE', '2026-12-16 K1A_S': 'INCOMPLETE', '2026-12-17 A': 'NO_SESSION', '2026-12-17 K1A': 'NO_SESSION',
                  '2026-12-17 K1A_S': 'NO_SESSION', '2026-12-18 B': 'SCORED', '2026-12-18 C1': 'SCORED', '2026-12-18 C2': 'SCORED', '2026-12-18 K1B': 'SCORED',
                  '2026-12-18 K1B_S': 'SCORED'}, st
    ks = rows[(rows.arm == 'K1A_S') & (rows.status == 'SCORED')].iloc[0]; k1 = rows[(rows.arm == 'K1A') & (rows.date == '2026-12-14')].iloc[0]
    assert ks.note == 'stop 0.25 ADR20 not hit' and ks.pts_net == k1.pts_net
    ont = rows[rows.arm == 'ONT'].iloc[0]; assert abs(ont.pts_gross - (on[479] - on[0])) < 0.01 and ont.side == 'long'
    a14 = rows[(rows.date == '2026-12-14') & (rows.arm == 'A')].iloc[0]
    assert abs(a14.pts_net - (up[119] - 100.0 - 1.5)) < 0.01 and a14.side == 'long'
    D.C = np.vstack([up, down, up]); r2 = pd.DataFrame(build_rows('NQ', D, calendar_keys('2026-12-18', '2026-12-18')), columns=COLS)
    assert r2.set_index('arm').status.to_dict() == {'B': 'SCORED', 'C1': 'SCORED', 'C2': 'NO_TRIGGER', 'K1B': 'NO_TRIGGER', 'K1B_S': 'NO_TRIGGER'}
    f = pd.DataFrame({'trade_date': pd.bdate_range('2026-11-02', periods=25), 'frange': np.arange(25, dtype=float), 'contract': 'NQZ26'})
    an = adr_next(f, pd.Timestamp('2026-12-04')); assert an == dict(basedOn='2026-12-04', contract='NQZ26', adr20=14.5), an    # rows 5..24 -> mean 14.5
    assert adr_next(f, pd.Timestamp('2026-11-27'))['adr20'] == 9.5 and adr_next(f, pd.Timestamp('2026-11-26')) is None and adr_next(f.head(10), pd.Timestamp('2026-12-04')) is None
    S = summarize(rows.assign(root='NQ'), {'NQ': pd.Timestamp('2026-12-18')}, pd.Timestamp('2026-12-20'))
    nq = S['markets']['NQ']
    assert nq['arms']['A']['n'] == 2 and nq['expiryWeeksCounted'] == 1 and not nq['stale'] and not nq['formalReadDue'] and nq['arms']['A']['counted']
    assert S['markets']['ES']['stale'] and S['markets']['ES']['arms']['A']['read'] == 'nothing yet'
    assert cutoff_date(pd.Timestamp('2026-12-14 16:14')) == pd.Timestamp('2026-12-13') and cutoff_date(pd.Timestamp('2026-12-14 16:15')) == pd.Timestamp('2026-12-14')
    assert outcome_keys(rows) - outcome_keys(rows) == set() and len(outcome_keys(rows)) == 12
    print('selftest OK (calendar, legs, stopped legs, costs, statuses, summary, cutoff, adr next)')


if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else ''
    {'selftest': selftest, 'check': check, 'nightly': nightly}.get(mode, lambda: sys.exit('usage: expiry_week_forward.py selftest | check | nightly'))()
