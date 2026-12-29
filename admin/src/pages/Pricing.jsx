import { useState, useEffect } from 'react';
import {
  PageHeader,
  Section,
  Badge,
  EmptyState,
  ErrorState,
  Loading,
} from '../components/ui.jsx';

const PRICING_API = '/api/pricing';

export default function Pricing() {
  const [tiers, setTiers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [editing, setEditing] = useState(null);
  const [checkout, setCheckout] = useState(null);

  const load = () => {
    fetch(PRICING_API, { credentials: 'include' })
      .then((r) => (r.ok ? r.json() : Promise.reject(r)))
      .then((data) => { setTiers(data.tiers || []); })
      .catch(() => setError('Failed to load pricing data'))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
    fetch('/api/stripe/status', { credentials: 'include' })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => setCheckout(data))
      .catch(() => setCheckout(null));
  }, []);

  const handleSave = (tier) => {
    fetch(`${PRICING_API}/${tier.id || 'new'}`, {
      method: tier.id ? 'PUT' : 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'include',
      body: JSON.stringify(tier),
    })
      .then((r) => (r.ok ? r.json() : Promise.reject(r)))
      .then(() => { setEditing(null); load(); })
      .catch(() => setError('Failed to save tier'));
  };

  const handleDelete = (id) => {
    if (!confirm('Delete this pricing tier?')) return;
    fetch(`${PRICING_API}/${id}`, { method: 'DELETE', credentials: 'include' })
      .then((r) => (r.ok ? r.json() : Promise.reject(r)))
      .then(() => load())
      .catch(() => setError('Failed to delete'));
  };

  return (
    <>
      <PageHeader
        title="Pricing"
        subtitle="Tiers shown on the public pricing page."
        actions={(
          <button
            className="btn btn-primary btn-sm"
            onClick={() => setEditing({ id: null, name: '', price: '', type: 'one-time', features: [] })}
          >
            Add tier
          </button>
        )}
      />

      {error && (
        <div className="mb-1">
          <ErrorState message={error} onRetry={() => { setError(''); load(); }} />
        </div>
      )}

      <Section
        title="Checkout"
        actions={checkout?.enabled ? <Badge tone="ok">Stripe {checkout.mode}</Badge> : <Badge tone="warn">Pro sales closed</Badge>}
      >
        <p className="dim" style={{ fontSize: '13px', margin: 0 }}>
          {checkout?.enabled
            ? `Stripe checkout is live in ${checkout.mode} mode. Price: ${checkout.price || 'not set'}.`
            : checkout?.sales_open === false
              ? `Pro sales are closed. Checkout is off${checkout?.mode && checkout.mode !== 'none' ? ` (Stripe key present, ${checkout.mode} mode)` : ''}. New Pro purchases are blocked and new licence activations are closed. Existing licences keep working.`
              : 'Stripe checkout is off. Set STRIPE_SECRET_KEY and STRIPE_PRICE_CENTS on the Server page to turn it on.'}
        </p>
      </Section>

      {loading ? (
        <Loading label="Loading pricing data..." />
      ) : (
        <>
          <Section title="Tiers" flush>
            {tiers.length === 0 ? (
              <EmptyState title="No pricing tiers yet">
                Add a tier to show it on the pricing page.
              </EmptyState>
            ) : (
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Type</th>
                      <th className="num">Price</th>
                      <th>Features</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {tiers.map((t) => (
                      <tr key={t.id}>
                        <td>{t.name}</td>
                        <td>
                          <Badge tone={t.type === 'subscription' ? 'warn' : 'accent'}>
                            {t.type}
                          </Badge>
                        </td>
                        <td className="num">{t.price}</td>
                        <td className="dim" style={{ maxWidth: '280px' }}>
                          {(t.features || []).slice(0, 3).join(', ')}
                          {(t.features || []).length > 3 ? ` +${t.features.length - 3} more` : ''}
                        </td>
                        <td>
                          <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                            <button className="btn btn-sm" onClick={() => setEditing(t)}>Edit</button>
                            <button className="btn btn-sm btn-danger" onClick={() => handleDelete(t.id)}>Delete</button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Section>

          {editing !== null && (
            <Section title={editing.id ? 'Edit tier' : 'New tier'}>
              <PricingForm
                tier={editing}
                onSave={handleSave}
                onCancel={() => setEditing(null)}
              />
            </Section>
          )}
        </>
      )}
    </>
  );
}

function PricingForm({ tier, onSave, onCancel }) {
  const [form, setForm] = useState({ ...tier, features: tier.features || [] });
  const [featureInput, setFeatureInput] = useState('');

  const addFeature = () => {
    if (featureInput.trim()) {
      setForm({ ...form, features: [...form.features, featureInput.trim()] });
      setFeatureInput('');
    }
  };

  const canSave = form.name.trim() && String(form.price).trim();

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--sp-4)' }}>
      <div className="form-group" style={{ marginBottom: 0 }}>
        <label htmlFor="tier-name">Name</label>
        <input
          id="tier-name"
          value={form.name}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
        />
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 'var(--sp-4)' }}>
        <div className="form-group" style={{ marginBottom: 0 }}>
          <label htmlFor="tier-price">Price</label>
          <input
            id="tier-price"
            value={form.price}
            onChange={(e) => setForm({ ...form, price: e.target.value })}
            placeholder="e.g. 24.99 EUR"
          />
        </div>
        <div className="form-group" style={{ marginBottom: 0 }}>
          <label htmlFor="tier-type">Type</label>
          <select
            id="tier-type"
            value={form.type}
            onChange={(e) => setForm({ ...form, type: e.target.value })}
          >
            <option value="one-time">One-Time</option>
            <option value="subscription">Subscription</option>
            <option value="free">Free</option>
          </select>
        </div>
      </div>

      <div className="form-group" style={{ marginBottom: 0 }}>
        <label htmlFor="tier-feature">Features</label>
        <div style={{ display: 'flex', gap: 'var(--sp-2)' }}>
          <input
            id="tier-feature"
            value={featureInput}
            onChange={(e) => setFeatureInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && (e.preventDefault(), addFeature())}
            placeholder="Add feature..."
          />
          <button className="btn" type="button" onClick={addFeature}>Add</button>
        </div>
        {form.features.length > 0 && (
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginTop: 'var(--sp-2)' }}>
            {form.features.map((f, i) => (
              <span
                key={i}
                className="badge badge-accent"
                style={{ display: 'inline-flex', alignItems: 'center', gap: '6px', height: '24px', padding: '0 4px 0 8px' }}
              >
                {f}
                <button
                  type="button"
                  aria-label={`Remove ${f}`}
                  onClick={() => setForm({ ...form, features: form.features.filter((_, j) => j !== i) })}
                  style={{
                    background: 'none',
                    border: 'none',
                    color: 'inherit',
                    cursor: 'pointer',
                    fontSize: '14px',
                    lineHeight: 1,
                    padding: '0 4px',
                  }}
                >
                  &times;
                </button>
              </span>
            ))}
          </div>
        )}
      </div>

      <div style={{ display: 'flex', gap: 'var(--sp-2)', flexWrap: 'wrap' }}>
        <button className="btn btn-primary" onClick={() => onSave(form)} disabled={!canSave}>
          Save tier
        </button>
        <button className="btn" onClick={onCancel}>Cancel</button>
      </div>
    </div>
  );
}
