import React, { useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { AlertTriangle, CheckCircle2, Clock3, RefreshCw, Send } from 'lucide-react';
import './styles.css';

const API_BASE = import.meta.env.VITE_API_BASE ?? '';
const categories = ['Database failover', 'Cache saturation', 'Queue backlog', 'Deployment regression', 'Network partition'];

function App() {
  const [incidents, setIncidents] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  async function loadIncidents() {
    setError('');
    const response = await fetch(`${API_BASE}/api/incidents`);
    if (!response.ok) throw new Error('Failed to load incidents');
    const data = await response.json();
    setIncidents(data);
    if (!selectedId && data.length) setSelectedId(data[0].id);
  }

  async function loadDetail(id) {
    if (!id) return;
    setLoading(true);
    try {
      const response = await fetch(`${API_BASE}/api/incidents/${id}`);
      if (!response.ok) throw new Error('Failed to load incident detail');
      setDetail(await response.json());
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadIncidents().catch((err) => setError(err.message));
    const timer = setInterval(() => loadIncidents().catch((err) => setError(err.message)), 3000);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    loadDetail(selectedId);
  }, [selectedId]);

  const selected = useMemo(() => detail?.incident, [detail]);

  return (
    <main className="shell">
      <aside className="sidebar">
        <div className="brand">
          <AlertTriangle size={22} />
          <div>
            <h1>IMS</h1>
            <span>Incident response console</span>
          </div>
        </div>
        <button className="refresh" onClick={() => loadIncidents().catch((err) => setError(err.message))}>
          <RefreshCw size={16} /> Refresh
        </button>
        <section className="incident-list">
          {incidents.map((incident) => (
            <button
              className={`incident-row ${selectedId === incident.id ? 'active' : ''}`}
              key={incident.id}
              onClick={() => setSelectedId(incident.id)}
            >
              <span className={`badge ${incident.severity}`}>{incident.severity}</span>
              <span className="row-main">
                <strong>{incident.component_id}</strong>
                <small>{incident.status} · {incident.signal_count} signals</small>
              </span>
            </button>
          ))}
          {!incidents.length && <p className="empty">No active incidents.</p>}
        </section>
      </aside>

      <section className="content">
        {error && <div className="error">{error}</div>}
        {loading && <div className="loading">Loading incident...</div>}
        {selected && (
          <>
            <header className="detail-header">
              <div>
                <span className={`badge ${selected.severity}`}>{selected.severity}</span>
                <h2>{selected.component_id}</h2>
                <p>{selected.component_type} · {selected.status}</p>
              </div>
              <StatusActions incident={selected} onChanged={() => { loadIncidents(); loadDetail(selected.id); }} />
            </header>

            <div className="stats">
              <Stat icon={<Clock3 size={18} />} label="Started" value={new Date(selected.start_time).toLocaleString()} />
              <Stat icon={<Send size={18} />} label="Signals" value={selected.signal_count} />
              <Stat icon={<CheckCircle2 size={18} />} label="MTTR" value={selected.mttr_seconds ? `${Math.round(selected.mttr_seconds / 60)} min` : 'Open'} />
            </div>

            <div className="columns">
              <section className="panel">
                <h3>Raw Signals</h3>
                <div className="signals">
                  {detail.raw_signals.map((signal) => (
                    <article key={signal._id} className="signal">
                      <strong>{signal.message}</strong>
                      <small>{new Date(signal.timestamp).toLocaleString()}</small>
                      <pre>{JSON.stringify(signal.payload, null, 2)}</pre>
                    </article>
                  ))}
                </div>
              </section>
              <RcaPanel incident={selected} onClosed={() => { loadIncidents(); loadDetail(selected.id); }} />
            </div>
          </>
        )}
      </section>
    </main>
  );
}

function Stat({ icon, label, value }) {
  return <div className="stat">{icon}<span>{label}</span><strong>{value}</strong></div>;
}

function StatusActions({ incident, onChanged }) {
  const next = incident.status === 'OPEN' ? 'INVESTIGATING' : incident.status === 'INVESTIGATING' ? 'RESOLVED' : null;
  if (!next) return null;
  async function update() {
    await fetch(`${API_BASE}/api/incidents/${incident.id}/status`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status: next })
    });
    onChanged();
  }
  return <button className="primary" onClick={update}>{next}</button>;
}

function RcaPanel({ incident, onClosed }) {
  const [form, setForm] = useState({
    start_time: toLocalInput(incident.start_time),
    end_time: toLocalInput(new Date().toISOString()),
    root_cause_category: categories[0],
    fix_applied: '',
    prevention_steps: ''
  });
  const [message, setMessage] = useState('');

  useEffect(() => {
    setForm((current) => ({ ...current, start_time: toLocalInput(incident.start_time) }));
  }, [incident.id]);

  async function closeIncident(event) {
    event.preventDefault();
    setMessage('');
    const response = await fetch(`${API_BASE}/api/incidents/${incident.id}/status`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        status: 'CLOSED',
        rca: {
          ...form,
          start_time: new Date(form.start_time).toISOString(),
          end_time: new Date(form.end_time).toISOString()
        }
      })
    });
    if (!response.ok) {
      const body = await response.json();
      setMessage(body.detail || 'Unable to close incident');
      return;
    }
    setMessage('Incident closed with RCA');
    onClosed();
  }

  return (
    <section className="panel">
      <h3>Root Cause Analysis</h3>
      <form className="rca" onSubmit={closeIncident}>
        <label>Incident Start<input type="datetime-local" value={form.start_time} onChange={(e) => setForm({ ...form, start_time: e.target.value })} /></label>
        <label>Incident End<input type="datetime-local" value={form.end_time} onChange={(e) => setForm({ ...form, end_time: e.target.value })} /></label>
        <label>Category<select value={form.root_cause_category} onChange={(e) => setForm({ ...form, root_cause_category: e.target.value })}>{categories.map((item) => <option key={item}>{item}</option>)}</select></label>
        <label>Fix Applied<textarea required minLength="10" value={form.fix_applied} onChange={(e) => setForm({ ...form, fix_applied: e.target.value })} /></label>
        <label>Prevention Steps<textarea required minLength="10" value={form.prevention_steps} onChange={(e) => setForm({ ...form, prevention_steps: e.target.value })} /></label>
        <button className="danger" type="submit" disabled={incident.status !== 'RESOLVED'}>Close With RCA</button>
        {message && <p className="form-message">{message}</p>}
      </form>
    </section>
  );
}

function toLocalInput(value) {
  const date = new Date(value);
  date.setMinutes(date.getMinutes() - date.getTimezoneOffset());
  return date.toISOString().slice(0, 16);
}

createRoot(document.getElementById('root')).render(<App />);
