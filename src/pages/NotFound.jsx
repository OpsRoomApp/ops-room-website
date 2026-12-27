import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';

export default function NotFound() {
  return (
    <section className="page">
      <SEO title="Page not found: OPS ROOM" description="This page does not exist." path="/404" noindex />
      <div className="container container--narrow">
        <span className="eyebrow">Error 404</span>
        <h1 style={{ marginBottom: '1rem' }}>This page does not exist.</h1>
        <p className="lead" style={{ marginBottom: '2rem' }}>
          The link may be old, or the address may have a typo. These pages are a good place to start.
        </p>
        <div className="btn-row">
          <Link to="/" className="btn btn-primary">Go to the home page</Link>
          <Link to="/download" className="btn btn-secondary">Downloads</Link>
          <Link to="/support" className="btn btn-ghost">Support</Link>
        </div>
      </div>
    </section>
  );
}
