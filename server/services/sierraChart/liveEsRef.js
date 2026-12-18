// Live ES reference price for MES seats, from the traded front-month contract's Sierra .scid tail (scripts/edge_plan/oob_orb_live.py ref-es, which streams
// the file tail in small chunks, hr-028). Shared so every MES seat prices on the contract it trades (cv-079). Added 2026-12-17 after edge machine layer B
// found the vol-control MES seat pricing on the stitched back-adjusted research store (stale by a session and on a shifted basis: 12-15 trigger 7014 vs
// ESH27 6987.25; decision vol_control_mes_trigger_basis_20261217, user 'Yes fix mes'). oobOrbOrders.js has its own copy of the same call (not changed here).
import { execFile } from 'child_process';
import path from 'path';
import { promisify } from 'util';
import { fileURLToPath } from 'url';
import { scidContractCode } from './contractSymbol.js';

const execFileAsync = promisify(execFile);
const REPO_ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', '..', '..');
const READER_PY = path.join(REPO_ROOT, 'scripts', 'edge_plan', 'oob_orb_live.py');
const PYTHON_BIN = path.join(REPO_ROOT, 'scratch', '.venv', 'bin', 'python');

/** Pure: accept a reader result only if it is ok, on the expected contract, fresh and a positive price. Returns the close or null (fail closed). */
export function acceptEsRef(ref, { contract, maxAgeSec }) {
  if (!ref || ref.ok !== true) return null;
  if (contract && ref.contract !== contract) return null;                       // never price on another contract (the roll-week lesson)
  const age = Number(ref.age_sec), c = Number(ref.close);
  if (ref.age_sec == null || !Number.isFinite(age) || age < 0 || age > maxAgeSec) return null;
  return Number.isFinite(c) && c > 0 ? c : null;                                // Number(null) is 0: a missing price is refused
}

/** The live ES close of the front-month contract for `dateStr` (ET session date), or null. `run` is injectable for tests. */
export async function liveEsClose(dateStr, { maxAgeSec = 120, run = execFileAsync } = {}) {
  const contract = scidContractCode('ES', dateStr);
  try {
    const { stdout } = await run(PYTHON_BIN, ['-I', '-W', 'ignore', READER_PY, 'ref-es', '--contract', contract], { cwd: REPO_ROOT, timeout: 10000 });
    return acceptEsRef(JSON.parse(String(stdout).trim().split('\n').pop() || '{}'), { contract, maxAgeSec });
  } catch { return null; }
}
