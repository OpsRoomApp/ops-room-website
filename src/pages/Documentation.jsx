import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
import './docs.css';

const GUIDES = [
  {
    id: 'aircraft',
    title: 'Aircraft setup',
    summary: 'Native MSFS adapters for the four aircraft used in production. SimConnect for other MSFS aircraft. X-Plane 12 reads standard datarefs.',
    steps: [
      {
        h: 'Fenix A320',
        body: 'FSUIPC 7 or 8 with the Fenix adapter enabled. Sidestick, rudder pedals, FCU and MCP bindings are exposed at 24 Hz. Telemetry export must be enabled in the Fenix configuration page.',
      },
      {
        h: 'PMDG 737 / 777',
        body: 'FSUIPC 7 or 8 with the PMDG adapter. Full MCP, EFIS, yoke and tiller bindings. The 777 SDK has its own EULA acceptance; you must opt in once before the adapter activates.',
      },
      {
        h: 'iniBuilds A300 / A320',
        body: 'FCU, MCP and fly-by-wire bindings via FSUIPC. No additional licence step is required.',
      },
      {
        h: 'FBW A320',
        body: 'FCU, MCP and sidestick bindings via FSUIPC. The FBW community fork is fully supported.',
      },
      {
        h: 'Generic (any MSFS aircraft)',
        body: 'SimConnect basics always work. You give up the per-aircraft MCP and sidestick bindings, but keep position, attitude, airspeed, vertical speed, heading, altitude and fuel state.',
      },
      {
        h: 'X-Plane 12',
        body: 'Choose X-Plane 12 (12.1.1 or later) in Settings › Simulator. OPS ROOM reads standard X-Plane 12 datarefs through its local API on port 8086. No FSUIPC or aircraft adapter is needed. Load a flight and allow local traffic in the X-Plane Network settings.',
      },
    ],
  },
  {
    id: 'integrations',
    title: 'Integrations',
    summary: 'Opt-in only. Tokens stay in your local profile.',
    steps: [
      {
        h: 'VATSIM',
        body: 'Put your VATSIM CID and password in Settings. The FIDS module, the Map traffic overlay and the Phase tracker all read from the same VTAB feed.',
      },
      {
        h: 'SimBrief',
        body: 'Put your Pilot ID in Settings. The Dispatch module fetches the latest OFP. Briefing parses both HTML and text OFP variants.',
      },
      {
        h: 'GSX Pro',
        body: 'GSX Pro works with MSFS only and must be running on the same PC. OPS ROOM drives menu actions via its COM bridge. No login steps.',
      },
      {
        h: 'Hoppie CPDLC',
        body: 'Put your Hoppie logon code in Settings. CPDLC Datalink opens the ACARS session as soon as you connect on a Hoppie-compatible callsign.',
      },
      {
        h: 'ChartFox',
        body: 'Opt in from Briefing → Charts → CONNECT. The OAuth dialog uses PKCE on a public client; the refresh token stays in your local profile. The Diagnostics endpoint in Settings shows connection state for debugging.',
      },
      {
        h: 'Navigraph',
        body: 'Put your Navigraph data in the OPS ROOM charts directory. OPS ROOM picks it up automatically when charts are needed.',
      },
    ],
  },
  {
    id: 'charts',
    title: 'Charts and procedures',
    summary: '',
    steps: [
      {
        h: 'Inside Briefing',
        body: 'Charts are grouped by ICAO. Click an airport to expand SID, STAR, APPROACH and AIRPORT GROUND categories. Each chart opens in the local PDF viewer inside OPS ROOM with zoom, pan, rotate and page navigation.',
      },
      {
        h: 'Procedures',
        body: 'The Procedures module reads an indexed copy of your airline SOP pack. Pick the active aircraft and the right checklist appears, with non-normal condition branches.',
      },
    ],
  },
  {
    id: 'troubleshoot',
    title: 'Troubleshooting',
    summary: '',
    steps: [
      {
        h: 'Simulator not detected',
        body: 'For MSFS, confirm FSUIPC 7 or 8 is installed and recognised in your Sim folder. For X-Plane 12, check the local API port in Settings › Simulator and allow local traffic in the X-Plane Network settings. Run OPS ROOM after the simulator is in a flight; the Status Board module tells you which telemetry layer is alive.',
      },
      {
        h: 'Telemetry at single-digit Hz',
        body: 'OPS ROOM prefers exclusive FSUIPC access. Close other tools that share the offset table. The Status Board shows the negotiated rate.',
      },
      {
        h: 'Fenix adapter silent',
        body: 'Inside Fenix configuration, telemetry export must be on. Restart OPS ROOM after you change Fenix settings.',
      },
      {
        h: 'ChartFox charts missing',
        body: 'Open Briefing → Charts and confirm the integration is connected. If a sub-scope is missing under Settings → Diagnostics / ChartFox, reconnect with the missing scope. The affected charts sync again on the next request.',
      },
      {
        h: 'CPDLC logon failing',
        body: 'Hoppie logon codes rotate. Put the current one in Settings. The Datalink module shows the raw failure with the upstream return code.',
      },
    ],
  },
];


export default function Documentation() {
  return (
    <section className="page page--tight">
      <SEO
        title={PAGE_TITLES.documentation}
        description="OPS ROOM installation guide, first flight walkthrough, aircraft setup, integrations, charts, procedures and troubleshooting."
        path="/documentation"
      />
      <div className="container">
        <div className="page-head">
          <h1>Reference guides.</h1>
          <p className="lead">
            New here? Start with the <Link to="/getting-started">Setup Guide</Link>. For how the
            modules work together, read the <Link to="/flight">flight story</Link>.
          </p>
        </div>

        <div className="docs-layout">
          <aside className="docs-toc" aria-label="Guide index">
            <div className="docs-toc-title">On this page</div>
            <nav>
              {GUIDES.map((g) => (
                <a key={g.id} href={`#${g.id}`} className="docs-toc-link">
                  <span>{g.title}</span>
                </a>
              ))}
            </nav>
          </aside>

          <div className="docs-body">
            {GUIDES.map((g) => (
              <section key={g.id} id={g.id} className="docs-guide">
                <div className="docs-guide-head">
                  <h2>{g.title}</h2>
                  {g.summary && <p>{g.summary}</p>}
                </div>
                <div className="docs-steps">
                  {g.steps.map((s, i) => (
                    <article key={i} className="docs-step">
                      <h3>{s.h}</h3>
                      <p>{s.body}</p>
                    </article>
                  ))}
                </div>
              </section>
            ))}
            <p className="docs-foot">
              More help: <Link to="/support">Support</Link> or <Link to="/discord">Discord</Link>.
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
