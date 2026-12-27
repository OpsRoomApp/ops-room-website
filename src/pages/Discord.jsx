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
            <span className="eyebrow">Community</span>
            <h1>OPS ROOM on Discord.</h1>
            <p className="lead">
              Talk to other operators, get help with setup, and tell us what to fix next.
            </p>
          </div>

          <div className="dc-grid">
            <div>
              <h2 className="dc-h2">What happens there</h2>
              <ul className="check-list dc-list">
                <li><strong>Setup help.</strong> Ask other operators about install, telemetry, SimBrief, GSX or VATSIM.</li>
                <li><strong>Bug reports and feedback.</strong> Say what broke and what you expected. Bug reports are welcome.</li>
                <li><strong>Flight talk.</strong> Share routes, aircraft and the things you do with OPS ROOM.</li>
              </ul>
            </div>
            <div className="surface surface-pad dc-join">
              <h3>Join the server</h3>
              <p className="muted">
                The server is open to everyone. The invite opens in Discord.
              </p>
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
