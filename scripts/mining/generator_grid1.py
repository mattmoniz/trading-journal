#!/usr/bin/env python3
"""The miner's GRID 1 generator: a proven NQ day rule x another market x session (docs/EDGE_MINER_PROTOCOL_20261217.md section 3; build list section 12
item 1; edge machine build item 2b). OUTCOME-BLIND: it writes cards and runs the M1 blind gates only. No P&L, R, win rate, MFE or MAE is computed here.

What it does, in order (a run is refused at the first failure):
  0. Declares the WHOLE grid before anything is computed (section 3.1): every rule x market x session cell with its status. Cells already tested or
     already live are listed with the register row that tested them ('nothing twice', section 3.6); overnight cells of rules anchored to the cash open
     are recorded as not applicable (hr-002), never silently left out.
  1. Parity gate (section 7): the port tool (scratch/edge_plan/port_roster/port.py, row 678) must have reproduced NQ's own trade lists exactly
     (parity_NQ.json, shift_test.json) AFTER its last edit; otherwise the run stops.
  2. For each NEW cell: the port's blinded trade list (the live selection functions called unchanged on a flat copy, hr-022), then the causality
     lint (scripts/mining/causality_lint.py): card fields, tick grid (cv-142), and a TRUNCATION check on sampled real fires: the rule is re-run with
     every price from the entry bar on replaced by the entry bar's open, later days dropped; the same fire (side, entry, stop, target) must come back.
  3. Stage 1a dry check (scripts/mining/prescreen_gate.dry_check): fire rate per session, sessions needed to see the card's MDE.
  4. Cards -> scratch/mining/grid1_cards.json; scripts/mining/intake_cards.mjs adds them to mining_candidates (class C, section 3.9) and moves a card
     that passes every blind gate to DRY_OK. Nothing is screened on history here: an M3 screen needs a free paper slot (section 3.5).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/mining/generator_grid1.py run [--sample 25]"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
PORT_DIR = os.path.join(REPO, 'scratch', 'edge_plan', 'port_roster')
for _p in (HERE, PORT_DIR, os.path.join(REPO, 'scripts', 'statbook'), os.path.join(REPO, 'scripts', 'edge_plan'), os.path.join(REPO, 'scripts', 'quant')):
    sys.path.insert(0, _p)
import causality_lint as CL  # noqa: E402
import prescreen_gate as PG  # noqa: E402

OUT = os.path.join(REPO, 'scratch', 'mining'); os.makedirs(OUT, exist_ok=True)
CARDS = os.path.join(OUT, 'grid1_cards.json'); REPORT = os.path.join(REPO, 'reports', 'edge_machine', 'grid1_latest.json')
COHORT = '2027-Q1'
MDE_USD = PG.GROSS_FLOOR_USD['minute_bar']   # the smallest edge worth finding for a minute-bar clock rule = its own live cost floor (section 5.2)
# The micros the prop account may trade (memory: Lucid = MNQ / MES / M2K). $/pt and tick from server/config/instruments.js (MES, M2K), never typed twice:
INSTR = os.path.join(REPO, 'server', 'config', 'instruments.js')

RULES = {   # the four ported NQ rules: live / research source, what makes them a proven rule, how their exit is frozen
    'BREAK_RUN': dict(fn='break_run', module='scratch/edge_plan/port_roster/port.py', live='globex_break_run', seat='brk', rows='325 / 328',
                      reason='a first break of the overnight range or the first hour forces the side caught on the wrong side to cover (row 325)',
                      exit='target = the range width D beyond the entry, stop 0.25 D, out at the last cash bar', kind='range', anchored_cash=True),
    'STRONG_OPEN': dict(fn='strong_open', module='scratch/edge_plan/port_roster/port.py', live='opening_half_hour_vault', seat='so', rows='296 / 297',
                        reason='an extreme order-flow ratio in the first 29 minutes shows who is forced to keep buying / selling into the morning (row 296)',
                        exit='+/- 0.25 ADR20 first passage from the entry, else the clock exit', kind='clock', anchored_cash=True),
    'OOB_ORB': dict(fn='oob', module='scratch/edge_plan/port_roster/port.py', live='lean_test2', seat='oob', rows='479 / 508 / 684',
                    reason='an open outside yesterday\'s range, then a close outside the 30-minute range: the out-of-balance side is still being forced (row 479)',
                    exit='stop 1.0 x the opening range, target 2.0 x, out at 15:55', kind='range', anchored_cash=True),
    'GAP_REVERSAL': dict(fn='gap', module='scratch/edge_plan/port_roster/port.py', live='authors_gap_reversal', seat='gap', rows='519 / 521',
                         reason='a large overnight gap is partly unwound by the cash open\'s liquidity providers (Zarattini / Aziz / Barbon, row 519)',
                         exit='seat safety stop 0.75 ADR20, out at the clock', kind='clock', anchored_cash=True),
}
MARKETS = ('ES', 'RTY')
SESSIONS = ('RTH', 'GLOBEX')
# 'Nothing twice' (section 3.6): cells already tested on history or already trading. Each entry names the register row; grep-checked 2026-12-18.
DONE = {
    ('STRONG_OPEN', 'ES'): 'TESTED row 303 (one MES instead of one MNQ for the opening rule)',
    ('OOB_ORB', 'ES'): 'LIVE: the OOB seat\'s own MES fallback (oobOrbOrders.js, row 487-era build); its forward record is the test',
    ('GAP_REVERSAL', 'ES'): 'TESTED row 519 (MNQ and MES) + forward log row 520',
    ('GAP_REVERSAL', 'RTY'): 'TESTED row 523 (M2K)',
}
NOT_PORTED = {   # roster rules with no port function yet: listed so the grid is whole, not silently narrower
    'NOISE_BAND': 'TESTED row 500 (MES) and row 517 (M2K)',
    'CLOSE_RULE_VCC': 'ES is LIVE (the MES vol-control close seat); RTY: no port function yet (next build)',
}


def micro_spec(root):
    """$/pt and tick of the micro from instruments.js (MES for ES, M2K for RTY): read, not typed (hr-005)."""
    sym = dict(ES='MES', RTY='M2K')[root]; txt = open(INSTR).read()
    import re
    m = re.search(sym + r":\s*\{[^}]*dollarsPerPoint:\s*([0-9.]+),\s*tick:\s*([0-9.]+),\s*commissionPerRoundTrip:\s*([0-9.]+)", txt)
    assert m, f'{sym} not found in instruments.js'
    usd_pt, tick, comm = (float(x) for x in m.groups())
    return dict(micro=sym, usd_pt=usd_pt, tick=tick, comm=comm)


def load_port():
    """Import the port tool, add ES / RTY to its market table (cash hours 09:30-16:00 ET like NQ, so the clock shift is 0), and refuse if its NQ parity
    or shift self-test is older than its last edit."""
    import port as P
    for f in ('parity_NQ.json', 'shift_test.json'):
        assert os.path.getmtime(os.path.join(PORT_DIR, f)) > os.path.getmtime(os.path.join(PORT_DIR, 'port.py')), f'{f} is older than port.py: re-run port.py parity / shifttest first'
    par = json.load(open(os.path.join(PORT_DIR, 'parity_NQ.json'))); bad = [k for k, v in par.items() if isinstance(v, dict) and v.get('PARITY') is False]
    sh = json.load(open(os.path.join(PORT_DIR, 'shift_test.json'))); bad += [k for k, v in sh.items() if not v.get('PASS')]
    assert not bad, f'port parity not exact: {bad}'
    for r in MARKETS:
        s = micro_spec(r)
        P.SPEC[r] = dict(tick=s['tick'], open=570, close=960, cost_pts=s['comm'] / s['usd_pt'], usd_pt=s['usd_pt'], micro=s['micro'], data=os.path.join(REPO, 'scratch', 'quant', 'roll'))
    json.dump({'vault_before': {r: P.EXPLORE[0] for r in P.SPEC}}, open(P.MANIFEST, 'w'))   # the port's vault guard, now with ES / RTY at the same explore start
    return P, dict(parity=par, shift={k: v.get('PASS') for k, v in sh.items()})


def trade_list(P, rule, root):
    if rule == 'BREAK_RUN': return P.break_run(root)[0]
    if rule == 'STRONG_OPEN': return P.strong_open(root)[0]
    if rule == 'OOB_ORB': R, ok, _ = P.oob(root); return P.oob_list(root, ok)
    raise ValueError(rule)


def truncation_frame(P, rule, root, L, sample, seed=18):
    """Frame-level truncation (the lint's TRUNCATION idea for whole-frame functions): for sampled fires, every bar of the fire's day from the entry bar on
    becomes a flat bar at the ENTRY bar's open (timestamps kept, so session-completeness filters see the same bars), later days are dropped, earlier days
    are kept (the rule's 60-session readings and ADR20 need them). The fire must come back with the same side, entry, stop and target."""
    B = P.bars(root); keep = P._BARS[root]; t = P.SPEC[root]['tick']; probs = []; checked = 0
    pick = L.sample(min(sample, len(L)), random_state=seed) if len(L) else L
    days = np.sort(B.trade_date.unique())
    for _, f in pick.iterrows():
        d = np.datetime64(pd.Timestamp(f.trade_date)); i = int(np.searchsorted(days, d)); lo = days[max(0, i - 100)]
        C = B[(B.trade_date >= lo) & (B.trade_date <= d)].copy()
        after = (C.trade_date == d) & (C.ns >= int(f.entry_ns)); eo = C.loc[after, 'open'].iloc[0] if after.any() else None
        if eo is None: probs.append(f'{f.trade_date.date()}: entry bar missing'); continue
        for c in ('open', 'high', 'low', 'close'): C.loc[after, c] = eo
        P._BARS[root] = C.reset_index(drop=True)
        try: L2 = trade_list(P, rule, root)
        finally: P._BARS[root] = keep
        m = L2[(L2.trade_date == f.trade_date) & (L2.side == f.side) & (L2.entry_ns == f.entry_ns) & (L2.cell == f.cell)]   # cell too: an ON and an IB break can fire on the same bar (72 ES pairs; 12-18 the first run matched across cells)
        checked += 1
        if m.empty: probs.append(f'{f.trade_date.date()} side {f.side}: the fire is not made when prices from the entry bar on are hidden (peeks ahead)'); continue
        for v in ('entry_px', 'stop_px', 'target_px'):
            if not np.isclose(float(m[v].iloc[0]), float(f[v]), atol=t / 2, equal_nan=True):
                probs.append(f'{f.trade_date.date()}: {v} {f[v]} -> {m[v].iloc[0]} when later prices are hidden (the exit geometry peeks)')
    return dict(ok=not probs and checked > 0, checked=checked, problems=probs[:5])


def truncation_oob(P, root, sample, seed=18):
    """OOB works on day dicts (oob_minutes), so the lint's own day-level truncation() is used, exactly as scratch/edge_machine/lint_oob_check.py did on NQ."""
    import lean_test2 as LT2
    D, front, by_k = P.oob_minutes(root); a, b = (pd.Timestamp(x) for x in P.EXPLORE)
    f = front[(front.trade_date >= max(a, LT2.LO)) & (front.trade_date <= min(b, LT2.HI))].sample(frac=1.0, random_state=seed)
    def fire_fn(day):
        k, d = day['k'], day['d']; saved = D.get((k, d)); D[(k, d)] = day['bars']
        try:
            with P.patched(root): r = LT2.oob_day(D, by_k, k, d)
        finally: D[(k, d)] = saved
        return [dict(minute=r['fire_min'], side=r['dir'], entry=r['entry'])] if r['state'] == 'OK' else []
    days = []
    for d, k in zip(f.trade_date, f.contract):
        key = (k, pd.Timestamp(d))
        if key in D and fire_fn(dict(bars=D[key], k=k, d=pd.Timestamp(d))): days.append(dict(bars=D[key], k=k, d=pd.Timestamp(d)))
        if len(days) >= sample: break
    ok, pr = CL.truncation(fire_fn, days)
    return dict(ok=ok and len(days) > 0, checked=len(days), problems=pr[:5])


def card_for(rule, root, L, sessions_total):
    r = RULES[rule]; s = micro_spec(root)
    stop_pts = (L.entry_px - L.stop_px).abs(); tgt_pts = (L.target_px - L.entry_px).abs()
    sd_proxy = float(1.5 * stop_pts.median() * s['usd_pt']) if len(L) else None   # GEOMETRY ONLY: a bracket trade's spread is ~1.5x its stop (outcome-blind proxy)
    per = L.groupby(L.trade_date).size().reindex(pd.DatetimeIndex(sessions_total), fill_value=0).to_numpy() if len(L) else np.zeros(len(sessions_total))
    dry = PG.dry_check(per, mde_usd=MDE_USD, trade_sd_usd=sd_proxy or 80.0, payoff_shape='symmetric_or_right' if float(tgt_pts.median() or 0) >= float(stop_pts.median() or 1) else 'left')
    lint_card = dict(rule_module=r['module'], rule_function=r['fn'], walker='context_exits.walk', target_formula=r['exit'], unit='day',
                     entry_type='market', root=root, kind=r['kind'], live_import=None)   # kind 'range': a range break with no before-the-break readings (the 30-min rule is for readings)
    ok_card, card_probs = CL.card(lint_card, REPO)
    slug = f'g1_{rule.lower()}_{root.lower()}_rth'
    return dict(
        slug=slug, cohort=COHORT, prior_class='C', family='grid1_proven_rule_other_market', sign='both (the rule picks the side)',
        hypothesis=f"NQ's {rule} rule, unchanged, on 1 {s['micro']} in cash hours. Reason: {r['reason']}. Source rows {r['rows']}.",
        target=r['exit'], frozen_exit=dict(rule=r['exit'], target_pts=round(float(tgt_pts.median()), 4) if len(L) else None,
                                           stop_pts=round(float(stop_pts.median()), 4) if len(L) else None, median_of='trade geometry (prices), not outcomes'),
        sessions='RTH', roots=[root], mde_usd=MDE_USD, n_max_sessions=int((dry.get('n_max') or {}).get('n_max') or 250),
        kill_rule=f'PARKED at the session limit with "no edge of ${MDE_USD:.0f} a trade or more"; two powered nulls retire it (co-025)',
        next_step_tree=dict(confirm='an M3 history screen on the unread explore window (sections 5, 3.2-3.4) when a paper slot frees; a lead then paper-logs on 1 micro',
                            fail='PARKED with the MDE it could see; the NQ seat is unaffected', cont='wait at DRY_OK for a free slot (co-024 queue)'),
        m1=dict(fires=int(len(L)), sessions=int(len(sessions_total)), dry=dry, lint_card=dict(ok=ok_card, problems=card_probs),
                trade_sd_proxy_usd=sd_proxy, micro=s))


def run(sample=25):
    P, par = load_port(); grid = []; cards = []
    for rule in RULES:
        for root in MARKETS:
            for ses in SESSIONS:
                cell = dict(rule=rule, root=root, session=ses)
                if ses == 'GLOBEX' and RULES[rule]['anchored_cash']: cell['status'] = 'NOT_APPLICABLE: the rule is anchored to the cash open (hr-002, recorded)'
                elif (rule, root) in DONE: cell['status'] = DONE[(rule, root)]
                else: cell['status'] = 'NEW'
                grid.append(cell)
    for rule, why in NOT_PORTED.items(): grid.append(dict(rule=rule, root='ES/RTY', session='RTH', status=why))
    print(f'grid declared whole: {len(grid)} cells, {sum(c["status"] == "NEW" for c in grid)} new', flush=True)
    for c in [g for g in grid if g['status'] == 'NEW']:
        rule, root = c['rule'], c['root']
        L = trade_list(P, rule, root)
        assert not ({'gross', 'pts', 'code', 'ride', 'held', 'exit', 'usd'} & set(L.columns)), f'an outcome-like column in {rule} {root}'
        a, b = (pd.Timestamp(x) for x in P.EXPLORE); B = P.bars(root); sess = np.sort(B.trade_date.unique())
        if rule == 'OOB_ORB':
            import lean_test2 as LT2; a, b = max(a, LT2.LO), min(b, LT2.HI)
        sess = sess[(sess >= np.datetime64(a)) & (sess <= np.datetime64(b))]
        cd = card_for(rule, root, L, sess)
        prices = np.concatenate([L.entry_px.to_numpy(float), L.stop_px.to_numpy(float) if rule != 'STRONG_OPEN' else [], L.target_px.to_numpy(float) if rule != 'STRONG_OPEN' else []])
        ok_t, pr_t = CL.tick_grid(prices, root)
        tr = truncation_oob(P, root, sample) if rule == 'OOB_ORB' else truncation_frame(P, rule, root, L, sample)
        cd['m1'].update(tick=dict(ok=ok_t, problems=pr_t, note='strong open stop / target are entry +/- k x ADR20, unsnapped in the original (port.py docstring)' if rule == 'STRONG_OPEN' else ''),
                        truncation=tr)
        gates = dict(card=cd['m1']['lint_card']['ok'], tick=ok_t, truncation=tr['ok'], dry=cd['m1']['dry']['passed'])
        cd['m1']['gates'] = gates; cd['m1']['all_blind_gates_pass'] = all(gates.values())
        sb = L.groupby(['trade_date', 'side', 'entry_ns']).size(); cd['m1']['same_bar_pairs'] = int((sb > 1).sum())   # collapsed to one event at the M3 screen (cv-025)
        cards.append(cd)
        print(f"{rule} {root}: {len(L)} fires / {len(sess)} sessions; gates {gates}; dry reasons {cd['m1']['dry']['reasons']}", flush=True)
    rep = dict(generated_at=pd.Timestamp.now(tz='America/New_York').isoformat(timespec='seconds'), grid=grid, n_cells=len(grid),
               n_new=len(cards), port_parity=par, outcome_blind=True, explore_window=list(P.EXPLORE), mde_usd=MDE_USD,
               note='M1 only. No history screen: an M3 screen is charged and capped by free paper slots (section 3.5); the shuffle-of-the-whole-scan runs there.')
    json.dump(cards, open(CARDS, 'w'), indent=1, default=str)
    rep['cards'] = [dict(slug=c['slug'], gates=c['m1']['gates'], pass_all=c['m1']['all_blind_gates_pass'], fires=c['m1']['fires'],
                         fires_per_session=c['m1']['dry']['fires_per_session'], n_max=c['n_max_sessions'], dry_reasons=c['m1']['dry']['reasons']) for c in cards]
    os.makedirs(os.path.dirname(REPORT), exist_ok=True); json.dump(rep, open(REPORT, 'w'), indent=1, default=str)
    print(json.dumps(rep['cards'], indent=1, default=str))


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    n = int(sys.argv[sys.argv.index('--sample') + 1]) if '--sample' in sys.argv else 25
    if st == 'run': run(n)
    else: sys.exit(__doc__)
