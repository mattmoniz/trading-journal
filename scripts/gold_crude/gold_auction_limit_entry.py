"""Gold's last five minutes before the 10:30 London auction, entered with a resting sell limit (register row 516, prereg docs/GOLD_AUCTION_LIMIT_ENTRY_PREREG_20261214.md; sections 2-4 are the spec).
Execution study on tick data, years 2019-01-01..2025-05-16 (row 513's confirm days; nothing later is ever read). Tick records (Sierra .scid): trade records o == 0, h = ask, l = bid, c = trade price.
Arms (one GC-equivalent, money per MGC = points x 10 - 1.60):
  M        sell at the bid of the last trade record at or before 10:25:00 London, buy back at the ask of the last record at or before 10:30:00
  L        sell limit = ask at 10:25:00; FILLED iff a trade record with c > limit (strictly) has time in (10:25:00, 10:28:00]; fill price = limit; exit = ask at 10:30:00; no fill = no trade
  L-control the L arm at 12:25 -> 12:30 London, same days
A quote at instant t = bid/ask of the last trade record at or before t, at most 60 s old and valid (0 < bid <= ask), else the day is dropped for that clock.
Bar (prereg section 4): mean x_L per fill > 0 (one-sided stationary-bootstrap p <= 0.10) AND beats the control's mean per fill (difference > 0, p <= 0.10) AND both chronological halves > 0 AND fill rate >= 20% of usable days.
Stages: selftest (synthetic ticks only), counts (availability per year, NO price, NO fill, NO outcome), run (the one real look; executed by the owner, refuses a second run).
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/gold_auction_limit_entry.py <selftest|counts|run>"""
import json, os, subprocess, sys
import numpy as np, pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
for p in ('gold_crude', 'quant', 'stat_model'):
    sys.path.insert(0, os.path.join(ROOT, 'scripts', p))
import gold_clock_times as G  # noqa: E402   load / adr20 / table (row 497's functions, hr-022)
import gold_clock_confirm as C  # noqa: E402   the confirm window (2019-01-01..2025-05-16) and its load()
import gold_auction_forward as F  # noqa: E402   london_utc, contract_at (row 514's helpers)
import gold_month_forward as GMF  # noqa: E402   SIERRA data directory
import ingest_scid as ISCID  # noqa: E402   open_records, detect_scale, EPOCH_SHIFT_US
import stage_ab  # noqa: E402
import validate as QV  # noqa: E402

FAMILY = CLAIM = 'gold_auction_limit_entry_20261214'
PREREG, SCRIPT = 'docs/GOLD_AUCTION_LIMIT_ENTRY_PREREG_20261214.md', 'scripts/gold_crude/gold_auction_limit_entry.py'
OUT = os.path.join(ROOT, 'scratch', 'gold_crude', 'auction_limit')
LAST_DAY, FIRST_DAY = pd.Timestamp('2025-05-16'), pd.Timestamp('2019-01-01')
TZ = 'Europe/London'
CLOCKS = {'auction': (10, 25), 'control': (12, 25)}      # the arm's ENTRY clock (London); the exit is 5 minutes later
FILL_S, EXIT_S, PRE_S, POST_S = 180, 300, 60, 360        # fill window to 10:28, exit 10:30, window read 10:24:00 .. 10:31:00 (seconds from entry)
STALE_S = 60
TICK, MULT, COMM = 0.1, 10.0, 1.60                       # GC tick; dollars per point per MGC; 2 x 0.80 round trip (Lucid)
MIN_FILL_RATE, ALPHA = 0.20, 0.10
US = 1_000_000
_CACHE = {}


# ------------------------------------------------------------------ tick reading
def contract_recs(contract):
    """(memmap of records, price scale) of one contract's .scid, opened once; None when the file is missing. Never loaded whole (hr-028)."""
    if contract not in _CACHE:
        path = os.path.join(GMF.SIERRA, f'{contract}.scid')
        recs = ISCID.open_records(path)[0] if os.path.exists(path) else None
        _CACHE[contract] = None if recs is None else (recs, ISCID.detect_scale(recs, 'GC'))
    return _CACHE[contract]


def read_window(contract, day, hh, mm):
    """Records of [entry - 60 s, entry + 360 s) London on `day` by binary search on the sorted time field (the same search as F.day_spread).
    Returns (tu Unix us, o, h, l, c, scale) or None. Refuses any day outside the confirm years."""
    assert FIRST_DAY <= pd.Timestamp(day) <= LAST_DAY, f'day {day} is outside 2019-01-01..2025-05-16: never read'
    cr = contract_recs(contract)
    if cr is None: return None
    recs, scale = cr; t0 = entry_us(day, hh, mm); lo, hi = t0 - PRE_S * US, t0 + POST_S * US

    def first(t):
        a, b = 0, len(recs)
        while a < b:
            m = (a + b) // 2
            if int(recs[m]['dt']) - ISCID.EPOCH_SHIFT_US < t: a = m + 1
            else: b = m
        return a
    r = np.asarray(recs[first(lo):first(hi)])
    return np.asarray(r['dt'], np.int64) - ISCID.EPOCH_SHIFT_US, r['o'], r['h'], r['l'], r['c'], scale


def entry_us(day, hh, mm):
    return int(F.london_utc(day, hh * 60 + mm).value // 1000)


# ------------------------------------------------------------------ the arms (pure functions on records)
def ticks(x, scale):
    """Prices to integer ticks (cv-142: compare on the tick grid, never on float32 prices)."""
    return np.rint(np.asarray(x, np.float64) / scale / TICK).astype(np.int64)


def quote_at(tu, o, h, l, scale, t):
    """(bid, ask) in ticks of the last trade record (o == 0, c-type) at or before t; None if there is none, it is older than 60 s, or its quote is invalid."""
    trade = np.flatnonzero(np.asarray(o) == 0.0)
    if not len(trade): return None
    k = np.searchsorted(tu[trade], t, side='right') - 1
    if k < 0: return None
    i = trade[k]
    if t - tu[i] > STALE_S * US: return None
    bid, ask = int(ticks(l[i], scale)), int(ticks(h[i], scale))
    return (bid, ask) if 0 < bid <= ask else None


def day_arms(tu, o, h, l, c, scale, t0):
    """All arms for one day and one clock, in POINTS (np.nan = not filled / not usable). ok = quotes valid at entry and exit.
    m: market sell at bid(t0), buy ask(t0+300).  l: limit = ask(t0), filled iff trade c > limit in (t0, t0+180s].  lt: touch version (c >= limit).  l1: limit one tick above the ask, strictly through."""
    nan = float('nan'); res = dict(ok=False, m=nan, l=nan, lt=nan, l1=nan)
    qe, qx = quote_at(tu, o, h, l, scale, t0), quote_at(tu, o, h, l, scale, t0 + EXIT_S * US)
    if qe is None or qx is None: return res
    res['ok'] = True; bid, ask = qe; exit_ask = qx[1]
    res['m'] = (bid - exit_ask) * TICK
    tr = (np.asarray(o) == 0.0) & (np.asarray(c) > 0) & (tu > t0) & (tu <= t0 + FILL_S * US); ct = ticks(np.asarray(c)[tr], scale)
    if (ct > ask).any(): res['l'] = (ask - exit_ask) * TICK
    if (ct >= ask).any(): res['lt'] = (ask - exit_ask) * TICK
    if (ct > ask + 1).any(): res['l1'] = (ask + 1 - exit_ask) * TICK
    return res


def usd(pts):
    return np.asarray(pts, float) * MULT - COMM


def real_arms(d, T, A, only_counts=False):
    """One row per usable-or-not day: contract, and the arms at both clocks (counts mode keeps only availability flags)."""
    rows = []
    for day in T.index:
        con = F.contract_at(d, day); r = dict(date=day, contract=con, adr=float(A.loc[day]))
        for nm, (hh, mm) in CLOCKS.items():
            w = None if con is None else read_window(con, day, hh, mm); r[nm + '_rec'] = bool(w is not None and (np.asarray(w[1]) == 0.0).any())
            a = day_arms(*w[:5], w[5], entry_us(day, hh, mm)) if w is not None else dict(ok=False, m=np.nan, l=np.nan, lt=np.nan, l1=np.nan)
            if only_counts: a = dict(ok=a['ok'])
            r.update({f'{nm}_{k}': v for k, v in a.items()})
        rows.append(r)
    return pd.DataFrame(rows).set_index('date')


# ------------------------------------------------------------------ statistics
def diff_boot_p(a, b, reps=2000, seed=0):
    """One-sided p for mean(a) - mean(b) > 0, two independent centred stationary bootstraps (validate.py's own block length and index helpers)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    if len(a) < 10 or len(b) < 10: return float('nan')
    rng = np.random.default_rng(seed); da = a[QV._stationary_idx(len(a), QV.optimal_block(a), reps, rng)].mean(axis=1) - a.mean()
    db = b[QV._stationary_idx(len(b), QV.optimal_block(b), reps, rng)].mean(axis=1) - b.mean(); obs = a.mean() - b.mean()
    return float((1 + np.sum(da - db >= obs)) / (reps + 1))


def boot_p(v):
    v = np.asarray(v, float); return QV.stationary_boot_p(v) if len(v) >= 10 else float('nan')


def per_fill(R, nm, col):
    """Dollars per fill of one arm on its usable days, indexed by date."""
    u = R[R[f'{nm}_ok']]; return pd.Series(usd(u[f'{nm}_{col}'].dropna().to_numpy()), index=u[f'{nm}_{col}'].dropna().index)


def measure(R):
    """Counted and described lines. R = real_arms() frame (or its synthetic twin)."""
    ua = R[R.auction_ok]; xL, xC = per_fill(R, 'auction', 'l'), per_fill(R, 'control', 'l'); res = dict(n_days=int(len(R)), n_usable=int(len(ua)), n_usable_control=int(R.control_ok.sum()))
    mid = ua.index[len(ua) // 2] if len(ua) else None
    res['L'] = dict(n_fills=int(len(xL)), fill_rate=float(len(xL) / len(ua)) if len(ua) else float('nan'), mean=float(xL.mean()) if len(xL) else float('nan'), p_one=boot_p(xL),
                    halves=[float(xL[xL.index < mid].mean()) if (xL.index < mid).any() else None, float(xL[xL.index >= mid].mean()) if (xL.index >= mid).any() else None], half_split=str(mid)[:10],
                    n_halves=[int((xL.index < mid).sum()), int((xL.index >= mid).sum())], ci90=[round(c, 3) for c in QV.block_ci(xL.to_numpy())] if len(xL) >= 10 else None)
    res['L_control'] = dict(n_fills=int(len(xC)), fill_rate=float(len(xC) / R.control_ok.sum()) if R.control_ok.sum() else float('nan'), mean=float(xC.mean()) if len(xC) else float('nan'))
    both = xL.index.intersection(xC.index); res['vs_control'] = dict(diff=float(xL.mean() - xC.mean()) if len(xL) and len(xC) else float('nan'), p_one=diff_boot_p(xL.to_numpy(), xC.to_numpy()),
                                                                     paired_both_filled=dict(n=int(len(both)), diff=float((xL[both] - xC[both]).mean()) if len(both) else None))
    d = {}   # described, never counted
    d['M'] = dict(n=int(len(ua)), mean_usd=float(usd(ua.auction_m).mean()) if len(ua) else None, p_one_short=boot_p(usd(ua.auction_m)) if len(ua) else None)
    d['M_control_mean_usd'] = float(usd(R[R.control_ok].control_m).mean()) if R.control_ok.sum() else None
    for key, lab in (('lt', 'L_touch'), ('l1', 'L_one_tick_above')):
        x = per_fill(R, 'auction', key); d[lab] = dict(n_fills=int(len(x)), fill_rate=float(len(x) / len(ua)) if len(ua) else None, mean=float(x.mean()) if len(x) else None)
    d['fill_rate_by_year'] = {int(y): dict(days=int(len(g)), fills=int(g.auction_l.notna().sum()), rate=round(float(g.auction_l.notna().mean()), 4)) for y, g in ua.groupby(ua.index.year)}
    d['usd_per_day'] = float(xL.sum() / len(ua)) if len(ua) else None
    if len(ua):
        q = ua.adr.quantile([1 / 3, 2 / 3]).to_numpy(); third = pd.Series(np.where(ua.adr <= q[0], 'low', np.where(ua.adr <= q[1], 'mid', 'high')), index=ua.index)
        d['x_L_by_adr_third'] = {k: dict(days=int((third == k).sum()), fills=int(len(xL[xL.index.isin(third[third == k].index)])), mean=(float(xL[xL.index.isin(third[third == k].index)].mean()) if xL.index.isin(third[third == k].index).any() else None)) for k in ('low', 'mid', 'high')}
    res['described'] = d; return res


def judge(res):
    """Prereg section 4, all four conditions required. Missing numbers fail."""
    L, vc = res['L'], res['vs_control']; fin = lambda v: v is not None and np.isfinite(v)
    c1 = bool(fin(L['mean']) and L['mean'] > 0 and fin(L['p_one']) and L['p_one'] <= ALPHA)
    c2 = bool(fin(vc['diff']) and vc['diff'] > 0 and fin(vc['p_one']) and vc['p_one'] <= ALPHA)
    c3 = bool(all(h is not None and np.isfinite(h) and h > 0 for h in L['halves']))
    c4 = bool(fin(L['fill_rate']) and L['fill_rate'] >= MIN_FILL_RATE)
    return dict(mean_pos_p=c1, beyond_control=c2, both_halves_pos=c3, fill_rate_ok=c4, passes=c1 and c2 and c3 and c4)


# ------------------------------------------------------------------ stages
def load_days():
    """Row 513's day set for the 10:30 London clock: C.load() sets the confirm window, G.table keeps the days with prices at every offset and an ADR20."""
    d = C.load(); A = G.adr20(d); T = G.table(d, A, TZ, 10, 30)
    assert T.index.min() >= FIRST_DAY and T.index.max() <= LAST_DAY, 'window guard: no day outside 2019-01-01..2025-05-16'
    return d, A, T


def counts():
    """Availability only: per year, days in the window, days with a contract, days with a trade record in the tick window, days with valid quotes at entry and exit (auction and control), contracts used.
    No price, no fill and no outcome is printed or stored."""
    d, A, T = load_days(); R = real_arms(d, T, A, only_counts=True); out = {}
    for y, g in R.groupby(R.index.year):
        out[int(y)] = dict(days_in_window=int(len(g)), days_with_contract=int(g.contract.notna().sum()), auction_days_with_trade_record=int(g.auction_rec.sum()), auction_days_quotes_valid_10_25_and_10_30=int(g.auction_ok.sum()),
                           control_days_with_trade_record=int(g.control_rec.sum()), control_days_quotes_valid_12_25_and_12_30=int(g.control_ok.sum()), contracts=sorted(g.contract.dropna().unique().tolist()))
    out['total'] = dict(days_in_window=int(len(R)), days_with_contract=int(R.contract.notna().sum()), auction_usable=int(R.auction_ok.sum()), control_usable=int(R.control_ok.sum()), first=str(R.index.min().date()), last=str(R.index.max().date()))
    os.makedirs(OUT, exist_ok=True); json.dump(out, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(out, indent=1))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run: the confirm years are spent once for this question'
    sp = stage_ab.spec('GC')
    assert FIRST_DAY == pd.Timestamp('2019-01-01') and LAST_DAY == pd.Timestamp('2025-05-16') and (FILL_S, EXIT_S, STALE_S) == (180, 300, 60) and CLOCKS == {'auction': (10, 25), 'control': (12, 25)}, 'window constants changed: nothing logged, nothing read'
    assert MULT == 10.0 and abs(COMM - 1.60) < 1e-9 and sp['usd'] == 10.0 and abs(2 * sp['fee_side'] - 1.60) < 1e-9 and abs(TICK - sp['tick']) < 1e-12, 'cost constants changed: nothing logged, nothing read'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='2019-01-01..2025-05-16 GC ticks 10:24-10:31 and 12:24-12:31 London (row 513 confirm days); nothing later', kind='EXPLORE', tests=1, script=SCRIPT, prereg=PREREG,
                            claimSlug=CLAIM, ref='gold auction limit entry 20261214', label='Row 516: gold short into the 10:30 London auction entered by a sell limit at the 10:25 ask (filled only on a strictly higher trade by 10:28), exit at the 10:30 ask, vs market entry and a 12:25-12:30 control'))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]
        lid = json.loads(r.stdout.strip().splitlines()[-1])['id']; assert lid is not None, 'look not logged (the ref exists already): nothing read'; open(mk, 'w').write(str(lid))
    d, A, T = load_days(); R = real_arms(d, T, A); assert R.index.max() <= LAST_DAY
    res = dict(look=int(open(mk).read().strip()), **measure(R))
    json.dump(res, open(rp, 'w'), indent=1, default=str)   # saved BEFORE judging: from here the years are spent
    res['verdict'] = judge(res); json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))
    v = res['verdict']; print(f"VERDICT: passes={v['passes']} mean_pos_p={v['mean_pos_p']} beyond_control={v['beyond_control']} both_halves_pos={v['both_halves_pos']} fill_rate_ok={v['fill_rate_ok']}")
    print('READING: ' + ('MEETS THE BAR (row 514 gains a resting-order entry; held-back look worth spending; still no orders without the user)' if v['passes'] else 'FAILS (row 514 stays a paper lead; resting-order lever recorded as tried)'))


# ------------------------------------------------------------------ synthetic world for the self-test
T0 = 1_700_000_000 * US            # an arbitrary entry instant (Unix us); the arm functions only use differences to it


def rec(s, bid, ask, c, o=0.0):
    """One record at s seconds from entry; prices in points on a scale-1.0 file."""
    return (T0 + int(round(s * US)), o, ask, bid, c)


def arrs(rs):
    rs = sorted(rs, key=lambda r: r[0]); a = list(zip(*rs)); return np.array(a[0], np.int64), np.array(a[1], 'f4'), np.array(a[2], 'f4'), np.array(a[3], 'f4'), np.array(a[4], 'f4')


def arms(rs):
    return day_arms(*arrs(rs), 1.0, T0)


def gen_day(rng, fall=0, noise=0.0, rise=0, nudge=False):
    """Trades every 5 s from -90 s to +330 s: bid = mid, ask = mid + 3 ticks, each trade at bid or ask. mid falls `fall` ticks linearly over the 5 minutes, plus a random walk of `noise` ticks per step; rise = ticks of
    an up move over the first 60 s that then holds (the adverse-selection world); nudge = one trade 1 tick above the entry ask at +20 s (a fill in an otherwise falling market)."""
    rs, walk, base = [], 0.0, 40000
    for s in range(-90, 331, 5):
        prog = min(max(s / 300.0, 0.0), 1.0); walk += rng.normal(0, noise) if s > 0 else 0.0
        mid = base + walk - fall * prog + rise * min(max(s / 60.0, 0.0), 1.0); bid = round(mid) * TICK; ask = (round(mid) + 3) * TICK
        rs.append(rec(s, bid, ask, ask if rng.random() < 0.5 else bid))
    if nudge: rs.append(rec(20, 4000.0, 4000.3, 4000.4))
    return rs


def synth_frame(n, a_kw, c_kw, seed=0, only_first_half_fall=False):
    """n business days from 2019-01-02: per day the auction clock built from a_kw (a callable i -> kwargs) and the control clock from c_kw, same random stream shape."""
    days = pd.bdate_range('2019-01-02', periods=n); rows = []
    for i, dy in enumerate(days):
        r = dict(date=dy, contract='GCX', adr=15.0)
        for nm, kw in (('auction', a_kw), ('control', c_kw)):
            rng = np.random.default_rng(seed * 100003 + i); a = arms(gen_day(rng, **kw(i, n))); r.update({f'{nm}_{k}': v for k, v in a.items()})
        rows.append(r)
    return pd.DataFrame(rows).set_index('date')


def selftest():
    import tempfile
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    base = [rec(-5, 100.0, 100.3, 100.3), rec(290, 99.5, 99.8, 99.7)]   # entry quote bid 100.0 / ask 100.3 (limit 1003 ticks), exit ask 99.8 (998 ticks)
    a = arms(base + [rec(20, 100.1, 100.4, 100.4)])
    chk('fill only on a trade strictly above the limit: a trade at ask + 1 tick fills at the limit, x_L = 100.3 - 99.8 = 0.5 pts; M = bid 100.0 - exit ask 99.8 = 0.2 pts',
        a['ok'] and abs(a['l'] - 0.5) < 1e-9 and abs(a['m'] - 0.2) < 1e-9)
    b = arms(base + [rec(20, 100.0, 100.3, 100.3)])
    chk('touch only (trade AT the limit): no fill in the counted arm, but the touch version fills (same 0.5 pts)', np.isnan(b['l']) and abs(b['lt'] - 0.5) < 1e-9 and np.isnan(arms(base)['lt']))
    chk('a through-trade after 10:28:00 (+181 s) does not fill; one at exactly 10:28:00 (+180 s) does', np.isnan(arms(base + [rec(181, 100.1, 100.4, 100.4)])['l']) and abs(arms(base + [rec(180, 100.1, 100.4, 100.4)])['l'] - 0.5) < 1e-9)
    chk('a through-trade stamped exactly at 10:25:00 does not fill (window is open at the left); the quote at 10:25:00 is that record\'s own bid/ask', np.isnan(arms(base[1:] + [rec(0, 100.0, 100.3, 100.5)])['l']) and arms(base[1:] + [rec(0, 100.0, 100.3, 100.5)])['ok'])
    chk('exit quote = last record at or before 10:30:00: a record AT +300 s counts (ask 99.5, x_L 0.8), one at +301 s does not',
        abs(arms(base + [rec(20, 100.1, 100.4, 100.4), rec(300, 99.4, 99.5, 99.5)])['l'] - 0.8) < 1e-9 and abs(arms(base + [rec(20, 100.1, 100.4, 100.4), rec(301, 99.0, 99.1, 99.1)])['l'] - 0.5) < 1e-9)
    chk('stale quote: an entry quote 61 s old drops the day, 60 s old is kept; an exit quote 65 s old drops the day',
        not arms([rec(-61, 100.0, 100.3, 100.3), rec(290, 99.5, 99.8, 99.7)])['ok'] and arms([rec(-60, 100.0, 100.3, 100.3), rec(290, 99.5, 99.8, 99.7)])['ok'] and not arms([rec(-5, 100.0, 100.3, 100.3), rec(235, 99.5, 99.8, 99.7)])['ok'])
    chk('invalid quote (bid above ask) or no trade record at all drops the day; a non-trade record (o != 0) is ignored for the quote and for fills', not arms([rec(-5, 100.4, 100.3, 100.3), rec(290, 99.5, 99.8, 99.7)])['ok'] and not arms([rec(-5, 100.0, 100.3, 100.3, o=1.0), rec(290, 99.5, 99.8, 99.7)])['ok']
        and np.isnan(arms(base + [rec(20, 100.1, 100.5, 100.5, o=1.0)])['l']))
    chk('money: 0.5 points = 5.00 - 1.60 = 3.40 per MGC; -0.5 points = -6.60', abs(usd(0.5) - 3.40) < 1e-9 and abs(usd(-0.5) + 6.60) < 1e-9 and MULT == 10.0 and abs(COMM - 1.60) < 1e-9)
    c1 = arms(base + [rec(20, 100.1, 100.4, 100.4)]); c2 = arms(base + [rec(20, 100.2, 100.5, 100.5)])
    chk('limit one tick above the ask needs a trade above THAT: ask + 1 tick (100.4) does not fill it, ask + 2 ticks (100.5) fills at 100.4 (x = 0.6 pts)', np.isnan(c1['l1']) and abs(c2['l1'] - 0.6) < 1e-9 and abs(c2['l'] - 0.5) < 1e-9)
    chk('ticks: float32 prices land on the right tick (4000.1 -> 40001; scale-100 file 400010 -> 40001; 0.1 steps never collapse)', int(ticks(np.float32(4000.1), 1.0)) == 40001 and int(ticks(np.float32(400010.0), 100.0)) == 40001 and list(ticks(np.float32([4000.0, 4000.1, 4000.2, 4000.3]), 1.0)) == [40000, 40001, 40002, 40003])
    # planted worlds, 240 days each
    N = 240; flat = lambda i, n: dict(fall=0, noise=2.0)
    P = synth_frame(N, lambda i, n: dict(fall=40, noise=2.0), flat, seed=1); rp = measure(P); jp = judge(rp)
    chk(f'planted fall into 10:30 on every day (4 pts, control flat): passes all four conditions (fill rate {rp["L"]["fill_rate"]:.2f}, {rp["L"]["n_fills"]} fills)', jp['passes'] and rp['L']['fill_rate'] >= 0.20 and rp['L']['mean'] > 0 and rp['vs_control']['diff'] > 0)
    chk('planted fall: M (market entry) is also positive here, and the control L arm is negative (adverse selection with no fall)', rp['described']['M']['mean_usd'] > 0 and rp['L_control']['mean'] < 0)
    Ad = synth_frame(N, lambda i, n: dict(rise=30) if i % 2 == 0 else dict(), lambda i, n: dict(), seed=2); ra = measure(Ad); ja = judge(ra)
    chk(f'planted adverse selection (fills only on days that then rise): x_L negative ({ra["L"]["mean"]:.1f} $/fill, fill rate {ra["L"]["fill_rate"]:.2f}) and fails', ra['L']['mean'] < 0 and ra['L']['fill_rate'] > 0.3 and not ja['mean_pos_p'] and not ja['passes'])
    S = synth_frame(N, lambda i, n: dict(fall=40, noise=2.0), lambda i, n: dict(fall=40, noise=2.0), seed=3); rs = measure(S); js = judge(rs)
    chk(f'same planted fall at the control clock: the auction L arm is positive but NOT beyond the control (diff {rs["vs_control"]["diff"]:.2f}, p {rs["vs_control"]["p_one"]:.2f}), so it fails',
        js['mean_pos_p'] and not js['beyond_control'] and not js['passes'])
    Lw = synth_frame(N, lambda i, n: dict(fall=40, noise=0.0, nudge=(i % 10 == 0)), flat, seed=4); rl = measure(Lw); jl = judge(rl)
    chk(f'fill rate under 20% ({rl["L"]["fill_rate"]:.2f}) fails even with positive x_L beyond the control', rl['L']['fill_rate'] < 0.20 and jl['mean_pos_p'] and jl['beyond_control'] and not jl['fill_rate_ok'] and not jl['passes'])
    H = synth_frame(N, lambda i, n: dict(fall=40 if i < n // 2 else 0, noise=2.0), flat, seed=5); rh = measure(H); jh = judge(rh)
    chk('effect in the first half only: pooled mean positive, second half negative, halves rule fails', rh['L']['halves'][0] > 0 and rh['L']['halves'][1] < 0 and not jh['both_halves_pos'] and not jh['passes'])
    Z = synth_frame(N, flat, flat, seed=6); rz = measure(Z); jz = judge(rz)
    chk('nothing planted: fails (adverse selection, no step)', not jz['passes'] and rz['L']['mean'] < 0)
    # real reader on a tiny scratch .scid: window slicing, binary search, scale, window guard
    with tempfile.TemporaryDirectory(dir=os.path.join(ROOT, 'scratch', 'gold_crude')) as td:
        day = pd.Timestamp('2019-03-05'); t0 = entry_us(day, 10, 25); rows = []
        for k in range(0, 4000):       # one record every 30 s from 08:00 London, an up-tick through the limit at +45 s
            t = entry_us(day, 8, 0) + k * 30 * US; px = 130000 + 0  # raw = price x 100 (scale 100): 1300.00
            rows.append((t + ISCID.EPOCH_SHIFT_US, 0.0, px + 30, px, px + 30 if t != t0 + 60 * US else px + 40, 1, 1, 0, 1))
        rr = np.array(rows, dtype=ISCID.REC_DTYPE); hdr = bytearray(56); hdr[:4] = b'SCID'; hdr[4:8] = (56).to_bytes(4, 'little')
        open(os.path.join(td, 'GCX19.scid'), 'wb').write(bytes(hdr) + rr.tobytes())
        keep = GMF.SIERRA, dict(_CACHE); GMF.SIERRA = td; _CACHE.clear()
        try:
            w = read_window('GCX19', day, 10, 25); tu = w[0]; day_a = day_arms(*w[:5], w[5], t0)
            chk('real reader: only 10:24:00-10:31:00 London records are returned (window edges exact), scale 100 detected, tick-exact prices, the +60 s up-trade fills (x_L = 0)',
                tu.min() >= t0 - 60 * US and tu.max() < t0 + 360 * US and len(tu) == 14 and w[5] == 100.0 and day_a['ok'] and abs(day_a['l']) < 1e-9 and abs(day_a['m'] - (-0.3)) < 1e-9)
            raised = []
            for bad in ('2025-05-17', '2018-12-31', '2026-12-14'):
                try: read_window('GCX19', pd.Timestamp(bad), 10, 25); raised.append(False)
                except AssertionError: raised.append(True)
            chk('no day outside 2019-01-01..2025-05-16 is ever read (2025-05-17, 2018-12-31, 2026-12-14 refused before the file is touched)', all(raised) and read_window('GCQ99', day, 10, 25) is None)
        finally:
            GMF.SIERRA = keep[0]; _CACHE.clear(); _CACHE.update(keep[1])
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
