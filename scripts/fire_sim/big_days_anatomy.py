#!/usr/bin/env python
"""Register row 341 (docs/SHADOW_ACCOUNT_BIG_DAYS_PREREG_20261206.md): the all-on paper account's biggest and worst days, their shape,
and why many near levels fire and win (or lose) together. A description: both ends and every session; nothing here is a rule.

Stages:  probe  (logs the look, loads the card's own candidate set, prints structure only: no dollars)
         run    (the tables; blind forward streams lose their dollars before any sum)
The candidate set and the dollars are the card's own (ovn_orderflow_full_review.load_fire_sim_universe, hr-022)."""
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))

FAMILY, PREREG = 'shadow_account_big_days_20261206', 'docs/SHADOW_ACCOUNT_BIG_DAYS_PREREG_20261206.md'
WINDOW_END = '2026-12-06'
OUT = os.path.join(ROOT, 'scratch', 'fire_sim', 'big_days_anatomy')
CARD = os.path.join(ROOT, 'scratch', 'onoff_journal', 'unified_account.json')
EXTRA_BLIND = {'GRIND_UP_LONG': '2026-11-30'}          # plus every BREAK_RUN_* type, the card's blindTypes and each is_sim_forward row
GAP_MIN = 10


def look():
    os.makedirs(OUT, exist_ok=True)
    mk = os.path.join(OUT, 'look.txt')
    if os.path.exists(mk) and open(mk).read().strip().isdigit():
        return int(open(mk).read().strip())
    code = hashlib.sha256(open(os.path.abspath(__file__), 'rb').read()).hexdigest()[:16]
    lk = dict(family=FAMILY, dataWindow='all-on paper account 2026-07-09..2026-12-04 (real fires ACTIVE + SHADOW, fire_sim dollars); NQ minute bars of those sessions (after the held-back year)',
              kind='EXPLORE', tests=0, label='A description: the all-on paper account by session, best and worst days side by side, day shape, same-side episodes of fires; blind streams without dollars',
              script='scripts/fire_sim/big_days_anatomy.py', prereg=PREREG, claimSlug=FAMILY,
              notes={'user_words': 'check when the shaddow account has its largest pnl days and the shape the day and other factors', 'code_sha256_16': code})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-300:])
    lid = json.loads(r.stdout.strip().splitlines()[-1])['id']
    open(mk, 'w').write(str(lid))
    return int(lid)


def universe():
    import switch_day_replay as SD
    import first_two_tell as FT
    import ovn_orderflow_full_review as OVN
    SD.WINDOW_END = WINDOW_END
    FT.WINDOW_END = WINDOW_END
    fires, all_days, us, bm, scm = OVN.load_fire_sim_universe(window_end=WINDOW_END, allow_forward=True)
    return fires, all_days


def probe():
    print('look', look())
    fires, all_days = universe()
    print('fires', len(fires), 'sessions', len(all_days), str(all_days[0]), str(all_days[-1]))
    print('columns:', [(c, str(fires[c].dtype)) for c in fires.columns])
    import setup_capture_landing as SCL
    ctx = SCL.load_causal_tables(forward_cutoff=None)
    print('ctx keys:', list(ctx.keys()))
    b = ctx['bars_by_day']
    k = sorted(b.keys())
    print('bars_by_day:', len(k), str(k[0]), str(k[-1]), type(b[k[0]]).__name__)
    x = b[k[-1]]
    print('one day:', [(c, str(x[c].dtype)) for c in x.columns] if hasattr(x, 'columns') else str(x)[:200], len(x))


def blind_mask(fires):
    """True where the fire's dollars must not be read: a blind type on or after its blind date."""
    bt = dict(json.load(open(CARD)).get('blindTypes', {}))
    bt.update(EXTRA_BLIND)
    d, st = fires.eff_session_date.astype(str), fires.setup_type.astype(str)
    m = st.str.startswith('BREAK_RUN_').to_numpy().copy()
    for t, start in bt.items():
        m |= ((st == t) & (d >= str(start)[:10])).to_numpy()
    sf, added = fires.is_sim_forward.to_numpy(bool), fires.sim_forward_added_date.astype(str).str[:10]
    known = added.str[:4].str.isdigit().to_numpy()
    m |= sf & (~known | (d >= added).to_numpy())
    return m


def day_table(bars, days, since='2026-06-15'):
    """Per session: NQ's cash-session shape (known afterwards) and the early signs (known by 10:30). ADR20 from sessions on or after `since` only
    (row 341: 2026-06-15; row 342 Part C passes its own 10-year start)."""
    keys = [k for k in sorted(bars.keys()) if k >= since]
    rows, prev = [], None
    for k in keys:
        x = bars[k]
        em = x['et_min']
        r = (em >= 570) & (em <= 959)
        if r.sum() < 60:
            continue
        o, c = float(x['open'][r][0]), float(x['close'][r][-1])
        hi, lo = float(x['high'][r].max()), float(x['low'][r].min())
        pre = np.flatnonzero(~r & (np.arange(len(em)) < np.flatnonzero(r)[0]))
        fh = r & (em < 630)
        med = float(np.median(x['close'][r]))
        row = dict(day=k, o=o, c=c, hi=hi, lo=lo, rng=hi - lo, loc=(med - lo) / (hi - lo) if hi > lo else np.nan,
                   ovn_pts=(float(x['close'][pre][-1]) - float(x['open'][pre][0])) if len(pre) else np.nan,
                   fh_rng=float(x['high'][fh].max() - x['low'][fh].min()) if fh.any() else np.nan,
                   gap_pts=(o - prev['c']) if prev else np.nan,
                   open_loc=((o - prev['lo']) / (prev['hi'] - prev['lo'])) if prev and prev['hi'] > prev['lo'] else np.nan)
        rows.append(row)
        prev = row
    D = pd.DataFrame(rows).set_index('day')
    D['adr'] = D.rng.shift(1).rolling(20, min_periods=10).mean()
    D['move'] = (D.c - D.o) / D.adr                       # signed, share of the usual range
    D['size'] = D.rng / D.adr
    D['one_way'] = (D.c - D.o).abs() / D.rng              # 1 = one-way day, 0 = came all the way back
    D['shape'] = np.where(D['loc'] >= 2 / 3, 'P', np.where(D['loc'] <= 1 / 3, 'b', 'D'))
    D['ovn'] = D.ovn_pts / D.adr
    D['gap'] = D.gap_pts / D.adr
    D['first_hour'] = D.fh_rng / D.adr
    return D.loc[[d for d in days if d in D.index]]


def episodes(F, gap_min=GAP_MIN):
    """Runs of same-direction fires on one session with no gap over gap_min minutes between neighbours. Returns an episode id per row."""
    F = F.sort_values(['eff_session_date', 'direction', 'fired_ts'])
    new = (F.eff_session_date != F.eff_session_date.shift()) | (F.direction != F.direction.shift()) | ((F.fired_ts - F.fired_ts.shift()).dt.total_seconds() > gap_min * 60)
    return new.cumsum().reindex(F.index)


def ep_table(F, col):
    g = F.groupby(col)
    E = g.agg(day=('eff_session_date', 'first'), side=('direction', 'first'), n=('id', 'size'), n_paid=('y', 'count'), usd=('y', 'sum'), lo=('lvl', 'min'), hi=('lvl', 'max'),
              t0=('fired_ts', 'min'), t1=('fired_ts', 'max'), wins=('win', 'sum'), losses=('loss', 'sum'), levels=('base_level', 'nunique'))
    E['span'] = E.hi - E.lo
    E['minutes'] = (E.t1 - E.t0).dt.total_seconds() / 60
    return E


def rho(x, y):
    """Rank link of two per-session series with a 90% band from resampling sessions in blocks (the kit's stationary index)."""
    import validate as V
    from scipy.stats import spearmanr
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = np.asarray(x, float)[ok], np.asarray(y, float)[ok]
    if len(x) < 30:
        return dict(n=int(len(x)))
    r = float(spearmanr(x, y)[0])
    idx = V._stationary_idx(len(x), V.optimal_block(y), 1000, np.random.default_rng(3))
    bs = np.array([spearmanr(x[i], y[i])[0] for i in idx])
    return dict(n=int(len(x)), rho=round(r, 3), band90=[round(float(np.nanquantile(bs, 0.05)), 3), round(float(np.nanquantile(bs, 0.95)), 3)])


def thirds(x, y):
    q = pd.qcut(pd.Series(x).rank(method='first'), 3, labels=['low', 'mid', 'high'])
    return {str(k): round(float(v), 0) for k, v in pd.Series(np.asarray(y, float)).groupby(q.to_numpy()).mean().items()}


def run():
    lk = look()
    rp = os.path.join(OUT, 'result.json')
    fires, all_days = universe()
    days = [str(d) for d in all_days]
    F = fires.copy()
    blind = blind_mask(F)
    card = {r['date']: r['allOn'] for r in json.load(open(CARD))['curve']}
    raw = F.groupby('eff_session_date').y.sum()
    par = dict(days=len(days), card_equals_all_fires=int(sum(abs(raw.get(d, 0.0) - card.get(d, np.nan)) < 0.01 for d in days)),
               card_equals_non_blind=int(sum(abs(F[~blind].groupby('eff_session_date').y.sum().get(d, 0.0) - card.get(d, np.nan)) < 0.01 for d in days)))
    F['y'] = np.where(blind, np.nan, F.y)                 # blind dollars removed before anything else is summed
    F['lvl'] = np.where(np.isfinite(F.entry_zone_low) & np.isfinite(F.entry_zone_high), (F.entry_zone_low + F.entry_zone_high) / 2, F.price_at_detection)
    F['win'], F['loss'] = (F.y > 0).astype(float), (F.y < 0).astype(float)
    F['fam'] = F.base_level.astype(str).str.split('_').str[0]
    for g in (5, 10, 20):
        F[f'ep{g}'] = episodes(F, g)
    import setup_capture_landing as SCL
    D = day_table(SCL.load_causal_tables(forward_cutoff=None)['bars_by_day'], days)
    G = F.groupby('eff_session_date')
    A = pd.DataFrame(dict(usd=G.y.sum(), fires=G.id.size(), paid=G.y.count(), blind=G.y.apply(lambda v: int(v.isna().sum())), wins=G.win.sum(), losses=G.loss.sum(),
                          short_share=G.direction.apply(lambda v: float((v == 'SHORT').mean())), fade_share=G.is_fade.mean(),
                          usd_long=G.apply(lambda g: g.y[g.direction == 'LONG'].sum()), usd_short=G.apply(lambda g: g.y[g.direction == 'SHORT'].sum()),
                          usd_fade=G.apply(lambda g: g.y[g.is_fade == 1].sum()), usd_other=G.apply(lambda g: g.y[g.is_fade != 1].sum()),
                          usd_rth=G.apply(lambda g: g.y[g.sess == 'RTH'].sum()), usd_glx=G.apply(lambda g: g.y[g.sess != 'RTH'].sum()), levels=G.base_level.nunique())).reindex(days)
    A['win_share'] = A.wins / (A.wins + A.losses)
    E = ep_table(F, 'ep10')
    big = E[E.n >= 3]
    A['eps'] = E.groupby('day').size().reindex(days).fillna(0)
    A['eps3'] = big.groupby('day').size().reindex(days).fillna(0)
    A['in_eps3'] = (big.groupby('day').n.sum().reindex(days).fillna(0) / A.fires)
    top_ep = E.loc[E.assign(a=E.usd.abs()).groupby('day').a.idxmax()].set_index('day')
    A['top_ep_n'], A['top_ep_usd'], A['top_ep_span'], A['top_ep_side'] = top_ep.n.reindex(days), top_ep.usd.reindex(days), top_ep.span.reindex(days), top_ep.side.reindex(days)
    A = A.join(D[['move', 'size', 'one_way', 'shape', 'ovn', 'gap', 'first_hour', 'open_loc', 'adr']])
    A['wd'] = pd.to_datetime(A.index).day_name().str[:3]
    res = dict(look=lk, parity=par, window=[days[0], days[-1]], sessions=len(days), fires=int(len(F)), blind_fires=int(blind.sum()),
               total=round(float(A.usd.sum()), 0), mean_day=round(float(A.usd.mean()), 1), median_day=round(float(A.usd.median()), 1), sd_day=round(float(A.usd.std()), 0),
               up_days=int((A.usd > 0).sum()), by_part={k: round(float(A[k].sum()), 0) for k in ('usd_long', 'usd_short', 'usd_fade', 'usd_other', 'usd_rth', 'usd_glx')})
    cols = ['wd', 'usd', 'fires', 'win_share', 'short_share', 'usd_long', 'usd_short', 'move', 'size', 'one_way', 'shape', 'eps3', 'in_eps3', 'top_ep_n', 'top_ep_side', 'top_ep_span', 'top_ep_usd']
    srt = A.sort_values('usd', ascending=False)
    res['best8'], res['worst8'] = srt.head(8)[cols].round(2).reset_index().to_dict('records'), srt.tail(8)[cols].round(2).reset_index().to_dict('records')
    after = ['move', 'size', 'one_way', 'fires', 'short_share', 'in_eps3', 'levels']
    early = ['ovn', 'gap', 'first_hour', 'open_loc']
    A['abs_move'], A['abs_ovn'], A['abs_gap'] = A.move.abs(), A.ovn.abs(), A.gap.abs()
    res['links_after'] = {k: dict(rho(A[k].to_numpy(float), A.usd.to_numpy(float)), thirds=thirds(A[k], A.usd)) for k in after + ['abs_move']}
    res['links_early'] = {k: dict(rho(A[k].to_numpy(float), A.usd.to_numpy(float)), thirds=thirds(A[k], A.usd)) for k in early + ['abs_ovn', 'abs_gap']}
    res['side_vs_move'] = dict(long_fires=rho(A.move.to_numpy(float), A.usd_long.to_numpy(float)), short_fires=rho(A.move.to_numpy(float), A.usd_short.to_numpy(float)),
                               fades=rho(A.one_way.to_numpy(float), A.usd_fade.to_numpy(float)), others=rho(A.one_way.to_numpy(float), A.usd_other.to_numpy(float)))
    res['by_shape'] = {k: dict(days=int(len(g)), mean=round(float(g.usd.mean()), 0), up=int((g.usd > 0).sum())) for k, g in A.groupby('shape')}
    res['by_weekday'] = {k: dict(days=int(len(g)), mean=round(float(g.usd.mean()), 0)) for k, g in A.groupby('wd')}
    # episodes: one bet counted many times?
    Ep = E[E.n_paid > 0].copy()
    Ep['bucket'] = pd.cut(Ep.n, [0, 1, 2, 5, 9, 10 ** 6], labels=['1', '2', '3-5', '6-9', '10+'])
    Ep['kind'] = np.where((Ep.losses == 0) & (Ep.wins > 0), 'all win', np.where((Ep.wins == 0) & (Ep.losses > 0), 'all lose', 'mixed'))
    res['episodes'] = {str(k): dict(episodes=int(len(g)), fires=int(g.n.sum()), usd_a_fire=round(float(g.usd.sum() / g.n_paid.sum()), 2), usd_an_episode=round(float(g.usd.mean()), 1),
                                    sd_an_episode=round(float(g.usd.std()), 0), all_win=round(float((g.kind == 'all win').mean()), 3), all_lose=round(float((g.kind == 'all lose').mean()), 3),
                                    median_span_pts=round(float(g.span.median()), 1), median_minutes=round(float(g.minutes.median()), 1), median_levels=float(g.levels.median()))
                       for k, g in Ep.groupby('bucket', observed=True)}
    P = F[F.y.notna() & (F.y != 0)]
    sgn = np.sign(P.y.to_numpy())
    def agree(key):
        tot = same = 0
        for _, ix in P.groupby(key).indices.items():
            v = sgn[ix]; n = len(v)
            if n < 2:
                continue
            p_, m_ = int((v > 0).sum()), int((v < 0).sum())
            tot += n * (n - 1) // 2; same += p_ * (p_ - 1) // 2 + m_ * (m_ - 1) // 2
        return round(same / tot, 3) if tot else None
    wr = float((sgn > 0).mean())
    res['same_result'] = dict(same_episode=agree('ep10'), same_session=agree('eff_session_date'), any_two=round(wr * wr + (1 - wr) * (1 - wr), 3), win_rate=round(wr, 3))
    res['episodes_gap5'] = {str(k): dict(episodes=int(len(g)), usd_a_fire=round(float(g.usd.sum() / max(g.n_paid.sum(), 1)), 2)) for k, g in ep_table(F, 'ep5').assign(b=lambda e: pd.cut(e.n, [0, 2, 5, 10 ** 6], labels=['1-2', '3-5', '6+'])).groupby('b', observed=True)}
    res['episodes_gap20'] = {str(k): dict(episodes=int(len(g)), usd_a_fire=round(float(g.usd.sum() / max(g.n_paid.sum(), 1)), 2)) for k, g in ep_table(F, 'ep20').assign(b=lambda e: pd.cut(e.n, [0, 2, 5, 10 ** 6], labels=['1-2', '3-5', '6+'])).groupby('b', observed=True)}
    bigf = F[F.ep10.isin(E.index[E.n >= 6])]
    res['families_in_big_episodes'] = {k: int(v) for k, v in bigf.fam.value_counts().head(8).items()}
    res['families_all'] = {k: int(v) for k, v in F.fam.value_counts().head(8).items()}
    tot_abs = A.usd.abs()
    res['top_episode_share'] = dict(best8=round(float((srt.head(8).top_ep_usd / srt.head(8).usd).median()), 2), worst8=round(float((srt.tail(8).top_ep_usd / srt.tail(8).usd).median()), 2),
                                    all_days_median=round(float((A.top_ep_usd.abs() / tot_abs.replace(0, np.nan)).median()), 2))
    A.reset_index().rename(columns={'index': 'day', 'eff_session_date': 'day'}).to_parquet(os.path.join(OUT, 'days.parquet'))
    F[['id', 'eff_session_date', 'fired_ts', 'setup_type', 'base_level', 'fam', 'direction', 'sess', 'is_fade', 'lvl', 'y', 'ep5', 'ep10', 'ep20']].to_parquet(os.path.join(OUT, 'fires_masked.parquet'))
    E.to_parquet(os.path.join(OUT, 'episodes10.parquet'))
    json.dump(res, open(rp, 'w'), indent=1, default=str)
    print(json.dumps({k: res[k] for k in ('look', 'parity', 'sessions', 'fires', 'blind_fires', 'total', 'mean_day', 'median_day', 'sd_day', 'up_days', 'by_part')}))


def audit():
    """The opening-gap sign looked at harder (same look, saved tables only): by side, by period, by month, by level family, a slid calendar,
    without the extreme days; and the with-the-day / against-the-day picture (known only afterwards)."""
    from scipy.stats import spearmanr
    A = pd.read_parquet(os.path.join(OUT, 'days.parquet'))
    A = A.set_index(A.columns[0])
    F = pd.read_parquet(os.path.join(OUT, 'fires_masked.parquet'))
    A['g3'] = pd.qcut(A.gap, 3, labels=['gap down', 'flat', 'gap up'])
    A['ow3'] = pd.qcut(A.one_way, 3, labels=['came back', 'middle', 'one-way'])
    F = F.join(A[['gap', 'g3', 'move', 'ow3']], on='eff_session_date')
    R = F[(F.sess == 'RTH') & F.y.notna()].copy()
    R['m'] = R.eff_session_date.str[:7]
    sgn = np.where(R.direction == 'LONG', 1, -1)
    R['with_day'] = np.where(np.sign(R.move) == sgn, 'with the day', 'against the day')
    cell = lambda g: dict(n=int(len(g)), usd_a_fire=round(float(g.y.mean()), 2), win=round(float((g.y > 0).mean()), 3), days=int(g.eff_session_date.nunique()))   # noqa: E731
    S, L = R[R.direction == 'SHORT'], R[R.direction == 'LONG']
    rh = lambda x, y: (lambda m: [round(float(spearmanr(x[m], y[m])[0]), 3), int(m.sum())])(np.isfinite(x) & np.isfinite(y))   # noqa: E731
    d_s, d_l = S.groupby('eff_session_date').y.mean().reindex(A.index), L.groupby('eff_session_date').y.mean().reindex(A.index)
    rth_day = R.groupby('eff_session_date').y.sum().reindex(A.index).fillna(0.0)
    late = A.index >= '2026-10-12'
    slid = []
    for k in list(range(-20, 0)) + list(range(1, 21)):
        x = A.gap.shift(k)
        m = x.notna() & d_s.notna()
        slid.append(float(spearmanr(x[m], d_s[m])[0]))
    trim = A.assign(rth=rth_day).sort_values('rth').iloc[5:-5]
    out = dict(
        gap_cut_points=[round(float(v), 3) for v in A.gap.quantile([1 / 3, 2 / 3])],
        rth_dollars_a_day_by_gap={k: dict(days=int(len(g)), mean=round(float(rth_day[g.index].mean()), 0), median=round(float(rth_day[g.index].median()), 0), up_days=int((rth_day[g.index] > 0).sum())) for k, g in A.groupby('g3', observed=True)},
        rth_dollars_a_day_by_gap_without_5_best_5_worst={k: round(float(g.rth.mean()), 0) for k, g in trim.groupby('g3', observed=True)},
        short_fires_by_gap={k: cell(g) for k, g in S.groupby('g3', observed=True)}, long_fires_by_gap={k: cell(g) for k, g in L.groupby('g3', observed=True)},
        short_fades_by_gap={k: cell(g) for k, g in S[S.is_fade == 1].groupby('g3', observed=True)}, short_others_by_gap={k: cell(g) for k, g in S[S.is_fade != 1].groupby('g3', observed=True)},
        rank_link_gap=dict(short_usd_a_fire=rh(A.gap.to_numpy(float), d_s.to_numpy(float)), long_usd_a_fire=rh(A.gap.to_numpy(float), d_l.to_numpy(float)), rth_dollars=rh(A.gap.to_numpy(float), rth_day.to_numpy(float)),
                           short_before_oct12=rh(A.gap[~late].to_numpy(float), d_s[~late].to_numpy(float)), short_from_oct12=rh(A.gap[late].to_numpy(float), d_s[late].to_numpy(float)),
                           gap_vs_cash_move=rh(A.gap.to_numpy(float), A.move.to_numpy(float))),
        slid_calendar=dict(real=rh(A.gap.to_numpy(float), d_s.to_numpy(float))[0], slid_min=round(min(slid), 3), slid_max=round(max(slid), 3), slid_mean=round(float(np.mean(slid)), 3), shifts=len(slid)),
        short_by_month={m: {k: cell(g[g.g3 == k]) for k in ('gap down', 'gap up') if (g.g3 == k).any()} for m, g in S.groupby('m')},
        short_by_family={f: {k: cell(S[(S.fam == f) & (S.g3 == k)]) for k in ('gap down', 'gap up')} for f in S.fam.value_counts().head(8).index},
        with_or_against_the_day={str(k): {w: cell(x) for w, x in g.groupby('with_day')} for k, g in R.groupby('ow3', observed=True)},
        gap_on_best8=[[i, round(float(v), 2)] for i, v in A.sort_values('usd', ascending=False).gap.head(8).items()],
        gap_on_worst8=[[i, round(float(v), 2)] for i, v in A.sort_values('usd').gap.head(8).items()],
        median_levels_a_session=float(A.levels.median()), median_fires_a_session=float(A.fires.median()))
    json.dump(out, open(os.path.join(OUT, 'audit.json'), 'w'), indent=1, default=str)
    print(json.dumps({k: out[k] for k in ('gap_cut_points', 'rth_dollars_a_day_by_gap', 'short_fires_by_gap', 'long_fires_by_gap', 'rank_link_gap', 'slid_calendar')}))


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''
    {'probe': probe, 'run': run, 'audit': audit}.get(stage, lambda: sys.exit('usage: big_days_anatomy.py probe | run | audit'))()
