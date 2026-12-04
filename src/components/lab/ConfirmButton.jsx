import React, { useState } from 'react';
import { API_URL } from '../../constants/api.js';
import { MC, smallText } from '../dashboard/MonitorPrimitives.jsx';

// CONFIRM (Research Lab P5, design v2 section 5.6): freezes a WORTH TESTING config and files it as a HIGH open decision. Nothing is spent
// here: Claude writes the one-shot test plan and runs it on held-back data (sealed year, or a forward tournament slot) only after the
// user's go in a session. The server refuses a near-identical config (same factor or a correlated one already filed for that domain).
export default function ConfirmButton({ kind, config, configHash, verdict, summary }) {
  const [st, setSt] = useState({ busy: false, msg: null, err: null });
  const allowed = verdict === 'WORTH TESTING';
  async function go() {
    setSt({ busy: true, msg: null, err: null });
    try {
      const r = await fetch(`${API_URL}/lab/confirm`, { method: 'POST', cache: 'no-store', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ kind, config, configHash, verdict, summary }) });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(j.error || (r.status === 404 ? 'not live yet: needs a server restart' : `HTTP ${r.status}`));
      setSt({ busy: false, msg: j.message, err: null });
    } catch (e) { setSt({ busy: false, msg: null, err: e.message }); }
  }
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
      <button type="button" onClick={go} disabled={!allowed || st.busy || !!st.msg}
        title={allowed ? 'Freeze this exact config and ask Claude to test it once on data the Lab has never shown' : 'Only a WORTH TESTING result can go to CONFIRM'}
        style={{ minHeight: 34, padding: '3px 12px', borderRadius: 8, fontSize: 12.5, fontWeight: 700, cursor: allowed ? 'pointer' : 'default',
          color: allowed ? MC.text : MC.muted, background: allowed ? 'rgba(34,197,94,0.18)' : 'transparent',
          border: `1px solid ${allowed ? 'rgba(34,197,94,0.55)' : 'rgba(148,163,184,0.3)'}`, opacity: allowed ? 1 : 0.6 }}>
        {st.busy ? 'Filing…' : 'CONFIRM on held-back data'}
      </button>
      {!allowed && <span style={smallText}>only for WORTH TESTING results</span>}
      {st.msg && <span style={{ fontSize: 13, color: MC.green }}>{st.msg}</span>}
      {st.err && <span style={{ fontSize: 13, color: MC.red }}>Not filed: {st.err}</span>}
    </div>
  );
}
