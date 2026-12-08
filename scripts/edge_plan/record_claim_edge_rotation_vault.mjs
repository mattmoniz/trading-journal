// Row 383 REGISTRATION (2026-12-07): docs/EDGE_ROTATION_VAULT_PREREG_20261207.md.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'unchecked', status: 'PROVISIONAL', sourceDate: '2026-12-07', slug: 'edge_rotation_vault_20261207', sourceFile: 'scripts/edge_plan/edge_rotation_vault.py',
  claimText: "REGISTERED 2026-12-07, NOT RUN (row 383; the user's go: 'Go ahead, run it, design it ...'): row 381's two frozen switches (a rule's results come back after a better-than-usual day / week) taken ONCE to 2010-03-11..2016-09-08 across the library, every rule book rebuilt from bars by its own builder (2016-2025 parity first, look 1044). Two counted one-sided gaps, block bootstrap, Holm 0.05; HELD needs both halves below zero.",
  unblockCondition: 'The rule-book builder passes trade-for-trade parity on 2016-2025; the rebuilt books reproduce row 381; outside review of the code; then the one look.' });
console.log('claim recorded'); process.exit(0);
