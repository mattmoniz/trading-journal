"""Pure column computation of the liquidity pull (formerly 'vacuum') day-structure log (amendment A17, docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md; migration scripts/migrate_vacuum_structure_20261111.mjs).
Used by BOTH scripts/vacuum_live/shadow.py (fill_structure) and scripts/vacuum_live/backfill_structure_20261111.py, so the live and the backfilled class columns are the same function (cv-077). Numpy only, no I/O, no DB.
Two-session trap: P arrays are the previous session + the current session joined by v2.continuous with bar times NOT offset; n0 = first index of the current session. Both functions take n0 and read only the current session.
No lookahead: class_columns reads bars up to a; outcome_columns reads the whole session and must only be called when the session has passed its flat limit (shadow.py checks that). The sh_* outcome is BLIND until the single read of A17: nothing here or in the monitor prints it."""
import os, sys, importlib.util
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PS = sys.modules.get('vac_period_structure')
if PS is None:
    _spec = importlib.util.spec_from_file_location('vac_period_structure', os.path.join(ROOT, 'scripts', 'vacuum_sim', 'period_structure.py')); PS = importlib.util.module_from_spec(_spec); sys.modules['vac_period_structure'] = PS; _spec.loader.exec_module(PS)
K = PS.K

def class_columns(en, h, l, c, n0, a, s, is_rth, X=None):
    """Class columns for a fire at bar index a (index into the joined arrays), direction s (+1 / -1). X = optional precomputed PS.session_ctx(en, h, l, c, n0) of the same arrays.
    Returns dict(otf_state, otf_class, side_class, ib_high, ib_low, sess_vwap): side_class is None on the Globex track, 'PRE_IB' when side_ctx has no complete IB yet, else WITH / COUNTER / MIDDLE on the signal close."""
    if X is None: X = PS.session_ctx(en, h, l, c, n0)
    st = int(X['st'][K][a]); out = dict(otf_state=st, otf_class=PS.otf_class(s, st), side_class=None, ib_high=None, ib_low=None, sess_vwap=None)
    if is_rth:
        sc = PS.side_ctx(en, h, l, c, a, n0)
        if sc is None: out['side_class'] = 'PRE_IB'
        else:
            ibh, ibl, vw = sc; out.update(side_class=PS.side_class(s, float(c[a]), ibh, ibl, vw), ib_high=round(ibh, 2), ib_low=round(ibl, 2), sess_vwap=round(vw, 2))
    return out

def outcome_columns(o, h, l, c, en, n0, a, s, sd, flat, X=None):
    """Structure-hold ("hang on") outcome of the A13 rule: entry = open of bar a + 1, initial stop = PS.struct_stop(entry, s, sd, q[a], lowP, highP), then PS.sim_ph with the period trail until the flat bar `flat`. sd = 2.5 * etr[a].
    Returns dict(sh_stop, sh_net, sh_exit_bar (exit index minus n0), sh_held_min (entry bar end to exit bar end), sh_stopped), or None when ei = a + 1 > flat (no entry before the flat time)."""
    ei = a + 1
    if ei > flat: return None
    if X is None: X = PS.session_ctx(en, h, l, c, n0)
    q, lowP, highP = X['q'], X['lowP'], X['highP']; entry = float(o[ei]); sp = PS.struct_stop(entry, s, sd, int(q[a]), lowP, highP)
    net, xt, stopped, _moved = PS.sim_ph(o, h, l, c, q, lowP, highP, ei, flat, s, sd, stop_px=sp)
    return dict(sh_stop=round(float(sp), 2), sh_net=round(float(net), 2), sh_exit_bar=int(xt - n0), sh_held_min=round(float(en[xt] - en[ei]) / 60.0, 1), sh_stopped=bool(stopped))
