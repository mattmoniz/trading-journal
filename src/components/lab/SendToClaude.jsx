import React, { useState } from 'react';
import { API_URL } from '../../constants/api.js';
import { MC, cardBox, smallText, CardHead } from '../dashboard/MonitorPrimitives.jsx';

// "Ask Claude to test an idea" (Research Lab P2, design v2 section 5.8). POST /api/lab/request writes the request to
// scratch/lab/requests/ and raises an OPEN_DECISION that Claude sees at the start of the next session; Claude then drafts a proper
// pre-registered test (family, window, power, placebo) and checks with the user before any look. Nothing runs from here.
export default function SendToClaude({ prefill = null }) {
  const [question, setQuestion] = useState(prefill?.question || '');
  const [details, setDetails] = useState(prefill?.details || '');
  const [state, setState] = useState({ busy: false, msg: null, err: null });

  async function send() {
    setState({ busy: true, msg: null, err: null });
    try {
      const r = await fetch(`${API_URL}/lab/request`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, cache: 'no-store',
        body: JSON.stringify({ question, details, source: prefill?.source || 'lab-hub', config: prefill?.config || null }),
      });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(j.error || (r.status === 404 ? 'not live yet: needs a server restart' : `HTTP ${r.status}`));
      setState({ busy: false, msg: j.message, err: null });
      setQuestion(''); setDetails('');
    } catch (e) {
      setState({ busy: false, msg: null, err: e.message });
    }
  }

  const box = { width: '100%', boxSizing: 'border-box', fontSize: 14, padding: '8px 10px', borderRadius: 8, border: '1px solid rgba(148,163,184,0.3)', background: 'rgba(15,23,42,0.85)', color: MC.text, fontFamily: 'inherit' };
  return (
    <div style={cardBox}>
      <CardHead title="Ask Claude to test an idea" status="becomes a proper pre-registered test" />
      <textarea value={question} onChange={(e) => setQuestion(e.target.value)} rows={2} placeholder="Your question, e.g. Do Globex fades work better when the daily lean agrees?" aria-label="Your question" style={box} />
      <textarea value={details} onChange={(e) => setDetails(e.target.value)} rows={2} placeholder="Optional: what you noticed, which market / session / setups" aria-label="Details" style={{ ...box, marginTop: 6 }} />
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginTop: 8, flexWrap: 'wrap' }}>
        <button type="button" disabled={state.busy || question.trim().length < 10} onClick={send}
          style={{ minHeight: 38, padding: '4px 14px', borderRadius: 8, fontWeight: 700, fontSize: 13, cursor: 'pointer', color: MC.text, background: 'rgba(20,184,166,0.2)', border: '1px solid rgba(20,184,166,0.55)', opacity: state.busy || question.trim().length < 10 ? 0.5 : 1 }}>
          {state.busy ? 'Sending…' : 'Send to Claude'}
        </button>
        {state.msg && <span style={{ fontSize: 13, color: MC.green }}>{state.msg}</span>}
        {state.err && <span style={{ fontSize: 13, color: MC.red }}>Not sent: {state.err}</span>}
      </div>
      <div style={{ ...smallText, marginTop: 6 }}>
        Claude sees it at the start of the next session, writes the test plan (what counts as a pass, which data, the luck check) and asks you
        before using any held-back data. Nothing is run or changed from here.
      </div>
    </div>
  );
}
