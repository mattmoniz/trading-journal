// Owns the ONE long-lived Python regime sidecar (scripts/regime_live/regime_sidecar.py) that answers the L1 Sim1 gate
// (server/services/expansionFadeGate.js): the causal va_ib regime at a fire, from the shared research function
// (scripts/fire_sim/va_ib_regime.py, hr-022). Read-only (SELECTs only). Started only when SIM1_EXPANSION_FADE_GATE=true or ODTE_EXPANSION_ONLY_GATE=true;
// if it is down the gate FAILS OPEN (trades go ahead). Supervision: server/lib/pythonService.js.
import { createPythonService } from '../lib/pythonService.js';
import { REGIME_SIDECAR_PORT, isExpansionFadeGateEnabled } from './expansionFadeGate.js';
import { isOdteRegimeGateEnabled } from './odteRegimeGate.js';

const svc = createPythonService({ name: 'regimeServiceManager', script: 'scripts/regime_live/regime_sidecar.py', port: REGIME_SIDECAR_PORT, logPrefix: '[regime-live' });
export function startRegimeService() {
  if (!isExpansionFadeGateEnabled() && !isOdteRegimeGateEnabled()) return false;   // L1 gate or the ODTE regime gate (2026-11-29)
  svc.start();
  return true;
}
export const stopRegimeService = svc.stop;
export const getRegimeServiceStatus = svc.status;
