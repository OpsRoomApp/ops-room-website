// Shared admin UI primitives. Contract used by every admin page:
//   PageHeader({ title, subtitle, actions })
//   Section({ title, subtitle, actions, children, flush, className })
//   Tabs({ tabs, value, onChange })            tabs: [{ id, label, count? }]
//   Toolbar({ children })
//   EmptyState({ title, children })
//   ErrorState({ message, onRetry })
//   Loading({ label })
//   Badge({ tone, children })                  tone: ok | warn | err | accent | neutral
//   Stat({ label, value, sub })
// Styles live in ../App.css.

export function PageHeader({ title, subtitle, actions }) {
  return (
    <header className="page-head">
      <div className="page-head-text">
        <h1 className="page-title">{title}</h1>
        {subtitle && <p className="page-sub">{subtitle}</p>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </header>
  );
}

export function Section({ title, subtitle, actions, children, flush = false, className = '' }) {
  const hasHead = title || subtitle || actions;
  return (
    <section className={`section${flush ? ' section-flush' : ''}${className ? ' ' + className : ''}`}>
      {hasHead && (
        <div className="section-head">
          <div className="section-head-text">
            {title && <h2 className="section-title">{title}</h2>}
            {subtitle && <p className="section-sub">{subtitle}</p>}
          </div>
          {actions && <div className="section-actions">{actions}</div>}
        </div>
      )}
      <div className="section-body">{children}</div>
    </section>
  );
}

export function Tabs({ tabs, value, onChange }) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map((tab) => {
        const active = tab.id === value;
        return (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={active}
            className={`tab${active ? ' tab-active' : ''}`}
            onClick={() => onChange(tab.id)}
          >
            {tab.label}
            {tab.count !== undefined && tab.count !== null && (
              <span className="tab-count">{tab.count}</span>
            )}
          </button>
        );
      })}
    </div>
  );
}

export function Toolbar({ children }) {
  return <div className="toolbar">{children}</div>;
}

export function EmptyState({ title, children }) {
  return (
    <div className="empty-state">
      {title && <div className="empty-title">{title}</div>}
      {children && (typeof children === 'string' ? <p>{children}</p> : children)}
    </div>
  );
}

export function ErrorState({ message, onRetry }) {
  return (
    <div className="error-state" role="alert">
      <span>{message}</span>
      {onRetry && (
        <button type="button" className="btn btn-sm" onClick={onRetry}>
          Retry
        </button>
      )}
    </div>
  );
}

export function Loading({ label = 'Loading…' }) {
  return <div className="loading-state">{label}</div>;
}

const BADGE_TONES = { ok: 'ok', warn: 'warn', err: 'err', accent: 'accent', neutral: 'neutral' };

export function Badge({ tone = 'neutral', children }) {
  return <span className={`badge badge-${BADGE_TONES[tone] || 'neutral'}`}>{children}</span>;
}

export function Stat({ label, value, sub }) {
  return (
    <div className="stat">
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
      {sub && <div className="stat-sub">{sub}</div>}
    </div>
  );
}
