// Shared exit-model classifier (one copy, hr-022 / cv-079): fire_sim's extract_fires.mjs (the replay) and the live
// L1 expansion-fade gate (server/services/expansionFadeGate.js) both classify a setup row with this function, so the
// gate and the B0 replay always agree on which fires are STOP_TARGET_EXPIRY fades. Moved verbatim from
// scripts/fire_sim/extract_fires.mjs on 2026-11-27. (scripts/fire_sim/live_gap.mjs keeps its own, different taxonomy.)
export function classifySimExitModel(r) {
  const st = String(r.setup_type);
  if (st.startsWith('POC_ROTATION_JOIN') || st.startsWith('IB_LOW_PNR') || st.startsWith('OVERNIGHT_ORDERFLOW_') || st.startsWith('ODTE_ORB_') || st.startsWith('GRIND_UP_')) {   // GRIND_UP_ (2026-11-30): catastrophic stop + 15:55 timeout
    return 'TIMED_STOP_EXPIRY';
  }
  if (st.startsWith('AMT_TELL_')) {
    // 2026-11-26: was TIMED_STOP_120M (a flat 120-min exit), which is not the live rule: the tell exits on its detector's own decision
    // (fade after the break / 120-min NO-BREAK timeout / 15:55 flatten), held to the close after a break. TELL_DETECTOR_EXIT exits at
    // tell_exit_at (the decision bar of the book the live order followed, amtTellOrders.syncExits parity), stop from the tick path.
    return 'TELL_DETECTOR_EXIT';
  }
  if (st.startsWith('VACUUM_EXP_')) {
    return 'TIMED_VOLBAR_30';
  }
  const num = (v) => (v == null || v === '' ? null : Number(v));
  const pad = num(r.price_at_detection), ezl = num(r.entry_zone_low), ezh = num(r.entry_zone_high), t1 = num(r.t1_level);
  const entryRef = (pad != null && Number.isFinite(pad))
    ? pad
    : (ezl != null && ezh != null && Number.isFinite(ezl) && Number.isFinite(ezh))
      ? (ezl + ezh) / 2.0
      : null;
  if (t1 != null && Number.isFinite(t1) && entryRef != null && Math.abs(t1 - entryRef) >= 1000) {
    return 'PLACEHOLDER_TARGET';
  }
  return 'STOP_TARGET_EXPIRY';
}
