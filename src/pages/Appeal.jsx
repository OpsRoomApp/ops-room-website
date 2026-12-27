import { useState } from 'react';
import SEO from '../components/SEO.jsx';
import './secondary-b.css';

const ACTION_TYPES = [
  { value: '', label: 'Unknown / Other' },
  { value: 'ban', label: 'Ban' },
  { value: 'timeout', label: 'Timeout' },
  { value: 'mute', label: 'Mute' },
  { value: 'warn', label: 'Warning' },
];

export default function Appeal() {
  const [form, setForm] = useState({ identity: '', action_type: '', statement: '' });
  const [errors, setErrors] = useState({});
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState(null); // { ok, message }
  const [serverError, setServerError] = useState('');

  const validate = () => {
    const next = {};
    if (!form.identity.trim()) next.identity = 'Please provide your Discord username or user ID.';
    if (form.statement.trim().length < 10) next.statement = 'Please describe your situation (minimum 10 characters).';
    setErrors(next);
    return Object.keys(next).length === 0;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setServerError('');
    if (!validate()) return;
    setSubmitting(true);
    try {
      const isId = /^\d{15,20}$/.test(form.identity.trim());
      const payload = {
        user_id: isId ? form.identity.trim() : null,
        username: isId ? '' : form.identity.trim(),
        action_type: form.action_type,
        statement: form.statement.trim(),
      };
      const resp = await fetch('/api/v1/appeals/submit', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const body = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        setServerError(body.detail || `Submission failed (HTTP ${resp.status}). Please try again later.`);
        return;
      }
      setResult(body);
    } catch {
      setServerError('Network error while submitting. Please try again later.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <>
      <SEO title="Appeal a Moderation Action" description="Submit an appeal if you believe a moderation action was applied in error." path="/appeal" />

      <section className="page">
        <div className="container container--narrow">
          <div className="page-head">
            <span className="eyebrow">Appeal</span>
            <h1>Appeal a moderation action</h1>
            <p className="lead">
              If you believe a warning, timeout, mute, or ban was applied in error, submit an appeal
              here. Our moderation team reviews every submission. Please include enough detail for us
              to investigate.
            </p>
          </div>

          {result?.ok ? (
            <div className="form-done">
              <h2>Appeal submitted</h2>
              <p>
                {result.message || 'Staff will review it shortly. You will be contacted via Discord if more information is needed.'}
              </p>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="form-stack surface surface-pad appeal-form">
              {serverError && <div className="form-error">{serverError}</div>}

              <div className="field">
                <label htmlFor="appeal-identity">Discord username or user ID</label>
                <input
                  id="appeal-identity"
                  value={form.identity}
                  onChange={(e) => setForm({ ...form, identity: e.target.value })}
                  placeholder="e.g. pilot1234 or 123456789012345678"
                />
                {errors.identity && <span className="field-error">{errors.identity}</span>}
              </div>

              <div className="field">
                <label htmlFor="appeal-action">Action being appealed (if known)</label>
                <select
                  id="appeal-action"
                  value={form.action_type}
                  onChange={(e) => setForm({ ...form, action_type: e.target.value })}
                >
                  {ACTION_TYPES.map((a) => <option key={a.value} value={a.value}>{a.label}</option>)}
                </select>
              </div>

              <div className="field">
                <label htmlFor="appeal-statement">Your statement</label>
                <textarea
                  id="appeal-statement"
                  value={form.statement}
                  onChange={(e) => setForm({ ...form, statement: e.target.value })}
                  placeholder="Explain what happened and why you believe the action was incorrect..."
                />
                {errors.statement && <span className="field-error">{errors.statement}</span>}
              </div>

              <button className="btn btn-primary" type="submit" disabled={submitting}>
                {submitting ? 'Submitting…' : 'Submit appeal'}
              </button>
            </form>
          )}
        </div>
      </section>
    </>
  );
}
