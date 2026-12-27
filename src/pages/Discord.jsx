import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import './discord.css';

const DISCORD_INVITE = 'https://discord.gg/Dv6fNAjhAt';

export default function Discord() {
  return (
    <>
      <SEO
        title="OPS ROOM Discord: Community Help and Feedback"
        description="Join the OPS ROOM Discord server for setup help, bug reports and flight talk with other OPS ROOM operators."
        path="/discord"
      />
      <section className="page">
        <div className="container">
          <div className="page-head">
            <h1>OPS ROOM on Discord.</h1>
          </div>

          <div className="dc-grid">
            <div>
              <h2 className="dc-h2">What happens there</h2>
              <ul className="check-list dc-list">
                <li><strong>Setup help.</strong> Install, telemetry, SimBrief, GSX or VATSIM.</li>
                <li><strong>Bug reports.</strong> Say what broke and what you expected.</li>
                <li><strong>Flight talk.</strong> Routes, aircraft and OPS ROOM tips.</li>
              </ul>
            </div>
            <div className="surface surface-pad dc-join">
              <div className="btn-row">
                <a className="btn btn-primary" href={DISCORD_INVITE} target="_blank" rel="noopener noreferrer">
                  Join the Discord
                </a>
              </div>
              <p className="faint small dc-alt">
                For private topics, use <Link to="/support">Support</Link> or write to{' '}
                <a href="mailto:support@opsroom.live">support@opsroom.live</a>.
              </p>
            </div>
          </div>
        </div>
      </section>
    </>
  );
}
