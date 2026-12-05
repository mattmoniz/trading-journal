"""Core causal simulation engine for J110 (Flip-on-Opposite-Fire & Stale-Trade Exit).

Reuses tournament.simulate_book, switch_day_replay.causal_scaled_floor,
simulate_fires.simulate_fire_by_model, and fills.live_band (hr-022).
Zero hand-rolled fill models; strictly causal 1-min MTM (ts <= floor(t) - 1 min, cv-118)
and next-bar-open market exits (ts >= floor(t) + 1 min, cv-030).
"""
import datetime as dt
import heapq
import math
import os
import sys
from collections import defaultdict
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_ROOT = '/home/mmoniz/trading-journal'
DATA_ROOT = ROOT if os.path.exists(os.path.join(ROOT, 'scratch', 'fire_sim', 'fires.parquet')) else MAIN_ROOT

for _p in (HERE, os.path.join(ROOT, 'scripts', 'msm')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import store  # noqa: E402
if not os.path.exists(store.TICKS) and os.path.exists(os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')):
    store.TICKS = os.path.join(DATA_ROOT, 'scratch', 'msm', 'ticks')

from fills import DOLLARS_PER_POINT, live_band  # noqa: E402
from simulate_fires import _ts_to_session_sec, simulate_fire_by_model, entry_bounds_for_row  # noqa: E402
import switch_day_replay as SD  # noqa: E402
import tournament as T  # noqa: E402

ET = ZoneInfo('America/New_York')
NS_PER_MIN = 60_000_000_000
STALE_MIN_UNIT_FLOOR_BASE = 10
STALE_MIN_UNIT_FLOOR_CAP = 20
STALE_K_SCALE = 0.75
STALE_WINDOW_DAYS = 60


def ts_ns_to_session_sec(t_ns, open_us):
    """Convert naive ET int64 nanosecond timestamp to elapsed seconds since 18:00 ET open."""
    d_naive = pd.Timestamp(int(t_ns), unit='ns').to_pydatetime()
    d_et = d_naive.replace(tzinfo=ET)
    return (d_et.timestamp() * 1_000_000.0 - float(open_us)) / 1e6


def sec_to_et_ns(open_us, sec):
    """Convert elapsed session seconds since open_us back to naive ET int64 nanoseconds."""
    utc_s = float(open_us) / 1e6 + float(sec)
    d_et = dt.datetime.fromtimestamp(utc_s, tz=ET).replace(tzinfo=None)
    return int(pd.Timestamp(d_et).value)


def floor_min_ns(t_ns):
    """Truncate int64 nanosecond timestamp down to minute start."""
    return (int(t_ns) // NS_PER_MIN) * NS_PER_MIN


def next_bar_open_ns(t_ns):
    """Next 1-minute bar open strictly after floor_min(t_ns) (cv-030)."""
    return floor_min_ns(t_ns) + NS_PER_MIN


def build_bar_index(bars_df):
    """Build sorted int64 ns index over 1-min NQ bars (open, close)."""
    if bars_df is None or len(bars_df) == 0:
        return {'ts_ns': np.zeros(0, dtype=np.int64), 'open': np.zeros(0, dtype=float), 'close': np.zeros(0, dtype=float)}
    b = bars_df.sort_values('ts', kind='mergesort').reset_index(drop=True)
    ts_ns = pd.to_datetime(b['ts']).values.astype('datetime64[ns]').astype(np.int64)
    return {
        'ts_ns': ts_ns,
        'open': b['open'].values.astype(float) if 'open' in b.columns else b['close'].values.astype(float),
        'close': b['close'].values.astype(float),
    }


def causal_bar_close(bar_idx, t_ns):
    """Strictly causal 1-min close: latest bar with bar.ts <= floor(t) - 1 min (cv-118)."""
    ts_arr = bar_idx['ts_ns']
    if len(ts_arr) == 0:
        return None
    cutoff = floor_min_ns(t_ns) - NS_PER_MIN
    pos = int(np.searchsorted(ts_arr, cutoff, side='right')) - 1
    if pos < 0:
        return None
    px = float(bar_idx['close'][pos])
    return px if math.isfinite(px) else None


def causal_mtm_dollars(bar_idx, t_ns, entry_px, dir_sign):
    """Open trade MTM ($) at t_ns using ONLY bars with bar.ts <= floor(t) - 1 min."""
    if not (math.isfinite(entry_px) and math.isfinite(dir_sign)):
        return None
    px = causal_bar_close(bar_idx, t_ns)
    if px is None:
        return None
    return float(dir_sign * (px - entry_px) * DOLLARS_PER_POINT)


def compute_causal_stale_x_by_day(
    df,
    all_days,
    quantiles=(0.50, 0.75, 0.90),
    window_days=STALE_WINDOW_DAYS,
):
    """Causal unit_dir hold-time quantile X (minutes) from filled trades closed strictly < dec_t(d, sess).

    Minimum unit sample scales to each unit's fire rate via SD.causal_scaled_floor (hr-072),
    with causal fallback to (style_group, sess) then (sess).
    """
    out = {}
    if len(df) == 0:
        return out

    filled_m = df['filled_LIVE'].fillna(False).astype(bool).values
    work = df[filled_m].copy()
    if len(work) == 0:
        return out

    work['_hold_min'] = np.maximum(
        0.0,
        (pd.to_numeric(work['t_exit_LIVE'], errors='coerce') - pd.to_numeric(work['t_entry_LIVE'], errors='coerce')).fillna(0.0).values / 60.0,
    )
    work['_exit_ns'] = pd.to_datetime(work['exit_abs']).values.astype('datetime64[ns]').astype(np.int64)
    work['_sg'] = work['style_group'].astype(str) if 'style_group' in work.columns else 'ALL'
    work['_grp_key'] = work['_sg'] + '|' + work['sess'].astype(str)

    # Pre-index fallback pools sorted by _exit_ns
    grp_ex, grp_hm = {}, {}
    for gk, gg in work.groupby('_grp_key', sort=False):
        gs = gg.sort_values('_exit_ns')
        grp_ex[gk] = gs['_exit_ns'].values
        grp_hm[gk] = gs['_hold_min'].values

    sess_ex, sess_hm = {}, {}
    for sk, sg in work.groupby('sess', sort=False):
        ss = sg.sort_values('_exit_ns')
        sess_ex[str(sk)] = ss['_exit_ns'].values
        sess_hm[str(sk)] = ss['_hold_min'].values

    for udir, ug in work.groupby('unit_dir', sort=False):
        sess = str(ug['sess'].iloc[0])
        gk = str(ug['_grp_key'].iloc[0])
        active_days = sorted(ug['eff_session_date'].astype(str).unique())
        day_groups = {}
        for d, dg in ug.groupby(ug['eff_session_date'].astype(str), sort=True):
            day_groups[d] = (dg['_exit_ns'].values, dg['_hold_min'].values)

        target_days = sorted(set(active_days) | set(all_days))
        for d in target_days:
            dec_t_ns = int(SD.decision_time_for_session(d, sess).to_datetime64().astype('datetime64[ns]').astype(np.int64))
            prior_days = []
            for d_prev in active_days:
                if d_prev >= d:
                    break
                ex_arr, hm_arr = day_groups[d_prev]
                m = ex_arr < dec_t_ns
                if m.any():
                    prior_days.append((d_prev, int(m.sum()), hm_arr[m]))

            tail_days = prior_days[-window_days:]
            hist_counts = [x[1] for x in tail_days]
            unit_floor = int(SD.causal_scaled_floor(
                hist_counts,
                STALE_MIN_UNIT_FLOOR_BASE,
                k_scale=STALE_K_SCALE,
                cap_val=STALE_MIN_UNIT_FLOOR_CAP,
            ))
            hm_cat = np.concatenate([x[2] for x in tail_days]) if tail_days else np.zeros(0, dtype=float)

            src = None
            sample = None
            if len(hm_cat) >= unit_floor:
                sample = hm_cat
                src = 'unit'
            else:
                g_ex = grp_ex.get(gk)
                g_idx = int(np.searchsorted(g_ex, dec_t_ns, side='left')) if g_ex is not None else 0
                if g_idx >= STALE_MIN_UNIT_FLOOR_BASE:
                    sample = grp_hm[gk][:g_idx]
                    src = 'style_sess'
                else:
                    s_ex = sess_ex.get(sess)
                    s_idx = int(np.searchsorted(s_ex, dec_t_ns, side='left')) if s_ex is not None else 0
                    if s_idx >= 5:
                        sample = sess_hm[sess][:s_idx]
                        src = 'sess'

            for q in quantiles:
                val = float(np.quantile(sample, float(q))) if sample is not None and len(sample) > 0 else None
                out[(str(udir), str(d), float(q))] = (val, src, int(len(hm_cat)), unit_floor)
    return out


class TickSessionCache:
    """Session-scoped tick loader and per-(fire_id, exit_bar_s) re-simulation cache (hr-028)."""

    def __init__(self, loader_fn=None):
        self.loader_fn = loader_fn
        self.current_date = None
        self.current_sess = None
        self.resim_cache = {}

    def get_session(self, session_date):
        d = str(session_date)
        if self.current_date == d:
            return self.current_sess
        self.current_date = d
        if self.loader_fn is not None:
            self.current_sess = self.loader_fn(d)
        else:
            s = store.load_session(d, 'NQ')
            if s is None or len(s) == 0:
                self.current_sess = None
            else:
                from fire_sim import session_close_sec
                self.current_sess = {
                    'sec': s['sec'].values,
                    'px': s['price'].values,
                    'size': s['size'].values,
                    'open_us': store.session_open_utc_us(d),
                    'sess_close_s': float(session_close_sec(d)),
                }
        return self.current_sess

    def resim_exit(self, rec, exit_bar_ns):
        """Re-simulate fire rec with t_close clamped to exit_bar_ns via simulate_fire_by_model.

        Returns (new_y, new_et_exit_ns, new_book_exit_ns, new_outcome, modified).
        """
        orig_y = rec['orig_y']
        orig_et_exit_ns = rec['et_exit_ns']
        orig_book_exit_ns = rec['orig_book_exit_ns']
        orig_outcome = rec['orig_outcome']

        if not rec['filled'] or not math.isfinite(rec['t_entry_s']) or not math.isfinite(rec['t_exit_s']):
            return orig_y, orig_et_exit_ns, orig_book_exit_ns, orig_outcome, False

        open_us = store.session_open_utc_us(rec['session_date'])
        exit_bar_s = ts_ns_to_session_sec(exit_bar_ns, open_us)
        if exit_bar_s >= rec['t_exit_s'] or exit_bar_s >= rec['t_close_orig']:
            return orig_y, orig_et_exit_ns, orig_book_exit_ns, orig_outcome, False

        ckey = (rec['id'], round(exit_bar_s, 3))
        if ckey in self.resim_cache:
            return self.resim_cache[ckey]

        tsess = self.get_session(rec['session_date'])
        if tsess is None:
            return orig_y, orig_et_exit_ns, orig_book_exit_ns, orig_outcome, False

        res = simulate_fire_by_model(
            tsess['sec'],
            tsess['px'],
            tsess['size'],
            rec['t_dec_s'],
            min(rec['t_close_orig'], exit_bar_s),
            rec['side'],
            rec['entry_lo'],
            rec['entry_hi'],
            rec['stop_level'],
            rec['t1_level'],
            live_band(rec['delay_s']),
            rec['exit_model'],
            rth=rec['is_rth'],
        )
        if not res['filled']:
            out = (orig_y, orig_et_exit_ns, orig_book_exit_ns, orig_outcome, False)
        else:
            t_ex_s = float(res['t_exit'])
            et_ex_ns = sec_to_et_ns(open_us, t_ex_s)
            out = (float(res['dollars']), et_ex_ns, et_ex_ns, str(res['outcome']), True)
        self.resim_cache[ckey] = out
        return out


def prepare_fire_records(df, tick_cache):
    """Pre-extract fast per-fire simulation records aligned to session ticks & ET timestamps."""
    n = len(df)
    records = [None] * n
    for idx, r in enumerate(df.itertuples()):
        d = str(r.session_date)
        tsess = tick_cache.get_session(d)
        if tsess is not None:
            open_us = tsess['open_us']
            sess_close_s = tsess['sess_close_s']
        else:
            open_us = store.session_open_utc_us(d)
            sess_close_s = float((store.session_close_utc_us(d) - open_us) / 1e6)

        rth = str(r.session) == 'RTH'
        t_dec_s = _ts_to_session_sec(r.fired_at, open_us)
        t_exp_s = _ts_to_session_sec(r.expires_at, open_us) if pd.notna(r.expires_at) else sess_close_s
        t_close_orig = min(t_exp_s, float(store.RTH_CLOSE_S)) if rth else min(t_exp_s, float(sess_close_s))

        filled = bool(r.filled_LIVE) if pd.notna(r.filled_LIVE) else False
        t_ent_s = float(r.t_entry_LIVE) if (filled and pd.notna(r.t_entry_LIVE)) else float('nan')
        t_ex_s = float(r.t_exit_LIVE) if (filled and pd.notna(r.t_exit_LIVE)) else float('nan')
        fired_ns = int(pd.Timestamp(r.fired_ts).value)
        orig_book_exit_ns = int(pd.Timestamp(r.exit_abs).value)
        et_entry_ns = sec_to_et_ns(open_us, t_ent_s) if (filled and math.isfinite(t_ent_s)) else fired_ns
        et_exit_ns = sec_to_et_ns(open_us, t_ex_s) if (filled and math.isfinite(t_ex_s)) else fired_ns

        e_lo, e_hi = entry_bounds_for_row(r)   # MARKET-entry fires get an open zone (2026-11-26 sim-fidelity fix; was ODTE_ORB_ only)

        side = 1 if int(r.is_long) == 1 else -1
        st_str = str(r.setup_type)
        records[idx] = {
            'idx': idx,
            'id': int(r.id),
            'eff_d': str(r.eff_session_date),
            'session_date': d,
            'sess': str(r.sess),
            'is_rth': rth,
            'setup_type': st_str,
            'switching_family': str(r.switching_family),
            'unit_dir': str(r.unit_dir),
            'dir_sign': float(side),
            'side': side,
            'fired_ns': fired_ns,
            'orig_book_exit_ns': orig_book_exit_ns,
            'et_entry_ns': et_entry_ns,
            'et_exit_ns': et_exit_ns,
            't_dec_s': t_dec_s,
            't_close_orig': t_close_orig,
            't_entry_s': t_ent_s,
            't_exit_s': t_ex_s,
            'filled': filled,
            'entry_px': float(r.entry_LIVE) if (filled and pd.notna(r.entry_LIVE)) else float('nan'),
            'entry_lo': e_lo,
            'entry_hi': e_hi,
            'stop_level': float(r.stop_level),
            't1_level': float(r.t1_level),
            'delay_s': float(r.delay_s_LIVE) if pd.notna(r.delay_s_LIVE) else 15.0,
            'exit_model': str(r.sim_exit_model),
            'orig_y': float(r.y),
            'orig_outcome': str(r.outcome_LIVE) if pd.notna(r.outcome_LIVE) else 'UNFILLED',
            'is_exempt_tell': T.is_exempt_frozen_setup(st_str),
            'is_demoted': T.is_demoted_setup(st_str),
        }
    return records


def _effective_sig_class(orig_sc, orig_y, new_y, modified):
    """Preserve exact sig_class when unmodified; causally adjust off-for-day class when early exit changes P&L."""
    if not modified:
        return orig_sc
    if new_y > 0.0:
        return 'WORKED'
    if orig_sc == 'RUN_OVER' and new_y <= orig_y:
        return 'RUN_OVER'
    return 'FAIR-FIGHT'


TELL_REFUSAL_REASONS = ('SIM1_REFUSED', 'GUARD_SIM1_ROSTER')   # stand-down reasons a tell fire honours (see the exempt branch in simulate_session)


def simulate_session(
    records,
    start_i,
    end_i,
    day_mask,
    day_reasons,
    blind_mask,
    sig_cls,
    tick_cache,
    bar_idx,
    mode='BASELINE',
    use_offday=True,
    allow_demoted=False,
    exempt_frozen=True,
    dll=T.DAILY_LOSS_LIMIT_USD,
    no_opp_stacking=False,
    stale_x_map=None,
    stale_q=None,
    random_stale_x=None,
    random_flip_spec=None,
    max_concurrent=None,
    override_exits=None,
):
    """Simulate a single session slice [start_i, end_i) causally."""
    m = end_i - start_i
    taken = np.zeros(m, dtype=bool)
    eff_pnl = np.zeros(m, dtype=float)
    reasons = np.full(m, 'TAKEN', dtype=object)
    eff_exit_et = np.zeros(m, dtype=np.int64)
    for k in range(m):
        eff_exit_et[k] = records[start_i + k]['et_exit_ns']

    events = []
    stats = {
        'flips': 0,
        'closed_trades': 0,
        'entries_added': 0,
        'entries_already_in_b0': 0,
        'stale_exits': 0,
        'later_winners_cut': 0,
        'later_winners_cut_cost': 0.0,
        'later_losers_saved': 0,
        'later_losers_saved_gain': 0.0,
        'hold_min_saved_total': 0.0,
        'multi_open_opp_flips': 0,
        'max_total_open': 0,
        'max_same_dir': 0,
        'busy_opposite_blocks': 0,
        'max_concurrent_blocks': 0,
    }

    cur_d = records[start_i]['eff_d']
    sess_heap = []
    sess_realized = 0.0
    unit_pending = defaultdict(list)
    unit_resolved = defaultdict(list)
    open_non_tell = []

    for i in range(start_i, end_i):
        loc = i - start_i
        rec = records[i]
        t_f = rec['fired_ns']
        u = rec['unit_dir']

        while sess_heap and sess_heap[0][0] < t_f:
            _, _, p_pnl, _ = heapq.heappop(sess_heap)
            sess_realized += p_pnl

        if open_non_tell:
            open_non_tell = [ot for ot in open_non_tell if ot['book_exit_ns'] >= t_f]

        if use_offday and unit_pending[u]:
            still, newly = [], []
            for item in unit_pending[u]:
                if item[0] < t_f:
                    newly.append(item)
                else:
                    still.append(item)
            unit_pending[u] = still
            if newly:
                newly.sort(key=lambda x: (x[0], x[1]))
                for _, _, sc, _ in newly:
                    if sc != 'NEUTRAL':
                        unit_resolved[u].append(sc)

        if blind_mask[i]:
            reasons[loc] = 'MASKED_BLIND'
            continue

        if not allow_demoted and rec['is_demoted']:
            reasons[loc] = 'DEMOTED'
            continue

        if exempt_frozen and rec['is_exempt_tell']:
            # 2026-12-05 (register row 319): the tell's exemption is from the day switch and off-for-the-day, NOT from a refusal by Sim1's order path. A tell fire stood down
            # as SIM1_REFUSED (AMT_TELL_SHORT, step-down demoted 2026-12-02) or by the Sim1 trade roster is not taken. Before this the paper account kept taking tell shorts
            # after Sim1 stopped (the nightly parity check showed them as LIVE_SUPPRESSED:GUARD_SIM1_DEMOTED). A DAY_BENCHED tell is still taken, as before.
            if (not day_mask[i]) and str(day_reasons[i]) in TELL_REFUSAL_REASONS:
                reasons[loc] = str(day_reasons[i])
                continue
            if dll is not None and sess_realized <= -float(dll):
                reasons[loc] = 'DLL_1K'
                continue
            taken[loc] = True
            eff_pnl[loc] = rec['orig_y']
            reasons[loc] = 'EXEMPT_FROZEN'
            heapq.heappush(sess_heap, (rec['orig_book_exit_ns'], rec['id'], rec['orig_y'], i))
            continue

        b0_gate_ok = bool(day_mask[i])
        b0_block_reason = None if b0_gate_ok else str(day_reasons[i])
        if b0_gate_ok and use_offday:
            res_u = unit_resolved[u]
            first_two = res_u[:2]
            n_loss = sum(1 for sc in res_u if sc in ('FAIR-FIGHT', 'RUN_OVER'))
            if n_loss >= 2 or ('RUN_OVER' in first_two):
                b0_gate_ok = False
                b0_block_reason = 'OFF_FOR_DAY'

        triggered_flips = []
        has_any_open_opp = False
        if mode in ('F1', 'F2', 'F3') or no_opp_stacking:
            opp_open = [
                ot for ot in open_non_tell
                if ot['filled'] and (not ot['exit_pending'])
                and ot['et_entry_ns'] <= t_f < ot['et_exit_ns']
                and ot['dir_sign'] == -rec['dir_sign']
            ]
            has_any_open_opp = len(opp_open) > 0
            if mode in ('F1', 'F2', 'F3') and opp_open:
                for ot in opp_open:
                    should_close = True
                    mtm_val = None
                    if mode in ('F1', 'F3'):
                        mtm_val = causal_mtm_dollars(bar_idx, t_f, ot['entry_px'], ot['dir_sign'])
                        should_close = (mtm_val is not None) and (mtm_val < 0.0)
                    if not should_close:
                        continue
                    exit_bar_ns = next_bar_open_ns(t_f)
                    new_y, new_et_ex, new_bk_ex, _, modified = tick_cache.resim_exit(ot['rec'], exit_bar_ns)
                    if not modified:
                        continue
                    ot_loc = ot['idx'] - start_i
                    ot['exit_pending'] = True
                    ot['et_exit_ns'] = new_et_ex
                    ot['book_exit_ns'] = new_bk_ex
                    ot['eff_y'] = new_y
                    ot['modified'] = True
                    eff_pnl[ot_loc] = new_y
                    eff_exit_et[ot_loc] = new_et_ex
                    for h_idx, h_item in enumerate(sess_heap):
                        if h_item[3] == ot['idx']:
                            sess_heap[h_idx] = (new_bk_ex, ot['rec']['id'], new_y, ot['idx'])
                            heapq.heapify(sess_heap)
                            break
                    ou = ot['rec']['unit_dir']
                    for p_idx, p_item in enumerate(unit_pending[ou]):
                        if len(p_item) >= 4 and p_item[3] == ot['idx']:
                            new_sc = _effective_sig_class(ot['orig_sc'], ot['rec']['orig_y'], new_y, True)
                            unit_pending[ou][p_idx] = (new_bk_ex, ot['rec']['id'], new_sc, ot['idx'])
                            break

                    exit_delta = new_y - ot['rec']['orig_y']
                    elapsed_min = max(0.0, (t_f - ot['et_entry_ns']) / float(NS_PER_MIN))
                    stats['closed_trades'] += 1
                    triggered_flips.append((ot, exit_delta, elapsed_min, mtm_val))
                if len(triggered_flips) > 1:
                    stats['multi_open_opp_flips'] += 1

        flip_take = (mode in ('F1', 'F2') and len(triggered_flips) > 0)
        if flip_take:
            enter_i = True
        elif not b0_gate_ok:
            reasons[loc] = b0_block_reason
            enter_i = False
        elif no_opp_stacking and has_any_open_opp:
            reasons[loc] = 'BUSY_OPPOSITE'
            stats['busy_opposite_blocks'] += 1
            enter_i = False
        elif max_concurrent is not None and len([ot for ot in open_non_tell if ot['filled'] and not ot['exit_pending'] and ot['et_entry_ns'] <= t_f < ot['et_exit_ns']]) >= int(max_concurrent):
            reasons[loc] = 'MAX_CONCURRENT_10'
            stats['max_concurrent_blocks'] += 1
            enter_i = False
        else:
            enter_i = True

        if enter_i and dll is not None and sess_realized <= -float(dll):
            reasons[loc] = 'DLL_1K'
            enter_i = False

        if random_flip_spec is not None and i in random_flip_spec.get('add_entry_idxs', ()):
            if dll is None or sess_realized > -float(dll):
                enter_i = True
                reasons[loc] = 'RAND_FLIP_ENTRY'
            else:
                enter_i = False
                reasons[loc] = 'DLL_1K'

        if flip_take and enter_i:
            stats['flips'] += 1
            if b0_gate_ok and not (no_opp_stacking and has_any_open_opp):
                stats['entries_already_in_b0'] += 1
            else:
                stats['entries_added'] += 1

        if triggered_flips:
            for ot, ex_d, el_m, mtm_v in triggered_flips:
                events.append({
                    'eff_d': cur_d,
                    'sess': ot['rec']['sess'],
                    'closed_id': ot['rec']['id'],
                    'closed_family': ot['rec']['switching_family'],
                    'closed_unit_dir': ot['rec']['unit_dir'],
                    'trigger_id': rec['id'],
                    'trigger_taken': bool(enter_i),
                    'trigger_was_b0': bool(b0_gate_ok and not (no_opp_stacking and has_any_open_opp)),
                    'exit_part': float(ex_d),
                    'new_entry_gross': float(rec['orig_y']) if enter_i else 0.0,
                    'new_entry_vs_b0': float(rec['orig_y']) if (enter_i and not b0_gate_ok) else 0.0,
                    'elapsed_min': float(el_m),
                    'mtm_at_flip': mtm_v,
                })

        if not enter_i:
            continue

        y_i = rec['orig_y']
        et_ex_i = rec['et_exit_ns']
        bk_ex_i = rec['orig_book_exit_ns']
        modified_i = False
        x_used = None

        if override_exits is not None and i in override_exits:
            oy, o_et_ex, o_bk_ex, o_mod = override_exits[i]
            if o_mod:
                y_i, et_ex_i, bk_ex_i, modified_i = float(oy), int(o_et_ex), int(o_bk_ex), True

        if mode in ('T1', 'T2') and rec['filled']:
            if random_stale_x is not None:
                x_used = random_stale_x[i]
            elif stale_x_map is not None and stale_q is not None:
                x_rec = stale_x_map.get((u, cur_d, float(stale_q)))
                x_used = x_rec[0] if x_rec else None
            if x_used is not None and math.isfinite(x_used):
                t_stale_ns = rec['et_entry_ns'] + int(round(float(x_used) * float(NS_PER_MIN)))
                if t_stale_ns < rec['et_exit_ns']:
                    do_exit = True
                    if mode == 'T2':
                        mtm_v = causal_mtm_dollars(bar_idx, t_stale_ns, rec['entry_px'], rec['dir_sign'])
                        do_exit = (mtm_v is not None) and (mtm_v <= 0.0)
                    if do_exit:
                        exit_bar_ns = next_bar_open_ns(t_stale_ns)
                        new_y, new_et_ex, new_bk_ex, _, mod = tick_cache.resim_exit(rec, exit_bar_ns)
                        if mod:
                            y_i, et_ex_i, bk_ex_i, modified_i = new_y, new_et_ex, new_bk_ex, True
                            stats['stale_exits'] += 1
                            saved_m = max(0.0, (rec['et_exit_ns'] - et_ex_i) / float(NS_PER_MIN))
                            stats['hold_min_saved_total'] += saved_m
                            if rec['orig_y'] > 0.0:
                                stats['later_winners_cut'] += 1
                                stats['later_winners_cut_cost'] += (rec['orig_y'] - new_y)
                            elif rec['orig_y'] < 0.0:
                                stats['later_losers_saved'] += 1
                                stats['later_losers_saved_gain'] += (new_y - rec['orig_y'])
                            events.append({
                                'eff_d': cur_d,
                                'sess': rec['sess'],
                                'closed_id': rec['id'],
                                'closed_family': rec['switching_family'],
                                'closed_unit_dir': rec['unit_dir'],
                                'x_min': float(x_used),
                                'orig_y': float(rec['orig_y']),
                                'new_y': float(new_y),
                                'delta': float(new_y - rec['orig_y']),
                                'hold_saved_min': float(saved_m),
                                'winner_cut': bool(rec['orig_y'] > 0.0),
                            })

        if random_flip_spec is not None and i in random_flip_spec.get('close_minutes', {}) and rec['filled']:
            e_min = random_flip_spec['close_minutes'][i]
            t_cut_ns = rec['et_entry_ns'] + int(round(float(e_min) * float(NS_PER_MIN)))
            if t_cut_ns < rec['et_exit_ns']:
                exit_bar_ns = next_bar_open_ns(t_cut_ns)
                new_y, new_et_ex, new_bk_ex, _, mod = tick_cache.resim_exit(rec, exit_bar_ns)
                if mod:
                    y_i, et_ex_i, bk_ex_i, modified_i = new_y, new_et_ex, new_bk_ex, True
                    stats['closed_trades'] += 1

        taken[loc] = True
        eff_pnl[loc] = y_i
        eff_exit_et[loc] = et_ex_i
        if not (random_flip_spec is not None and i in random_flip_spec.get('add_entry_idxs', ())):
            reasons[loc] = 'FLIP_ENTRY' if (flip_take and not b0_gate_ok) else 'TAKEN'
        eff_sc = _effective_sig_class(sig_cls[i], rec['orig_y'], y_i, modified_i)
        heapq.heappush(sess_heap, (bk_ex_i, rec['id'], y_i, i))
        if use_offday:
            unit_pending[u].append((bk_ex_i, rec['id'], eff_sc, i))
        open_non_tell.append({
            'idx': i,
            'rec': rec,
            'filled': rec['filled'],
            'entry_px': rec['entry_px'],
            'dir_sign': rec['dir_sign'],
            'et_entry_ns': rec['et_entry_ns'],
            'et_exit_ns': et_ex_i,
            'book_exit_ns': bk_ex_i,
            'eff_y': y_i,
            'orig_sc': sig_cls[i],
            'exit_pending': False,
            'modified': modified_i,
        })
        if rec['filled']:
            act_open = [ot for ot in open_non_tell if ot['filled'] and not ot['exit_pending'] and ot['et_entry_ns'] <= t_f < ot['et_exit_ns']]
            if len(act_open) > stats['max_total_open']:
                stats['max_total_open'] = len(act_open)
            same_d = sum(1 for ot in act_open if ot['dir_sign'] == rec['dir_sign'])
            if same_d > stats['max_same_dir']:
                stats['max_same_dir'] = same_d

    return taken, eff_pnl, reasons, eff_exit_et, events, stats


def session_slices(records):
    """Return list of (eff_d, start_i, end_i) contiguous session slices."""
    slices = []
    n = len(records)
    start_i = 0
    while start_i < n:
        cur_d = records[start_i]['eff_d']
        end_i = start_i + 1
        while end_i < n and records[end_i]['eff_d'] == cur_d:
            end_i += 1
        slices.append((cur_d, start_i, end_i))
        start_i = end_i
    return slices


def simulate_book_with_exits(
    df,
    records,
    day_mask,
    day_reasons,
    blind_mask,
    sig_cls,
    tick_cache,
    bar_idx,
    mode='BASELINE',
    use_offday=True,
    allow_demoted=False,
    exempt_frozen=True,
    dll=T.DAILY_LOSS_LIMIT_USD,
    no_opp_stacking=False,
    stale_x_map=None,
    stale_q=None,
    stale_variant=None,
    random_stale_x=None,
    random_flip_spec=None,
    max_concurrent=None,
    override_exits=None,
):
    """Run causal book over df with exact B0 semantics + Test 1 (flip) or Test 2 (stale exit)."""
    n = len(records)
    taken = np.zeros(n, dtype=bool)
    eff_pnl = np.zeros(n, dtype=float)
    reasons = np.full(n, 'TAKEN', dtype=object)
    eff_exit_et = np.zeros(n, dtype=np.int64)
    events = []
    stats = {
        'flips': 0,
        'closed_trades': 0,
        'entries_added': 0,
        'entries_already_in_b0': 0,
        'stale_exits': 0,
        'later_winners_cut': 0,
        'later_winners_cut_cost': 0.0,
        'later_losers_saved': 0,
        'later_losers_saved_gain': 0.0,
        'hold_min_saved_total': 0.0,
        'multi_open_opp_flips': 0,
        'max_total_open': 0,
        'max_same_dir': 0,
        'busy_opposite_blocks': 0,
        'max_concurrent_blocks': 0,
    }

    for _, s_i, e_i in session_slices(records):
        tk, ep, rs, ex_et, ev, st = simulate_session(
            records, s_i, e_i, day_mask, day_reasons, blind_mask, sig_cls,
            tick_cache, bar_idx, mode=mode, use_offday=use_offday,
            allow_demoted=allow_demoted, exempt_frozen=exempt_frozen, dll=dll,
            no_opp_stacking=no_opp_stacking, stale_x_map=stale_x_map,
            stale_q=stale_q, random_stale_x=random_stale_x,
            random_flip_spec=random_flip_spec,
            max_concurrent=max_concurrent,
            override_exits=override_exits,
        )
        taken[s_i:e_i] = tk
        eff_pnl[s_i:e_i] = ep
        reasons[s_i:e_i] = rs
        eff_exit_et[s_i:e_i] = ex_et
        events.extend(ev)
        for k in stats:
            if k in ('max_total_open', 'max_same_dir'):
                stats[k] = max(stats[k], st[k])
            else:
                stats[k] += st[k]

    return {
        'taken': taken,
        'eff_pnl': eff_pnl,
        'reasons': reasons,
        'eff_exit_et': eff_exit_et,
        'events': events,
        'stats': stats,
    }
