import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
import { shotWebp, shotWebpSet } from '../config/shots.js';
import './getting-started.css';

const STEPS = [
  {
    n: 1,
    label: 'Install',
    title: 'Install Ops Room.',
    line: 'Run the installer and open the app. Windows 10 or 11, no account needed.',
    icon: true,
  },
  {
    n: 2,
    label: 'Connect',
    title: 'Connect your simulator.',
    line: 'For MSFS, install FSUIPC 7 or 8. For X-Plane 12, pick X-Plane 12 in Settings.',
    file: 'live-map-099.png',
    alt: 'OPS ROOM Live Map with VATSIM layers and the ground route panel',
  },
  {
    n: 3,
    label: 'Fly',
    title: 'Load a flight.',
    line: 'Start the simulator, load into a flight and open Status Board. The telemetry appears on its own.',
    file: 'status-board-099.png',
    alt: 'OPS ROOM Status Board with a Lufthansa A320 flight from Frankfurt to Munich',
  },
];

export default function GettingStarted() {
  return (
    <>
      <SEO
        title={PAGE_TITLES.gettingStarted}
        description="Install and set up OPS ROOM for Microsoft Flight Simulator 2020 and 2024 and X-Plane 12 in three steps."
        path="/getting-started"
      />

      <section className="page gs-page">
        <div className="container">
          <div className="page-head">
            <h1>Set up Ops Room.</h1>
            <p className="lead">Three steps from download to a live Status Board on Windows 10 or 11.</p>
          </div>

          <div className="gs-list">
            {STEPS.map((step, index) => (
              <article className={`gs-step${index % 2 === 1 ? ' gs-step--flip' : ''}`} key={step.n} id={`step-${step.n}`}>
                <div className="gs-copy">
                  <p className="gs-num">{String(step.n).padStart(2, '0')} <span>{step.label}</span></p>
                  <h2>{step.title}</h2>
                  <p>{step.line}</p>
                </div>
                {step.icon ? (
                  <div className="gs-icon-card">
                    <img src="/opsroom-mark-256.png?v=2" alt="" width="144" height="144" loading="lazy" />
                    <span>Windows 10 or 11</span>
                  </div>
                ) : (
                  <figure className="gs-shot">
                    <img
                      src={shotWebp(step.file, 800)}
                      srcSet={shotWebpSet(step.file)}
                      sizes="(max-width: 900px) calc(100vw - 40px), 620px"
                      alt={step.alt}
                      width={1600}
                      height={1000}
                      loading={step.n === 2 ? 'eager' : 'lazy'}
                      decoding="async"
                    />
                  </figure>
                )}
              </article>
            ))}
          </div>

          <div className="gs-help">
            <p>Need more detail? Open the <Link to="/documentation">documentation</Link> or ask <Link to="/support">support</Link>.</p>
            <div className="btn-row">
              <Link to="/download" className="btn btn-primary">Download for Windows</Link>
              <Link to="/flight" className="text-link">See one flight</Link>
            </div>
          </div>
        </div>
      </section>
    </>
  );
}
