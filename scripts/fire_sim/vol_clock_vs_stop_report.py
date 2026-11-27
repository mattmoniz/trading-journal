"""Markdown report writer for J126 (Volatility Clock vs Stop: Replace or Widen)."""
import os


def write_markdown_report(p, out_md_path):
    par = p['parity']
    arms = p['fixed_b0']['arms']
    cas = p['cascade_b0']['arms']
    wf = p['walk_forward']
    tell = p['amt_tell_separate']

    a0 = arms['A0']
    a1 = arms['A1']
    a2 = arms['A2']
    a2b = arms['A2b']

    # Plain-English headline first
    best_stop_mod = max(
        [arms[c] for c in ('A2', 'A2b', 'A3_15X', 'A3_20X', 'A4_K10', 'A4_K20')],
        key=lambda x: x['delta_vs_a0'],
    )
    can_replace = any(
        arms[c]['verdict_h2'] == 'WORKS'
        for c in ('A2', 'A2b', 'A3_15X', 'A3_20X', 'A4_K10', 'A4_K20')
    )
    headline_ans = 'YES' if can_replace else 'NO'

    lines = [
        '# J126: Can the Volatility Clock Replace or Widen the Stop?',
        '',
        '## Plain-English Answer',
        '',
        f"**Does the volatility clock work as a stop replacement or stop widener? {headline_ans}.**  ",
        f"- **Baseline (`A0`, current stop + target + expiry, non-`AMT_TELL` B0, N={a0['trades']} trades):** "
        f"net `${a0['net']:+,.2f}`, max trailing DD `${a0['max_trailing_dd']:,.2f}`, worst trade `${a0['worst_trade']['pnl']:+,.2f}`, "
        f"prop eval `{a0['prop_eval']['passes']}` passes / `{a0['prop_eval']['busts']}` busts.",
        f"- **Add-on (`A1`, current stop + `B_K20_M010` clock):** "
        f"net `${a1['net']:+,.2f}` (`${a1['delta_vs_a0']:+,.2f}` vs `A0`), max trailing DD `${a1['max_trailing_dd']:,.2f}` (`${a1['dd_diff_vs_a0']:+,.2f}` vs `A0`), "
        f"worst trade `${a1['worst_trade']['pnl']:+,.2f}`, prop eval `{a1['prop_eval']['passes']}` passes / `{a1['prop_eval']['busts']}` busts (`{a1['verdict_h2']}`).",
        f"- **No Stop (`A2`, clock is the only loss exit):** "
        f"net `${a2['net']:+,.2f}` (`${a2['delta_vs_a0']:+,.2f}` vs `A0`), max trailing DD `${a2['max_trailing_dd']:,.2f}` (`${a2['dd_diff_vs_a0']:+,.2f}`), "
        f"worst single trade `${a2['worst_trade']['pnl']:+,.2f}`, p95 loss `${a2['p95_loss']:,.2f}`, "
        f"prop eval `{a2['prop_eval']['passes']}` passes / `{a2['prop_eval']['busts']}` busts (`{a2['verdict_h2']}`).",
        f"- **No Stop + 3x Backstop (`A2b`):** "
        f"net `${a2b['net']:+,.2f}` (`${a2b['delta_vs_a0']:+,.2f}` vs `A0`), max trailing DD `${a2b['max_trailing_dd']:,.2f}` (`${a2b['dd_diff_vs_a0']:+,.2f}`), "
        f"worst single trade `${a2b['worst_trade']['pnl']:+,.2f}`, p95 loss `${a2b['p95_loss']:,.2f}`, "
        f"prop eval `{a2b['prop_eval']['passes']}` passes / `{a2b['prop_eval']['busts']}` busts (`{a2b['verdict_h2']}`).",
        f"- **Best stop-modified arm on full-window net (`{best_stop_mod['code']}`):** "
        f"net `${best_stop_mod['net']:+,.2f}` (`${best_stop_mod['delta_vs_a0']:+,.2f}` vs `A0`, `${best_stop_mod['delta_vs_a1']:+,.2f}` vs `A1`), "
        f"max DD `${best_stop_mod['max_trailing_dd']:,.2f}` (`${best_stop_mod['dd_diff_vs_a0']:+,.2f}`), "
        f"worst trade `${best_stop_mod['worst_trade']['pnl']:+,.2f}`, verdict **`{best_stop_mod['verdict_h2']}`**.",
        '',
        f"**Window:** `{p['window']}` (`{par['sessions']}` sessions, `{par['clean_pool_rows']}` clean non-blind fires, `B0` `{par['b0_trades']}` trades / non-TELL `{a0['trades']}` trades)  ",
        f"**Prereg / Look:** [{p['prereg']}](../{p['prereg']}) · Look `#{p['look_id']}` (`{p['look_family']}`, `7` candidate arms) · Register row `197`  ",
        f"**Parity Check:** B0 vs `tournament.simulate_book`: `{par['b0_mismatches']}` mismatches; "
        f"`A1` Cascade-B0 vs J115: `{par['j115_a1_cascade_exits']}` exits (J115 `45`), delta `${par['j115_a1_cascade_delta']:+.2f}` (J115 `+$4,280.00`), "
        f"DD diff `${par['j115_a1_cascade_dd_diff']:+.2f}` (J115 `-$3,611.00`); "
        f"`A1` Fixed-B0 vs J116: `{par['j116_a1_fixed_exits']}` exits (J116 `44`), delta `${par['j116_a1_fixed_delta']:+.2f}` (J116 `+$4,099.00`).",
        '',
        '## 1. Fixed-B0 Primary Table (Same Population Across All Arms, `AMT_TELL` Excluded)',
        '',
        '| Arm | Trades | Net ($) | vs A0 ($) | vs A1 ($) | Max DD ($) | DD vs A0 ($) | Worst Trade ($) | p95 Loss ($) | Prop Net / DD / Pass-Bust | H1 vs A0 ($) | H2 vs A0 ($) | H2 CI80 | H2 JK | Holm p(7) | RTH / GLX vs A0 ($) | Verdict |',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---|---:|---:|---|---|',
    ]

    for code in p['arm_order']:
        r = arms[code]
        pe = r['prop_eval']
        lines.append(
            f"| `{code}` | {r['trades']} | ${r['net']:+,.2f} | ${r['delta_vs_a0']:+,.2f} | ${r['delta_vs_a1']:+,.2f} | "
            f"${r['max_trailing_dd']:,.2f} | ${r['dd_diff_vs_a0']:+,.2f} | ${r['worst_trade']['pnl']:+,.2f} | "
            f"${r['p95_loss']:,.2f} | ${pe['net']:+,.0f} / ${pe['max_trailing_dd']:,.0f} / {pe['passes']}P-{pe['busts']}B | "
            f"${r['h1']['delta']:+,.2f} | ${r['h2']['delta']:+,.2f} | {r['h2']['ci80']} | {r['h2']['jackknife_delta']} | "
            f"{r['p_holm_7'] if r['p_holm_7'] is not None else '-'} | ${r['rth']['delta']:+,.2f} / ${r['glx']['delta']:+,.2f} | **{r['verdict_h2']}** |"
        )

    lines.extend([
        '',
        '## 2. Tail-Risk, Winners Cut / Losers Saved & Clock Exits (Fixed-B0)',
        '',
        '| Arm | Overall W-Hurt (Lost$) / L-Helped (Saved$) vs A0 | Losses >$500 / >$1k | p99 Loss ($) | Clock Exits (H1/H2) | Clock W-Cut / L-Saved (vs Pre-Stop) | Matched Placebo H2 Pct (Med $) | Placebo DD Pct (Med $) |',
        '|---|---|---:|---:|---|---:|---|---|',
    ])

    for code in p['arm_order']:
        r = arms[code]
        tc = r['trade_changes_vs_a0']
        ce = r['clock_stats']
        pl = r['placebo']
        pl_s = f"{pl['h2_rule_pct']}% (${pl['h2_median_delta']:+.2f})" if pl else '-'
        dd_s = f"{pl['all_dd_better_pct']}% (${pl['all_median_dd_diff']:+.2f})" if pl else '-'
        lines.append(
            f"| `{code}` | {tc['a0_winners_hurt_n']} (-${tc['a0_winners_hurt_cost']:,.0f}) / {tc['a0_losers_helped_n']} (+${tc['a0_losers_helped_gain']:,.0f}) "
            f"[saved-to-win: {tc['a0_losers_turned_win_n']}, W->L: {tc['a0_winners_turned_loss_n']}] | "
            f"{r['tail']['loss_gt_500']} / {r['tail']['loss_gt_1000']} | ${r['tail']['p99_loss']:,.2f} | "
            f"{ce['total']} ({ce['h1']}/{ce['h2']}) | {ce['winners_cut']} / {ce['losers_saved']} (${ce['delta_vs_preclock']:+,.0f}) | "
            f"{pl_s} | {dd_s} |"
        )

    lines.extend([
        '',
        '## 2b. Stop-Change vs Clock-Exit Decomposition & Monthly / MAE Check (Fixed-B0)',
        '',
        '| Arm | Total vs A0 ($) | Stop Part (H1 / H2) | Clock Part (H1 / H2) | Jul / Aug / Sep / Oct / Nov ($) | Max MAE ($) | MAE >$1k / >$2k |',
        '|---|---:|---|---|---|---:|---:|',
    ])
    for code in p['arm_order']:
        r = arms[code]
        dc = r['decomp']
        md = dc['monthly_delta_vs_a0']
        mo_s = ' / '.join(f"${md.get(m, 0.0):+,.0f}" for m in sorted(md.keys()))
        lines.append(
            f"| `{code}` | ${r['delta_vs_a0']:+,.2f} | ${dc['stop_delta_all']:+,.0f} (${dc['stop_delta_h1']:+,.0f} / ${dc['stop_delta_h2']:+,.0f}) | "
            f"${dc['clock_delta_all']:+,.0f} (${dc['clock_delta_h1']:+,.0f} / ${dc['clock_delta_h2']:+,.0f}) | "
            f"{mo_s} | ${dc['max_mae_usd']:,.0f} | {dc['mae_gt_1000']} / {dc['mae_gt_2000']} |"
        )

    lines.extend([
        '',
        '## 3. Walk-Forward (`H1`-Only Selection -> Frozen `H2`)',
        '',
        '| Selection Scope | H1 Pick | H1 Delta vs A0 ($) | H2 Delta vs A0 ($) | H2 CI80 | H2 JK | H2 Verdict |',
        '|---|---|---:|---:|---|---:|---|',
    ])
    for k_wf, obj in wf.items():
        lines.append(
            f"| `{k_wf}` | `{obj['picked_code']}` | ${obj['h1_delta']:+,.2f} | ${obj['h2_delta']:+,.2f} | "
            f"{obj['h2_ci80']} | {obj['h2_jackknife_delta']} | **{obj['verdict_h2']}** |"
        )

    lines.extend([
        '',
        '## 4. Cascade-B0 Book Replay (`TITE.simulate_book_landmark` with `$1k DLL` & `OFF_FOR_DAY`)',
        '',
        '| Arm | Trades | Net ($) | vs A0 ($) | Max DD ($) | DD vs A0 ($) | Worst Trade ($) | p95 Loss ($) | Prop Net / DD / Pass-Bust | H1 / H2 vs A0 ($) |',
        '|---|---:|---:|---:|---:|---:|---:|---:|---|---|',
    ])
    for code in p['arm_order']:
        r = cas[code]
        pe = r['prop_eval']
        lines.append(
            f"| `{code}` | {r['trades']} | ${r['net']:+,.2f} | ${r['delta_vs_a0']:+,.2f} | "
            f"${r['max_trailing_dd']:,.2f} | ${r['dd_diff_vs_a0']:+,.2f} | ${r['worst_trade']['pnl']:+,.2f} | "
            f"${r['p95_loss']:,.2f} | ${pe['net']:+,.0f} / ${pe['max_trailing_dd']:,.0f} / {pe['passes']}P-{pe['busts']}B | "
            f"${r['h1']['delta']:+,.2f} / ${r['h2']['delta']:+,.2f} |"
        )

    lines.extend([
        '',
        '## 5. Per-Family Breakdown (`N >= 20` on Fixed-B0)',
        '',
        '| Family | N | A0 Net ($) | A1 vs A0 ($) | A2 vs A0 ($) | A2b vs A0 ($) | A3_15X vs A0 ($) | A3_20X vs A0 ($) | A4_K10 vs A0 ($) | A4_K20 vs A0 ($) |',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|',
    ])
    for row in p['family_breakdown_ge20']:
        vals = ' | '.join(f"${row['deltas'][c]:+,.2f}" for c in p['arm_order'][1:])
        lines.append(f"| `{row['family']}` | {row['n']} | ${row['a0_net']:+,.2f} | {vals} |")

    lines.extend([
        '',
        '## 6. `AMT_TELL` Separate Report (Strictly Excluded From Pooled Arms)',
        '',
        f"- **B0 `AMT_TELL` Trades:** N = `{tell['n']}` ({'N >= 20' if tell['n'] >= 20 else 'thin sample N < 20 — directional only'})",
        f"- **Frozen (`A0`):** Net `${tell['frozen_net']:+,.2f}`, Worst `${tell['frozen_worst']:+,.2f}`, p95 Loss `${tell['frozen_p95_loss']:,.2f}`",
    ])
    for code, tv in tell.get('arms', {}).items():
        lines.append(
            f"- **`{code}` applied to `AMT_TELL` separately:** Net `${tv['net']:+,.2f}` (vs frozen `${tv['delta_vs_a0']:+,.2f}`), "
            f"Worst `${tv['worst']:+,.2f}`, Clock exits `{tv['clock_exits']}`"
        )

    os.makedirs(os.path.dirname(out_md_path), exist_ok=True)
    with open(out_md_path, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines) + '\n')
