"""A24-C / A27-C (prereg 2026-11-12): re-run the ES_SHARED / NQ_ONLY study (A24, explore) and the NQ_ONLY small-thrust fade (A27, 2026-06-15..10-09) with the CAUSAL thrust size (es_shared.zmove_causal; the original
zmove reads up to 59 s after the signal). Calls the original collect() / report() unchanged with es_shared.zmove replaced. Usage: ulimit -v 5500000; ./venv/bin/python3 scripts/fable_review_20261112/es_labels_causal_rerun.py <a24|a27>"""
import os, sys, subprocess
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in ('scripts/vacuum_sim', 'scripts/fable_review_20261111', 'scripts/fable_review_20261112'): sys.path.insert(0, os.path.join(ROOT, p))
import es_shared as ESM
OUT = os.path.join(ROOT, 'scratch', 'fable_review_20261112')
LOOK = {'a24': ('fable_review_es_shared_20261112', '2023-04..2025-05-16 explore', 'A24-C ES_SHARED vs NQ_ONLY with the causal thrust size (lookahead fixed)', 'fable_es_shared_thrust_20261112', 1),
        'a27': ('fable_review_nq_only_fade_20261112', '2026-06-15..2026-10-09', 'A27-C NQ_ONLY small-thrust fade with the causal thrust size (lookahead fixed)', 'fable_nq_only_fade_20261112', 2)}
which = sys.argv[1]; fam, win, lab, slug, tests = LOOK[which]
js = "import('./scripts/lib/look_ledger.mjs').then(async (m) => { const id = await m.logLook({ family: '%s', dataWindow: '%s', kind: 'EXPLORE', tests: %d, label: '%s', script: 'scripts/fable_review_20261112/es_labels_causal_rerun.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md#A24-C', claimSlug: '%s', ref: '%s_causal_rerun_20261112' }); console.log('look logged: ' + id); process.exit(0); })" % (fam, win, tests, lab, slug, which)
r = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True); print(r.stdout.strip().split('\n')[-1] if r.returncode == 0 else 'LOOK LOG FAILED: ' + r.stderr[-300:]); assert r.returncode == 0
ESM.zmove = ESM.zmove_causal; print('zmove replaced by zmove_causal for this run')
if which == 'a24':
    D, drop = ESM.collect(True); D.to_csv(os.path.join(OUT, 'es_shared_events_causal.csv'), index=False); ESM.report(D, drop)
else:
    import nq_only_fade as NF
    D, dr, u, sk = NF.collect(True); D.to_csv(os.path.join(OUT, 'nq_only_fade_events_causal.csv'), index=False); NF.report(D, dr, u, sk)
