import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
import { shotWebp, shotWebpSet } from '../config/shots.js';
import './getting-started.css';

/*
 * Setup Guide: six steps from download to a live Status Board on Windows.
 * Every step uses real labels from the installer, the first-run page, the
 * Host status console and the app. Screens are real captures.
 * X-Plane 12 and MSFS 2020/2024 have their own connection cards.
 */

const SIM_CARDS = [
  {
    id: 'msfs',
    tag: 'Microsoft Flight Simulator',
    title: 'MSFS 2020 and 2024',
    body: 'Install FSUIPC 7 or 8 before your first flight. SimConnect works as a fallback for basic data. GSX Pro, Ground Control, the EFB app and the in-sim toolbar panel are MSFS only.',
    points: ['FSUIPC 7 or 8', 'SimConnect fallback', 'All 16 modules'],
    shot: 'flight-deck.png',
    w: 2880,
    h: 1800,
  },
  {
    id: 'xplane',
    tag: 'X-Plane 12',
    title: 'X-Plane 12',
    body: 'No FSUIPC needed. X-Plane 12 connects through its local API. Load a flight, allow local traffic in the X-Plane Network settings, and pick X-Plane 12 in Settings › Simulator.',
    points: ['X-Plane local API', 'No FSUIPC', 'Telemetry, Flight Watch, Black Box, logbook, dispatch, announcements and radio tuning'],
    shot: 'live-map-096.png',
    w: 1600,
    h: 1000,
  },
];

const STEPS = [
  {
    id: 'check',
    rail: 'Check the PC',
    title: 'Check the PC first.',
    intro:
      'OPS ROOM runs on Windows and connects to Microsoft Flight Simulator 2020 or 2024, or X-Plane 12, on the same PC. A standard user account is enough. No administrator rights needed.',
    card: {
      heading: 'What you need',
      rows: [
        ['Windows', 'Windows 10 (1909 or newer) or Windows 11'],
        ['Simulator', 'Microsoft Flight Simulator 2020 or 2024, or X-Plane 12, on the same PC'],
        ['Telemetry', 'FSUIPC 7 or 8 for MSFS, with SimConnect as a fallback. X-Plane 12 uses its local API'],
        ['Memory', 'About 4 GB free RAM'],
        ['Disk', 'About 350 MB for the install, plus room for Black Box recordings'],
        ['Account', 'A standard user account'],
      ],
    },
    actionsLabel: 'Do this first',
    actions: [
      <>For MSFS, install <strong>FSUIPC 7 or 8</strong> before your first flight.</>,
      <>For X-Plane 12, pick <strong>X-Plane 12</strong> in Settings &rsaquo; Simulator and allow local traffic in the X-Plane Network settings.</>,
    ],
    fixes: [
      { p: 'FSUIPC does not show up.', f: 'In MSFS, confirm it is installed in your sim folder and that it runs with MSFS before you start OPS ROOM.' },
      { p: 'X-Plane 12 is not detected.', f: 'Load a flight first, allow local traffic in the X-Plane Network settings, then check the local API port in Settings › Simulator.' },
    ],
  },
  {
    id: 'download',
    rail: 'Download and verify',
    title: 'Download and verify.',
    intro: 'Get the installer from the Downloads page. A portable ZIP is there for PCs that cannot run an installer.',
    actionsLabel: 'What to click',
    actions: [
      <><Link to="/download">Open the Downloads page</Link> and download the installer.</>,
      'Compare the SHA-256 on the page with the file before you run it.',
    ],
    fixes: [
      { p: 'Hash mismatch.', f: 'Download the file again from opsroom.live/download.' },
      { p: 'No admin rights.', f: 'Use the portable ZIP. It needs no installation.' },
    ],
  },
  {
    id: 'install',
    rail: 'Run the installer',
    title: 'Run the installer.',
    intro: 'Run the EXE as a standard user. No admin prompt appears. OPS ROOM installs into your user profile and adds the shortcuts.',
    actionsLabel: 'What to click',
    actions: [
      <>Double-click <strong>OPS_ROOM_Setup_&lt;version&gt;.exe</strong>.</>,
      <>Press <strong>Install</strong> and wait for it to finish.</>,
      <>Press <strong>Launch OPS ROOM</strong>, or use the new OPS ROOM shortcut.</>,
    ],
    files: {
      heading: 'Where files go',
      items: [
        { path: '%LOCALAPPDATA%\\Programs\\OPS ROOM', note: 'The installed app.' },
        { path: 'Desktop and Start Menu', note: 'Shortcuts named OPS ROOM. They start OpsRoom.Launcher.exe.' },
        { path: '%LOCALAPPDATA%\\Ops Room', note: 'Your settings.json, logs and WebView2 data.' },
      ],
    },
    fixes: [
      { p: 'Windows warns about an unknown app.', f: 'Check the file hash against the SHA-256 on the Downloads page. The source code is public at github.com/OpsRoomApp.' },
      { p: 'WebView2 is missing.', f: 'The installer adds it automatically. Without WebView2, OPS ROOM opens in your default browser.' },
    ],
  },
  {
    id: 'first-run',
    rail: 'First-run setup',
    title: 'First run: choose how OPS ROOM starts.',
    intro: 'A fresh install always opens the first-run setup. Choose how OPS ROOM starts, save, and open the app.',
    figure: { src: '/screenshots/setup-first-run.png', alt: 'OPS ROOM first-run setup: How should OPS ROOM start?', w: 1100, h: 1040, narrow: true },
    actionsLabel: 'What to click',
    actions: [
      <><strong>App window</strong> (Recommended) opens OPS ROOM in its own desktop window. <strong>Browser</strong> opens it in your default browser. <strong>Notification area (tray)</strong> keeps it in the tray.</>,
      <><strong>Start OPS ROOM with the simulator</strong> is optional and MSFS 2024 only. When on, OPS ROOM starts in the tray with MSFS 2024 and adds one entry to EXE.xml. Other add-ons stay unchanged.</>,
      <>Press <strong>SAVE AND CONTINUE</strong>, then <strong>OPEN OPS ROOM</strong>.</>,
    ],
    figure2: {
      src: '/screenshots/setup-startup-windows.png',
      alt: 'OPS ROOM Settings, Startup and windows section with the start mode and simulator toggle',
      caption: 'Settings › Startup & windows. Change the start mode or the simulator toggle here later.',
      w: 1500,
      h: 1000,
    },
    fixes: [
      { p: 'The app window does not open.', f: 'Install the WebView2 runtime, or pick Browser mode.' },
      { p: 'The simulator folder is not found.', f: 'Check that MSFS is installed, or leave the simulator toggle off and start OPS ROOM yourself.' },
    ],
  },
  {
    id: 'connect',
    rail: 'Connect apps',
    title: 'Connect apps and the host console.',
    intro: 'The Host status console reports the local service and every connection. Accounts and integrations are set in Settings.',
    figure: { src: '/screenshots/setup-host-console.png', alt: 'OPS ROOM Host status console with system connections and tablet and LAN access', w: 1400, h: 900 },
    actionsLabel: 'What to click',
    actions: [
      <>Open <strong>Settings › Integrations</strong> and enter your SimBrief pilot ID or username.</>,
      <>Add your <strong>VATSIM CID</strong> and password in Settings if you fly on VATSIM.</>,
      <>Add your <strong>Hoppie logon code</strong> in Settings for CPDLC. It is free at <a href="https://www.hoppie.nl/acars/system/register.html" target="_blank" rel="noopener noreferrer">hoppie.nl</a>.</>,
      <>For GSX Pro (MSFS only), keep <strong>GSX Pro</strong> running on the same PC. For ChartFox charts, open <strong>Briefing › Charts</strong> and press <strong>CONNECT</strong>.</>,
      <>For a tablet or second screen on the same network, scan the QR code in the host console or press <strong>Copy LAN address</strong>.</>,
    ],
    fixes: [
      { p: 'The tablet cannot connect.', f: 'Use the same network, turn on LAN and tablet access in Settings, and use the address the host console shows.' },
      { p: 'CPDLC logon failing.', f: 'Hoppie logon codes rotate. Put the current code in Settings.' },
      { p: 'Charts missing.', f: 'Reconnect in Briefing › Charts and check the connection in Settings › Diagnostics.' },
    ],
  },
  {
    id: 'fly',
    rail: 'Start the simulator',
    title: 'Start the simulator and check telemetry.',
    intro: 'Start Microsoft Flight Simulator 2020 or 2024, or X-Plane 12, and load into a flight. OPS ROOM connects on its own and the Status Board fills in. Until the simulator is ready, Flight Watch stays in a waiting state.',
    figure: {
      src: '/screenshots/flight-deck.png',
      alt: 'OPS ROOM Status Board with an active flight, aircraft position and advisories',
      w: 2880,
      h: 1800,
    },
    actionsLabel: 'What to click',
    actions: [
      'Start Microsoft Flight Simulator 2020 or 2024, or X-Plane 12, and load into a flight.',
      <>Open <strong>Status Board</strong> for the aircraft, airport and phase, or <strong>Flight Watch</strong> for live telemetry.</>,
    ],
    fixes: [
      { p: 'Simulator not detected.', f: 'For MSFS, confirm FSUIPC 7 or 8 is installed and recognised in your sim folder. For X-Plane 12, check the local API port in Settings › Simulator and allow local traffic in the X-Plane Network settings. Start OPS ROOM after the simulator is in a flight.' },
      { p: 'Telemetry rate is low.', f: 'OPS ROOM prefers exclusive FSUIPC access. Close other tools that share the offset table.' },
      { p: 'Fenix adapter is silent.', f: 'Turn telemetry export on in the Fenix settings, then restart OPS ROOM.' },
      { p: 'PMDG 777 adapter is silent.', f: 'Accept the 777 SDK EULA once.' },
      { p: 'FIDS or Live Map is empty.', f: 'Set your VATSIM credentials in Settings. The other modules work offline.' },
    ],
    next: true,
  },
];

function Figure({ src, alt, caption, w, h, narrow }) {
  const file = src.replace(/^\/screenshots\//, '');
  return (
    <figure className={`feature-shot gs-figure${narrow ? ' gs-figure--narrow' : ''}`}>
      <img
        src={shotWebp(file, 800)}
        srcSet={shotWebpSet(file)}
        sizes="(max-width: 640px) calc(100vw - 42px), 760px"
        alt={alt}
        width={w}
        height={h}
        loading="lazy"
        decoding="async"
      />
      {caption && <figcaption>{caption}</figcaption>}
    </figure>
  );
}

export default function GettingStarted() {
  return (
    <>
      <SEO
        title={PAGE_TITLES.gettingStarted}
        description="Install and set up OPS ROOM for Microsoft Flight Simulator 2020 and 2024 and X-Plane 12 in six steps: check the PC, download and verify, run the installer, first-run setup, connect apps and start the simulator."
        path="/getting-started"
      />

      <section className="page">
        <div className="container">
          <div className="page-head gs-head">
            <p className="hero-eyebrow">Setup guide</p>
            <h1>Set up OPS ROOM.</h1>
            <p className="lead">
              Six steps from download to a live Status Board on Windows 10 or 11. Works with MSFS 2020, MSFS 2024 and X-Plane 12.
            </p>
            <ol className="gs-jump" aria-label="Setup steps">
              {STEPS.map((s, i) => (
                <li key={s.id}>
                  <a href={`#${s.id}`} className="gs-jump-link">
                    <span className="gs-jump-num">{String(i + 1).padStart(2, '0')}</span>
                    {s.rail}
                  </a>
                </li>
              ))}
            </ol>
          </div>

          {/* Pick your simulator first */}
          <section className="gs-sims" id="simulators" aria-labelledby="gs-sims-title">
            <h2 id="gs-sims-title">Pick your simulator.</h2>
            <div className="gs-sim-grid">
              {SIM_CARDS.map((card) => (
                <article key={card.id} className={`gs-sim-card gs-sim-card--${card.id}`}>
                  <div className="gs-sim-thumb">
                    <img
                      src={shotWebp(card.shot, 800)}
                      srcSet={shotWebpSet(card.shot)}
                      sizes="(max-width: 860px) calc(100vw - 42px), 540px"
                      alt=""
                      width={card.w}
                      height={card.h}
                      loading="lazy"
                      decoding="async"
                    />
                  </div>
                  <div className="gs-sim-body">
                    <span className={`pill${card.id === 'xplane' ? ' pill--acc' : ''}`}>{card.tag}</span>
                    <h3>{card.title}</h3>
                    <p>{card.body}</p>
                    <ul className="gs-sim-points">
                      {card.points.map((p) => <li key={p}>{p}</li>)}
                    </ul>
                  </div>
                </article>
              ))}
            </div>
          </section>

          {/* Six steps as a vertical timeline */}
          <div className="gs-steps" id="setup">
            {STEPS.map((step, idx) => (
              <article key={step.id} id={step.id} className="gs-step" aria-labelledby={`gs-${step.id}-title`}>
                <div className="gs-step-rail" aria-hidden="true">
                  <span className="gs-step-num">{String(idx + 1).padStart(2, '0')}</span>
                </div>
                <div className="gs-step-main">
                  <span className="gs-step-kicker">Step {idx + 1} of {STEPS.length} · {step.rail}</span>
                  <h2 id={`gs-${step.id}-title`}>{step.title}</h2>
                  <p className="gs-intro">{step.intro}</p>

                  {step.figure && <Figure {...step.figure} />}

                  {step.card && (
                    <div className="gs-card">
                      <h3>{step.card.heading}</h3>
                      <dl className="gs-kv">
                        {step.card.rows.map(([label, value]) => (
                          <div key={label} className="gs-kv-row">
                            <dt>{label}</dt>
                            <dd>{value}</dd>
                          </div>
                        ))}
                      </dl>
                    </div>
                  )}

                  {step.actions && (
                    <section className="gs-block">
                      <h3>{step.actionsLabel || 'What to click'}</h3>
                      <ol className="gs-actions">
                        {step.actions.map((a, i) => <li key={i}>{a}</li>)}
                      </ol>
                    </section>
                  )}

                  {step.files && (
                    <div className="gs-card gs-card--paths">
                      <h3>{step.files.heading}</h3>
                      <ul className="gs-paths">
                        {step.files.items.map((f) => (
                          <li key={f.path}>
                            <code className="gs-path">{f.path}</code>
                            <span className="gs-path-note">{f.note}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {step.figure2 && <Figure {...step.figure2} />}

                  {step.fixes && (
                    <section className="gs-fixes">
                      <h3>If it does not work</h3>
                      <ul>
                        {step.fixes.map((f) => (
                          <li key={f.p}><strong>{f.p}</strong> {f.f}</li>
                        ))}
                      </ul>
                    </section>
                  )}

                  {step.next && (
                    <div className="gs-next">
                      <div className="gs-next-links">
                        <Link to="/documentation" className="text-link">Reference guides</Link>
                        <Link to="/flight" className="text-link">One flight, start to finish</Link>
                        <Link to="/features" className="text-link">All 16 modules</Link>
                      </div>
                      <Link to="/download" className="btn btn-primary">Download free</Link>
                    </div>
                  )}
                </div>
              </article>
            ))}
          </div>
        </div>
      </section>
    </>
  );
}
