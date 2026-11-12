"""D-a of docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md: signal-to-fill latency and fill gap for live market entries (tell, vacuum). Plumbing measurement only. Input: scratch/fable_review_20261111/{tell,vac}_exec.csv (exported by tell_exec.sql)."""
import pandas as pd, numpy as np, sys
D = 'scratch/fable_review_20261111/'
def q(s): s = s.dropna(); return f"n={len(s)} mean={s.mean():.2f} med={s.median():.2f} p25={s.quantile(.25):.2f} p75={s.quantile(.75):.2f} p90={s.quantile(.9):.2f} max={s.max():.2f}"
for name, f in (('TELL', 'tell_exec.csv'), ('VACUUM', 'vac_exec.csv')):
    d = pd.read_csv(D + f, parse_dates=['fired_at', 'detected_at', 'op_created', 'submitted_at', 'fill_et'])
    d['fire_to_detect'] = (d.detected_at - d.fired_at).dt.total_seconds()
    d['detect_to_submit'] = (d.submitted_at - d.detected_at).dt.total_seconds()
    d['fire_to_submit'] = (d.submitted_at - d.fired_at).dt.total_seconds()
    d['submit_to_fill'] = (d.fill_et - d.submitted_at).dt.total_seconds()   # fill stamp has whole-second resolution
    d['gap_pts'] = d.direction * (d.fill_px - d.model_px)                    # positive = filled worse than the model assumed
    print(f"\n===== {name}: {len(d)} live entries, {d.trade_date.nunique()} dates ({d.trade_date.min()}..{d.trade_date.max()})")
    for c in ('fire_to_detect', 'detect_to_submit', 'fire_to_submit', 'submit_to_fill', 'gap_pts'): print(f"{c:18s} {q(d[c])}")
    print('gap sign: worse', int((d.gap_pts > 0).sum()), 'better', int((d.gap_pts < 0).sum()), 'equal', int((d.gap_pts == 0).sum()), '| |gap| mean', round(d.gap_pts.abs().mean(), 2))
    print('gap by fire_to_submit tercile:'); d['lt'] = pd.qcut(d.fire_to_submit, 3, labels=['fast', 'mid', 'slow'], duplicates='drop')
    print(d.groupby('lt', observed=True).agg(n=('gap_pts', 'size'), lat=('fire_to_submit', 'median'), gap_mean=('gap_pts', 'mean'), gap_abs=('gap_pts', lambda x: x.abs().mean())).round(2).to_string())
    print('corr(latency, gap) spearman', round(d[['fire_to_submit', 'gap_pts']].corr(method='spearman').iloc[0, 1], 3), ' corr(latency, |gap|)', round(np.corrcoef(d.fire_to_submit.rank(), d.gap_pts.abs().rank())[0, 1], 3))
    if name == 'TELL':
        d['model_net'] = d.net_dollars; d['live_net'] = d.broker_pnl.where(d.broker_pnl.notna(), d.actual_pnl)
        print(f"model net sum {d.model_net.sum():.0f} ({d.model_net.mean():.1f}/trade) | live net sum {d.live_net.sum():.0f} ({d.live_net.mean():.1f}/trade) | gap cost at $2/pt sum {2*d.gap_pts.sum():.0f} ({2*d.gap_pts.mean():.1f}/trade)")
        d['diff'] = d.live_net - d.model_net
        print('live minus model per trade:', q(d['diff'])); print('corr(live-model, -2*gap)', round(np.corrcoef(d['diff'], -2 * d.gap_pts)[0, 1], 3))
        print('by broke flag:'); print(d.groupby('broke').agg(n=('gap_pts', 'size'), gap=('gap_pts', 'mean'), lat=('fire_to_submit', 'median'), model=('model_net', 'mean'), live=('live_net', 'mean')).round(2).to_string())
        print('by direction:'); print(d.groupby('direction').agg(n=('gap_pts', 'size'), gap=('gap_pts', 'mean'), model=('model_net', 'sum'), live=('live_net', 'sum')).round(1).to_string())
        print('by date:'); print(d.groupby('trade_date').agg(n=('gap_pts', 'size'), gap=('gap_pts', 'mean'), lat=('fire_to_submit', 'median'), model=('model_net', 'sum'), live=('live_net', 'sum')).round(1).to_string())
        print('risk_points:', q(d.risk_points), '| gap as share of risk, mean', round((d.gap_pts / d.risk_points).mean(), 2))
        print('worst 6 gaps:'); print(d.sort_values('gap_pts', ascending=False).head(6)[['id', 'trade_date', 'direction', 'fire_to_submit', 'gap_pts', 'risk_points', 'model_net', 'live_net', 'broke']].to_string(index=False))
        print('trimmed (drop 3 worst + 3 best gaps) mean gap', round(d.gap_pts.sort_values().iloc[3:-3].mean(), 2))
    else:
        print('by track:'); print(d.groupby('track').agg(n=('gap_pts', 'size'), gap=('gap_pts', 'mean'), gabs=('gap_pts', lambda x: x.abs().mean()), lat=('fire_to_submit', 'median'), dur=('dur', 'median'), model=('net_stop25', 'sum'), broker=('broker_pnl', 'sum')).round(2).to_string())
