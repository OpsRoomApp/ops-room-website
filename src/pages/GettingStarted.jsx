import { useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
import { shotWebp, shotWebpSet } from '../config/shots.js';
import './getting-started.css';

/*
 * Setup Guide: six steps from download to a live Status Board on Windows.
 * Every step uses real labels from the installer, the first-run page, the
 * Host status console and the app. Screens are real captures; steps with no
 * public capture show a plain spec or path panel instead.
 */

const STEPS = [
  {
    id: 'check',
    rail: 'Check the PC',
    title: 'Check the PC first.',
    intro:
      'OPS ROOM runs on Windows and connects to Microsoft Flight Simulator on the same PC. A standard user account is enough. You do not need administrator rights.',
    card: {
      heading: 'What you need',
      rows: [
        ['Windows', 'Windows 10 (1909 or newer) or Windows 11'],
        ['Simulator', 'Microsoft Flight Simulator 2020 or 2024, on the same PC'],
        ['Telemetry', 'FSUIPC 7 or 8. SimConnect works as a fallback for basic data'],
        ['Memory', 'About 4 GB free RAM'],
        ['Disk', 'About 350 MB for the install, plus room for Black Box recordings'],
        ['Account', 'A standard user account'],
      ],
    },
    actionsLabel: 'Do this first',
    actions: [
      <>Install <strong>FSUIPC 7 or 8</strong> in MSFS before your first flight.</>,
      <>Check your Windows version in <strong>Settings › System › About</strong>.</>,
      'Keep at least 350 MB free on the drive.',
    ],
    note: (
      <>
        <strong>Sim and FSUIPC:</strong> FSUIPC 7 or 8 gives full telemetry and aircraft
        data. SimConnect gives basic data only.
      </>
    ),
    fixes: [
      {
        p: 'FSUIPC does not show up.',
        f: 'Confirm it is installed in your sim folder and that it runs with MSFS before you start OPS ROOM.',
      },
    ],
  },
  {
    id: 'download',
    rail: 'Download and verify',
    title: 'Download and verify.',
    intro:
      'Get the installer from the Downloads page. A portable ZIP is there for PCs that cannot run an installer. The Downloads page shows the SHA-256 of the current build.',
    card: {
      heading: 'Which file',
      rows: [
        ['Installer', 'OPS_ROOM_Setup_<version>.exe. Recommended.'],
        ['Portable ZIP', 'Unzip it anywhere you can write to. No installation.'],
        ['Verify', 'The SHA-256 hash is shown on the Downloads page.'],
      ],
    },
    actionsLabel: 'What to click',
    actions: [
      <><Link to="/download">Open the Downloads page</Link> and download the installer.</>,
      'Compare the SHA-256 on the page with the file before you run it.',
    ],
    fixes: [
      {
        p: 'Hash mismatch.',
        f: 'Download the file again from opsroom.live/download.',
      },
      {
        p: 'No admin rights.',
        f: 'Use the portable ZIP. It needs no installation.',
      },
    ],
  },
  {
    id: 'install',
    rail: 'Run the installer',
    title: 'Run the installer.',
    intro:
      'Run the EXE as a standard user. No admin prompt appears. The installer copies OPS ROOM into your user profile and adds the shortcuts.',
    card: {
      heading: 'The installer window',
      rows: [
        ['Install', 'Copies OPS ROOM and adds the shortcuts.'],
        ['Uninstall', 'Removes OPS ROOM.'],
        ['Launch OPS ROOM', 'Starts OPS ROOM when the install is done.'],
        ['Close', 'Closes the installer window.'],
      ],
    },
    actionsLabel: 'What to click',
    actions: [
      <>Double-click <strong>OPS_ROOM_Setup_&lt;version&gt;.exe</strong>.</>,
      <>Press <strong>Install</strong> and wait for it to finish.</>,
      <>Press <strong>Launch OPS ROOM</strong>, or use the new OPS ROOM shortcut.</>,
      'To remove OPS ROOM later, use Windows Settings › Apps, or run unins.exe.',
    ],
    files: {
      heading: 'Where files go',
      items: [
        {
          path: '%LOCALAPPDATA%\\Programs\\OPS ROOM',
          note: 'The installed app. About 4,500 files.',
        },
        {
          path: 'Desktop and Start Menu',
          note: 'Shortcuts named OPS ROOM. They start OpsRoom.Launcher.exe.',
        },
        {
          path: '%LOCALAPPDATA%\\Ops Room',
          note: 'Your settings.json, logs and WebView2 data.',
        },
      ],
    },
    fixes: [
      {
        p: 'Windows warns about an unknown app.',
        f: 'Check the file hash against the SHA-256 on the Downloads page. The source code is public at github.com/OpsRoomApp.',
      },
      {
        p: 'WebView2 is missing.',
        f: 'The installer adds it automatically. Without WebView2, OPS ROOM opens in your default browser.',
      },
    ],
  },
  {
    id: 'first-run',
    rail: 'First-run setup',
    title: 'First run: choose how OPS ROOM starts.',
    intro:
      'A fresh install always opens the first-run setup. Choose how OPS ROOM starts, save, and open the app. You can change it later in Settings › Startup & windows.',
    figure: {
      src: '/screenshots/setup-first-run.png',
      alt: 'OPS ROOM first-run setup: How should OPS ROOM start?',
      caption: 'The first-run setup screen, shown once on a fresh install.',
      w: 1100,
      h: 1040,
      narrow: true,
    },
    actionsLabel: 'What to click',
    actions: [
      <><strong>App window</strong> (Recommended) opens OPS ROOM in its own desktop window. <strong>Browser</strong> opens it in your default browser. <strong>Notification area (tray)</strong> keeps it in the tray.</>,
      <><strong>Start OPS ROOM with the simulator</strong> is optional. When on, OPS ROOM starts in the tray with MSFS 2024 and adds one entry to EXE.xml. Other add-ons stay unchanged.</>,
      <>Press <strong>SAVE AND CONTINUE</strong>, then <strong>OPEN OPS ROOM</strong>.</>,
    ],
    extras: [
      'Optional: Take the tour. A one-minute look at the main app and the floating bubble.',
      'Optional: Voice profile. Set a push-to-talk key and read 24 sentences to tune speech on this PC.',
    ],
    figure2: {
      src: '/screenshots/setup-startup-windows.png',
      alt: 'OPS ROOM Settings, Startup and windows section with the start mode and simulator toggle',
      caption: 'Settings › Startup & windows. Change the start mode or the simulator toggle here later.',
      w: 1500,
      h: 1000,
    },
    fixes: [
      {
        p: 'The app window does not open.',
        f: 'Install the WebView2 runtime, or pick Browser mode.',
      },
      {
        p: 'The simulator folder is not found.',
        f: 'Check that MSFS is installed, or leave the simulator toggle off and start OPS ROOM yourself.',
      },
    ],
  },
  {
    id: 'connect',
    rail: 'Connect apps',
    title: 'Connect apps and the host console.',
    intro:
      'The Host status console reports the local service and every connection. Accounts, integrations and LAN access are set in Settings. The console only reports status.',
    figure: {
      src: '/screenshots/setup-host-console.png',
      alt: 'OPS ROOM Host status console with system connections and tablet and LAN access',
      caption: 'The Host status console: local service, system connections and the tablet and LAN address.',
      w: 1400,
      h: 900,
    },
    card: {
      heading: 'What the host console shows',
      rows: [
        ['Local service', 'RUNNING'],
        ['System connections', 'MSFS / Telemetry, Telemetry source, VATSIM identity, SimBrief, vPilot, Hoppie, GSX Pro'],
        ['Tablet and LAN access', 'Preferred address and a QR code for devices on the same network'],
      ],
    },
    actionsLabel: 'What to click',
    actions: [
      <>Open <strong>Settings</strong> in OPS ROOM and enter your SimBrief pilot ID or username (Settings › Integrations).</>,
      <>Add your <strong>VATSIM CID</strong> and password in Settings if you fly on VATSIM.</>,
      <>Add your <strong>Hoppie logon code</strong> in Settings for CPDLC. It is free at <a href="https://www.hoppie.nl/acars/system/register.html" target="_blank" rel="noopener noreferrer">hoppie.nl</a>.</>,
      <>For GSX Pro, keep <strong>GSX Pro</strong> running on the same PC.</>,
      <>For ChartFox charts, open <strong>Briefing › Charts</strong> and press <strong>CONNECT</strong>.</>,
      <>For a tablet or second screen on the same network, scan the QR code in the host console or press <strong>Copy LAN address</strong>.</>,
    ],
    note: (
      <>
        <strong>Sim and FSUIPC:</strong> the console shows MSFS / Telemetry and Telemetry
        source. Standby is normal until MSFS is running.
      </>
    ),
    fixes: [
      {
        p: 'The tablet cannot connect.',
        f: 'Use the same network, turn on LAN and tablet access in Settings, and use the address the host console shows.',
      },
      {
        p: 'CPDLC logon failing.',
        f: 'Hoppie logon codes rotate. Put the current code in Settings.',
      },
      {
        p: 'Charts missing.',
        f: 'Reconnect in Briefing › Charts and check the connection in Settings › Diagnostics.',
      },
    ],
  },
  {
    id: 'fly',
    rail: 'Start MSFS',
    title: 'Start MSFS and check telemetry.',
    intro:
      'Start MSFS and load into a flight. OPS ROOM connects on its own and the Status Board fills in. Until the simulator is ready, Flight Watch shows WAITING FOR MSFS.',
    figure: {
      src: '/screenshots/flight-deck.png',
      alt: 'OPS ROOM Status Board with an active flight, aircraft position and advisories',
      caption: 'The Status Board: active flight, aircraft position and advisories.',
      w: 2880,
      h: 1800,
    },
    actionsLabel: 'What to click',
    actions: [
      'Start Microsoft Flight Simulator 2020 or 2024 and load into a flight.',
      <>Open <strong>Status Board</strong> to see the aircraft, airport and phase.</>,
      <>Open <strong>Flight Watch</strong> to see live telemetry and phase changes.</>,
      'Nothing else to start. The telemetry connection and the Black Box recorder are already running.',
    ],
    fixes: [
      {
        p: 'Simulator not detected.',
        f: 'Confirm FSUIPC 7 or 8 is installed and recognised in your sim folder. Start OPS ROOM after MSFS is in a flight.',
      },
      {
        p: 'Telemetry rate is low.',
        f: 'OPS ROOM prefers exclusive FSUIPC access. Close other tools that share the offset table.',
      },
      {
        p: 'Fenix adapter is silent.',
        f: 'Turn telemetry export on in the Fenix settings, then restart OPS ROOM.',
      },
      {
        p: 'PMDG 777 adapter is silent.',
        f: 'Accept the 777 SDK EULA once.',
      },
      {
        p: 'FIDS or Live Map is empty.',
        f: 'Set your VATSIM credentials in Settings. The other modules work offline.',
      },
    ],
    next: true,
  },
];

function CheckIcon() {
  return (
    <svg viewBox="0 0 16 16" width="14" height="14" fill="none" aria-hidden="true" focusable="false">
      <path d="M3.5 8.5 6.5 11.5 12.5 4.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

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
      <figcaption>{caption}</figcaption>
    </figure>
  );
}

export default function GettingStarted() {
  const [step, setStep] = useState(0);
  const [visited, setVisited] = useState(() => new Set([0]));
  const layoutRef = useRef(null);
  const railRef = useRef(null);
  const panelRef = useRef(null);
  const headingRef = useRef(null);
  const total = STEPS.length;
  const active = STEPS[step];
  const lastIndex = total - 1;

  // On a phone the rail is a sticky strip under the header, so the new step
  // must land right below it (the panel, not the top of the layout), and the
  // active chip scrolls into the middle of the chip row.
  const go = (i, { focusHeading = false } = {}) => {
    if (i < 0 || i >= total || i === step) return;
    setVisited((prev) => {
      const next = new Set(prev);
      next.add(step);
      next.add(i);
      return next;
    });
    setStep(i);
    const reduce = Boolean(
      window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches
    );
    window.requestAnimationFrame(() => {
      panelRef.current?.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' });
      if (window.matchMedia('(max-width: 900px)').matches) {
        const chip = railRef.current?.querySelector('.gs-rail-item.is-current');
        chip?.scrollIntoView({ inline: 'center', block: 'nearest' });
      }
      if (focusHeading) headingRef.current?.focus({ preventScroll: true });
    });
  };

  return (
    <>
      <SEO
        title={PAGE_TITLES.gettingStarted}
        description="Install and set up OPS ROOM in six steps: check the PC, download and verify, run the installer, first-run setup, connect apps and start MSFS."
        path="/getting-started"
      />

      <section className="page">
        <div className="container">
          <div className="page-head">
            <span className="eyebrow">Setup Guide</span>
            <h1>Set up OPS ROOM.</h1>
            <p className="lead">
              Six steps from download to a live Status Board on Windows 10 or 11.
            </p>
          </div>

          <div className="gs-layout" id="setup" ref={layoutRef}>
            <aside className="gs-rail" aria-label="Setup progress" ref={railRef}>
              <div className="gs-progress">
                <span className="gs-progress-label">Setup progress</span>
                <div className="gs-progress-meta">
                  <span>Step {step + 1} of {total}</span>
                  <span>{visited.size} / {total} seen</span>
                </div>
                <div
                  className="gs-bar"
                  role="progressbar"
                  aria-label="Steps seen"
                  aria-valuemin={0}
                  aria-valuemax={total}
                  aria-valuenow={visited.size}
                >
                  <span className="gs-bar-fill" style={{ width: `${(visited.size / total) * 100}%` }} />
                </div>
              </div>

              <ol className="gs-rail-list">
                {STEPS.map((s, i) => {
                  const isCurrent = i === step;
                  const isDone = visited.has(i) && !isCurrent;
                  const cls = `gs-rail-item${isCurrent ? ' is-current' : ''}${isDone ? ' is-done' : ''}`;
                  return (
                    <li key={s.id}>
                      <button
                        type="button"
                        className={cls}
                        aria-label={`Step ${i + 1}: ${s.rail}`}
                        aria-current={isCurrent ? 'step' : undefined}
                        onClick={() => go(i)}
                      >
                        <span className="gs-marker" aria-hidden="true">
                          {isDone ? <CheckIcon /> : i + 1}
                        </span>
                        <span className="gs-rail-title">{s.rail}</span>
                      </button>
                    </li>
                  );
                })}
              </ol>
            </aside>

            <div className="gs-panel" role="region" aria-label={`Step ${step + 1} of ${total}: ${active.rail}`} ref={panelRef}>
              <article key={active.id} className="gs-step" aria-labelledby="gs-step-title">
                <span className="eyebrow">Step {step + 1} of {total}</span>
                <h2 id="gs-step-title" tabIndex={-1} ref={headingRef}>{active.title}</h2>
                <p className="gs-intro">{active.intro}</p>

                {active.figure && <Figure {...active.figure} />}

                {active.card && (
                  <div className="gs-card">
                    <h3>{active.card.heading}</h3>
                    <dl className="gs-kv">
                      {active.card.rows.map(([label, value]) => (
                        <div key={label} className="gs-kv-row">
                          <dt>{label}</dt>
                          <dd>{value}</dd>
                        </div>
                      ))}
                    </dl>
                  </div>
                )}

                {active.actions && (
                  <section className="gs-block">
                    <h3>{active.actionsLabel || 'What to click'}</h3>
                    <ol className="gs-actions">
                      {active.actions.map((a, i) => <li key={i}>{a}</li>)}
                    </ol>
                  </section>
                )}

                {active.extras && (
                  <section className="gs-block">
                    <h3>Optional after you save</h3>
                    <ul className="gs-extras">
                      {active.extras.map((e) => <li key={e}>{e}</li>)}
                    </ul>
                  </section>
                )}

                {active.files && (
                  <div className="gs-card gs-card--paths">
                    <h3>{active.files.heading}</h3>
                    <ul className="gs-paths">
                      {active.files.items.map((f) => (
                        <li key={f.path}>
                          <code className="gs-path">{f.path}</code>
                          <span className="gs-path-note">{f.note}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {active.note && <p className="gs-note">{active.note}</p>}

                {active.figure2 && <Figure {...active.figure2} />}

                {active.fixes && (
                  <section className="gs-fixes">
                    <h3>If it does not work</h3>
                    <ul>
                      {active.fixes.map((f) => (
                        <li key={f.p}><strong>{f.p}</strong> {f.f}</li>
                      ))}
                    </ul>
                  </section>
                )}

                {active.next && (
                  <div className="gs-next">
                    <div className="gs-next-links">
                      <Link to="/documentation" className="text-link">Reference guides</Link>
                      <Link to="/flight" className="text-link">One flight, start to finish</Link>
                      <Link to="/airline-packs" className="text-link">Airline packs</Link>
                    </div>
                    <Link to="/download" className="btn btn-primary">Download for Windows</Link>
                  </div>
                )}

                <div className="gs-nav">
                  {step > 0 ? (
                    <button type="button" className="btn btn-secondary" onClick={() => go(step - 1, { focusHeading: true })}>
                      Back
                    </button>
                  ) : (
                    <span aria-hidden="true" />
                  )}
                  {step < lastIndex && (
                    <button type="button" className="btn btn-primary" onClick={() => go(step + 1, { focusHeading: true })}>
                      Next step
                    </button>
                  )}
                </div>
              </article>
            </div>
          </div>
        </div>
      </section>
    </>
  );
}
