import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';

export default function NotFound() {
  return (
    <section className="page">
      <SEO title="Page not found: OPS ROOM" description="This page does not exist." path="/404" noindex />
      <div className="container container--narrow">
        <h1 style={{ marginBottom: '2rem' }}>This page does not exist.</h1>
        <div className="btn-row">
          <Link to="/" className="btn btn-primary">Go to the home page</Link>
          <Link to="/download" className="btn btn-secondary">Downloads</Link>
          <Link to="/support" className="text-link">Support</Link>
        </div>
      </div>
    </section>
  );
}
