"""Tape Lens: classify replayed bars (scripts/tape_state/replay_tape_state.py output) with the SAME rules as ACS_Source/TapeLens.cpp, so the Sierra study's
colors can be seen on past days. One rule set, written once here and mirrored line by line in the C++ (see RULES below).

Baselines (causal): a value is ranked against the same 30-minute time-of-day slot over the previous D=10 trading days plus today's earlier bars in that slot;
if that slot holds fewer than MIN_SLOT values it falls back to the previous LOOKBACK bars. Rank = midrank percentile (less + half of ties) / n * 100,
so a flat series (every 500-volume bar has the same volume) ranks 50, never 100.

RULES (per bar i, previous bar j = i-1; ticks of 0.25):
  move   = c_i - c_j ; amove = |move| ; TR = max(h_i, c_j) - min(l_i, c_j) ; eff = amove / max(TR, 1)
  act    = 1 / bar seconds on volume bars (seconds = t1 - t0 + 1), volume on time bars           -> ActPct
  dfrac  = (buy - sell) / vol                                                                    -> |dfrac| rank AggPct
  depth  = bidK + askK at bar end                                                                -> DepthPct
  BIG    = MovePct >= 80 and eff >= 0.5
    up:   consumed = buyW (bought inside the previous bar's K ask levels) ; pulled = max(0, askK_j - askW_now - buyW)
    down: consumed = sellW ; pulled = max(0, bidK_j - bidW_now - sellW)
    PULLED if pulled / (pulled + consumed) >= 0.5 else TOOK
  WALL   = not BIG, ActPct >= 70, AggPct >= 80, and price did not follow the aggressor (move * sign(dfrac) <= 0 or MovePct <= 40)
           dfrac > 0 -> BUYERS ABSORBED (sellers held) ; dfrac < 0 -> SELLERS ABSORBED (buyers held)
           refilled = defending side's net flow >= 0 (ask: askW_now + buyW - askK_j ; bid: bidW_now + sellW - bidK_j)
  QUIET  = ActPct <= 25 and DepthPct <= 25
  Refill mark (per side): traded at one price >= 3 x the most size ever shown there in the bar, and that traded size ranks >= 97 vs the lookback.
  A session's first bar (previous bar in another trade date) gets no state and does not join the baselines.
State codes: 1 TOOK UP, -1 TOOK DN, 2 PULLED UP, -2 PULLED DN, 3 BUYERS ABSORBED, -3 SELLERS ABSORBED, 4 QUIET THIN, 0 normal."""
import os, sys, json, datetime, bisect
from collections import defaultdict, deque
from zoneinfo import ZoneInfo
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
ET = ZoneInfo('America/New_York')
D_DAYS, MIN_SLOT, LOOKBACK = 10, 30, 300
P = dict(big_move=80, eff=0.5, pull_share=0.5, wall_act=70, wall_agg=80, wall_follow=40, quiet_act=25, quiet_depth=25, refill_x=3, refill_rank=97,
         pull_large_rank=80, pull_large_share=0.75, pull_med_rank=50)   # pull triangles (TapeLens.cpp inputs 18/21/20, 2026-12-10)
OUT = os.path.join(ROOT, 'scratch', 'tape_state')


def midrank(vals, v):
    if not vals: return None
    s = sorted(vals); lo = bisect.bisect_left(s, v); hi = bisect.bisect_right(s, v)
    return 100.0 * (lo + 0.5 * (hi - lo)) / len(s)


class Baseline:
    """Per-metric: values by (trade date, 30-min slot) plus a rolling tail; rank(v) uses the slot of the previous D days + today's earlier bars, else the tail."""
    def __init__(self):
        self.slot = defaultdict(list)        # slot -> list of (date, value)
        self.tail = deque(maxlen=LOOKBACK)
    def rank(self, date, slot, v, days):
        keep = set(days)
        vals = [x for d, x in self.slot[slot] if d in keep or d == date]
        if len(vals) >= MIN_SLOT: return midrank(vals, v)
        return midrank(list(self.tail), v) if len(self.tail) >= 30 else None
    def add(self, date, slot, v):
        self.slot[slot].append((date, v)); self.tail.append(v)


def et_of(us): return datetime.datetime.fromtimestamp(us / 1e6, ET)


def trade_date(us):
    t = et_of(us); return (t.date() + datetime.timedelta(days=1)).isoformat() if t.hour >= 18 else t.date().isoformat()


def classify(series, kind):
    """series: chronological bars (dicts) across days. Adds 'st', ranks and flags in place."""
    B = {m: Baseline() for m in ('act', 'amove', 'agg', 'depth', 'refA', 'refB')}
    pulls = deque(maxlen=LOOKBACK)   # contracts pulled on recent PULLED bars (same tail as TapeLens.cpp E->Pulls)
    days_seen = []
    for i, b in enumerate(series):
        td = trade_date(b['t0']); t = et_of(b['t0']); slot = t.hour * 2 + t.minute // 30
        if not days_seen or days_seen[-1] != td: days_seen.append(td)
        prior = days_seen[-D_DAYS - 1:-1]
        b['st'] = 0; b['td'] = td
        j = series[i - 1] if i > 0 else None
        # a session's first bar is not compared with the previous session's last bar (the daily halt clears the book; parity review item 4)
        if j is None or trade_date(j['t0']) != td: continue
        move = b['c'] - j['c']; amove = abs(move); tr = max(b['h'], j['c']) - min(b['l'], j['c']); eff = amove / max(tr, 1)
        act = (1e6 / (b['t1'] - b['t0'] + 1e6)) if kind == 'v500' else b['vol']
        dfrac = (b['buy'] - b['sell']) / b['vol'] if b['vol'] else 0.0
        r = {m: None for m in B}
        r['act'] = B['act'].rank(td, slot, act, prior); r['amove'] = B['amove'].rank(td, slot, amove, prior); r['agg'] = B['agg'].rank(td, slot, abs(dfrac), prior)
        has_book = b.get('bidK') is not None and j.get('bidK') is not None and b.get('askW_now') is not None
        depth = (b['bidK'] + b['askK']) if b.get('bidK') is not None else None
        if depth is not None: r['depth'] = B['depth'].rank(td, slot, depth, prior)
        b.update(move=move, eff=round(eff, 3), dfrac=round(dfrac, 3), ActPct=r['act'], MovePct=r['amove'], AggPct=r['agg'], DepthPct=r['depth'])
        if None not in (r['act'], r['amove'], r['agg']):
            big = r['amove'] >= P['big_move'] and eff >= P['eff']
            if big and has_book:
                if move > 0: cons = b['buyW']; pulled = max(0, j['askK'] - b['askW_now'] - b['buyW'])
                else: cons = b['sellW']; pulled = max(0, j['bidK'] - b['bidW_now'] - b['sellW'])
                share = pulled / (pulled + cons) if (pulled + cons) > 0 else 0.0
                b['pull_share'] = round(share, 3)
                b['st'] = (2 if share >= P['pull_share'] else 1) * (1 if move > 0 else -1)
                b['pulled_n'] = pulled
                if abs(b['st']) == 2:   # size tier against recent pulled bars (before this one), then this bar joins the tail
                    tier = 1
                    if len(pulls) >= 30:
                        rk = midrank(list(pulls), pulled)
                        tier = 3 if (rk >= P['pull_large_rank'] and share >= P['pull_large_share']) else 2 if rk >= P['pull_med_rank'] else 1
                    b['pull_tier'] = tier; pulls.append(pulled)
            elif not big and r['act'] >= P['wall_act'] and r['agg'] >= P['wall_agg'] and dfrac != 0 and (move * (1 if dfrac > 0 else -1) <= 0 or r['amove'] <= P['wall_follow']):
                b['st'] = 3 if dfrac > 0 else -3
                if has_book:
                    b['refilled'] = (b['askW_now'] + b['buyW'] - j['askK']) >= 0 if dfrac > 0 else (b['bidW_now'] + b['sellW'] - j['bidK']) >= 0
            elif r['depth'] is not None and r['act'] <= P['quiet_act'] and r['depth'] <= P['quiet_depth']:
                b['st'] = 4
        if has_book:
            b['flow'] = (b['bidW_now'] + b['sellW'] - j['bidK']) - (b['askW_now'] + b['buyW'] - j['askK'])   # + = bids added / asks pulled
        for side, key in (('A', 'refA'), ('B', 'refB')):
            ref = b.get(key)
            if ref:
                p, traded, shown = ref; rk = B[key].tail and midrank(list(B[key].tail), traded)
                if rk is not None and len(B[key].tail) >= 30 and traded >= P['refill_x'] * max(shown, 1) and rk >= P['refill_rank']:
                    b['mark' + side] = p
                B[key].tail.append(traded)
        B['act'].add(td, slot, act); B['amove'].add(td, slot, amove); B['agg'].add(td, slot, abs(dfrac))
        if depth is not None: B['depth'].add(td, slot, depth)
    return series


def load(dates, warm_dates):
    """Warm-up days: bars from ticks only (no book) so the time-of-day baselines exist from the first replayed day."""
    from replay_tape_state import build_bars
    import store
    out = {'v500': [], 'm5': []}
    for d in warm_dates:
        s = store.load_session(d)
        if s is None: continue
        bb = build_bars(s)
        for k in out:
            for b in bb[k]: b.pop('vap', None); b['warm'] = True; out[k].append(b)
    for d in dates:
        r = json.load(open(os.path.join(OUT, f'bars_{d}.json')))
        for k in out: out[k].extend(r[k])
    for k in out: out[k].sort(key=lambda b: b['t0'])
    return out


if __name__ == '__main__':
    # every replayed day (depth + ticks) builds the baselines; only days after D book days are SHOWN and scored, so every shown bar has a full
    # 10-day depth baseline like the chart would (parity review item 2). A trading day in the range without a replay file is an error (item 3).
    import store
    dates = sorted(f[5:15] for f in os.listdir(OUT) if f.startswith('bars_') and f.endswith('.json'))
    missing = [d for d in store.trading_days(dates[0], dates[-1]) if d not in dates]
    if missing: raise SystemExit(f'trading days without a replay: {missing}')
    shown = dates[D_DAYS:]
    data = load(dates, [])
    for k in data: classify(data[k], k)
    json.dump({'dates': shown, 'baseline_days': dates[:D_DAYS], 'P': P, **{k: [b for b in v if b['td'] in shown] for k, v in data.items()}},
              open(os.path.join(OUT, 'classified.json'), 'w'))
    for k in data:
        bars = [b for b in data[k] if b['td'] in shown]
        from collections import Counter
        c = Counter(b['st'] for b in bars); n = len(bars)
        print(k, n, {s: f'{c[s]} ({100*c[s]/n:.1f}%)' for s in sorted(c)})
