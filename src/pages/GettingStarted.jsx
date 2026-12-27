import { useState } from 'react';
import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
import useLatestVersion from '../hooks/useLatestVersion.js';
import './getting-started.css';

/*
 * Setup Guide: four steps that mirror the OPS ROOM desktop app, including a
 * walk-through replica of the first-run wizard (the same 6-step flow the app
 * shows new users).
 */

const WIZARD_STEPS = 6;
const STEP_TITLES = ['Welcome', 'Flight planning', 'Datalink', 'Audio', 'Community', 'Preferences'];

function OnbField({ label, optional, children }) {
  return (
    <label className="gs-onb-field">
      <span className="gs-onb-label">{label}{optional && <span className="gs-onb-opt">Optional</span>}</span>
      {children}
    </label>
  );
}

function OnboardingWizard() {
  const [step, setStep] = useState(0);
  const [done, setDone] = useState(false);
  const last = WIZARD_STEPS - 1;

  const statusRows = [
    ['Simulator', 'Not detected'],
    ['SimBrief', 'Not set'],
    ['VATSIM', 'Not set'],
    ['Hoppie', 'Not set'],
    ['Discord', 'Not connected'],
    ['Announcements', 'Not set'],
  ];

  if (done) {
    return (
      <div className="gs-onb gs-onb--done">
        <div className="gs-onb-body">
          <h3>Setup is complete.</h3>
          <p className="gs-onb-sub">
            In the app, OPS ROOM saves these answers and opens the Status Board. You can change
            every value later in Host Setup.
          </p>
          <div className="btn-row" style={{ marginTop: '1.25rem' }}>
            <button className="btn btn-secondary btn-sm" type="button" onClick={() => { setDone(false); setStep(0); }}>
              Walk through it again
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="gs-onb" role="group" aria-label="First-run setup walk-through">
      <header className="gs-onb-head">
        <div className="gs-onb-title">
          <span className="gs-onb-stepnum">Step {step + 1} of {WIZARD_STEPS}</span>
          <strong>{STEP_TITLES[step]}</strong>
        </div>
        <div className="gs-onb-dots" role="tablist" aria-label="Wizard steps">
          {Array.from({ length: WIZARD_STEPS }).map((_, i) => (
            <button
              key={i}
              type="button"
              role="tab"
              aria-selected={i === step}
              aria-label={`Step ${i + 1}: ${STEP_TITLES[i]}`}
              className={`gs-onb-dot${i === step ? ' active' : ''}`}
              onClick={() => setStep(i)}
            />
          ))}
        </div>
      </header>

      <div className="gs-onb-body">
        {step === 0 && (
          <div className="gs-onb-step">
            <p className="gs-onb-sub">
              Link flight planning and audio in a few steps, or skip and fly now. Everything can
              be changed later in Host Setup.
            </p>
            <h4>Current setup</h4>
            <div className="gs-onb-status">
              {statusRows.map(([name, val]) => (
                <div className="gs-onb-status-row" key={name}>
                  <span className="gs-onb-dotmark" aria-hidden="true" />
                  <span>{name}</span>
                  <small>{val}</small>
                </div>
              ))}
            </div>
          </div>
        )}

        {step === 1 && (
          <div className="gs-onb-step">
            <p className="gs-onb-sub">SimBrief loads your flight plan and fills the Performance page automatically.</p>
            <OnbField label="SimBrief pilot ID or username">
              <input placeholder="Pilot ID or username" />
            </OnbField>
            <OnbField label="VATSIM CID" optional>
              <input placeholder="1234567" inputMode="numeric" />
            </OnbField>
          </div>
        )}

        {step === 2 && (
          <div className="gs-onb-step">
            <p className="gs-onb-sub">
              Hoppie adds CPDLC and PDC clearances. Request a free logon code at{' '}
              <a href="https://www.hoppie.nl/acars/system/register.html" target="_blank" rel="noopener noreferrer">hoppie.nl</a>.
            </p>
            <OnbField label="Hoppie logon code" optional>
              <input type="password" placeholder="Leave blank to skip" />
            </OnbField>
          </div>
        )}

        {step === 3 && (
          <div className="gs-onb-step">
            <p className="gs-onb-sub">Point OPS ROOM at your announcements and RAAS voice packs.</p>
            <OnbField label="Announcements folder">
              <input placeholder="Path to announcements" />
            </OnbField>
            <OnbField label="RAAS voice pack folder">
              <input placeholder="Path to RAAS voice pack" />
            </OnbField>
          </div>
        )}

        {step === 4 && (
          <div className="gs-onb-step">
            <p className="gs-onb-sub">
              Connect Discord to post takeoff and landing events and appear on the leaderboard.
              Flight data only, always opt-in. The connect button appears here in the app.
            </p>
            <div className="gs-onb-inline">
              <span className="pill"><span className="dot" style={{ color: 'var(--amber)' }} />Not connected</span>
              <span className="muted small">Optional. You can skip this and connect later.</span>
            </div>
          </div>
        )}

        {step === 5 && (
          <div className="gs-onb-step">
            <OnbField label="Weight unit">
              <select defaultValue="kg">
                <option value="kg">Kilograms (kg)</option>
                <option value="lb">Pounds (lb)</option>
              </select>
            </OnbField>
            <label className="gs-onb-check">
              <input type="checkbox" defaultChecked /> Allow LAN and tablet access
            </label>
          </div>
        )}
      </div>

      <footer className="gs-onb-foot">
        <button className="btn btn-ghost btn-sm" type="button" onClick={() => setDone(true)}>Skip all</button>
        <span className="gs-onb-spacer" />
        {step > 0 && (
          <button className="btn btn-secondary btn-sm" type="button" onClick={() => setStep(step - 1)}>Back</button>
        )}
        <button
          className="btn btn-primary btn-sm"
          type="button"
          onClick={() => (step === last ? setDone(true) : setStep(step + 1))}
        >
          {step === last ? 'Finish' : 'Continue'}
        </button>
      </footer>
    </div>
  );
}

const CONNECTIONS = [
  'FSUIPC 7',
  'SimConnect',
  'vPilot 3.0',
  'SimBrief OFP',
  'Hoppie CPDLC',
  'GSX Pro',
];

export default function GettingStarted() {
  const version = useLatestVersion();
  return (
    <>
      <SEO
        title={PAGE_TITLES.gettingStarted}
        description="Install and set up OPS ROOM in four steps: download, first launch, first-run setup and your first flight."
        path="/getting-started"
      />

      <section className="page">
        <div className="container">
          <div className="page-head">
            <span className="eyebrow">Setup Guide</span>
            <h1>Set up OPS ROOM in four steps.</h1>
            <p className="lead">The same screens you will see in the app, in order.</p>
          </div>

          <div className="gs-layout">
            <aside className="gs-rail" aria-label="Steps">
              <ol>
                <li><a href="#download">1. Download</a></li>
                <li><a href="#first-launch">2. First launch</a></li>
                <li><a href="#setup">3. First-run setup</a></li>
                <li><a href="#done">4. Start MSFS and fly</a></li>
              </ol>
            </aside>

            <div className="gs-steps">
              {/* 1 download */}
              <section className="gs-step" id="download">
                <span className="eyebrow">Step 1 · Download</span>
                <h2>One installer, no admin rights.</h2>
                <p className="gs-p">
                  Runs as a standard user, installs into your profile, and updates itself on
                  startup. Grab it from the <Link to="/download">Downloads</Link> page.
                </p>
                <ul className="check-list gs-list">
                  <li>SHA-256-verified before install</li>
                  <li>Installs WebView2 automatically if missing</li>
                  <li>All data stays on your machine</li>
                </ul>
              </section>

              {/* 2 first launch */}
              <section className="gs-step" id="first-launch">
                <span className="eyebrow">Step 2 · First launch</span>
                <h2>The host console opens.</h2>
                <p className="gs-p">
                  One screen manages every connection. From here you also reach the app on a
                  tablet, iPad or another computer on the same network.
                </p>
                <div className="surface surface-pad gs-host">
                  <div className="gs-host-col">
                    <h3>What it checks</h3>
                    <ul className="gs-host-list">
                      {CONNECTIONS.map((name) => (
                        <li key={name}><span className="dot" style={{ color: 'var(--green)' }} />{name}</li>
                      ))}
                    </ul>
                  </div>
                  <div className="gs-host-col">
                    <h3>Tablet and LAN access</h3>
                    <p className="muted small">
                      The host console shows the address and a QR code. Scan it from any device on
                      the same network to open the tablet view.
                    </p>
                    <p className="faint small mono">Current build: v{version}</p>
                  </div>
                </div>
              </section>

              {/* 3 first-run setup */}
              <section className="gs-step" id="setup">
                <span className="eyebrow">Step 3 · First-run setup</span>
                <h2>Six screens, one time.</h2>
                <p className="gs-p">
                  On first launch the app walks you through setup one screen at a time. Walk
                  through the same screens below.
                </p>
                <OnboardingWizard />
              </section>

              {/* 4 done */}
              <section className="gs-step" id="done">
                <span className="eyebrow">Step 4 · You're set</span>
                <h2>Start MSFS and fly.</h2>
                <p className="gs-p">
                  Load into a flight and the Status Board lights up on its own: telemetry, FIDS
                  and the Live Map.
                </p>
                <figure className="feature-shot gs-shot">
                  <img src="/screenshots/efb-home.png" alt="OPS ROOM home screen in the EFB layout" loading="lazy" />
                  <figcaption>The OPS ROOM home screen in the EFB layout.</figcaption>
                </figure>
                <div className="callout gs-next">
                  From here, the full workflow lives in the{' '}
                  <Link to="/documentation#first-flight">first flight walkthrough</Link>. Stuck at
                  any point? <Link to="/support">Support</Link> or{' '}
                  <Link to="/discord">Discord</Link>.
                </div>
              </section>
            </div>
          </div>
        </div>
      </section>
    </>
  );
}
