import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
import './secondary-a.css';

const FAQS = [
  {
    q: 'Which simulators does OPS ROOM support?',
    a: 'Microsoft Flight Simulator 2020 and 2024, and X-Plane 12 (12.1.1 or later). Pick your simulator in Settings › Simulator. MSFS uses FSUIPC 7 or 8, with SimConnect as a fallback. X-Plane 12 connects through its local API: load a flight and allow local traffic in the X-Plane Network settings.'
  },
  {
    q: 'How do I connect X-Plane 12?',
    a: 'Install OPS ROOM on the same PC as X-Plane 12 and open Settings › Simulator. Pick X-Plane 12, load a flight in X-Plane, and allow local traffic in the X-Plane Network settings. No FSUIPC is needed. Telemetry, Flight Watch, Black Box, logbook, dispatch, announcements and radio tuning work on X-Plane 12.'
  },
  {
    q: 'Which features are MSFS only?',
    a: 'GSX Pro and Ground Control, the MSFS 2024 EFB app, the in-sim toolbar panel, the aircraft adapters (Fenix, PMDG, iniBuilds, FBW) and in-sim replay. On X-Plane 12 you get telemetry, Flight Watch, Black Box, logbook, dispatch, announcements and radio tuning.'
  },
  {
    q: 'Do I need FSUIPC to run OPS ROOM?',
    a: 'FSUIPC 7 or 8 is required for telemetry and aircraft data in Microsoft Flight Simulator. SimConnect works as a fallback for basic MSFS data, but FSUIPC provides the full feature set including Fenix, PMDG, iniBuilds and FBW aircraft bindings. X-Plane 12 needs no FSUIPC: it uses the X-Plane local API.'
  },
  {
    q: 'Which aircraft are supported?',
    a: 'Fenix A320, PMDG 737 / 777, iniBuilds A300 / A320neo / A330 / A350, FlyByWire A32NX, Headwind A330-900, and any default MSFS aircraft. Each aircraft has a custom adapter that maps sim variables to OPS ROOM telemetry channels.'
  },
  {
    q: 'Does OPS ROOM work on Xbox or cloud streaming?',
    a: 'No. OPS ROOM is a Windows desktop application. Microsoft Flight Simulator (with FSUIPC or SimConnect) or X-Plane 12 must run on the same machine. Xbox, cloud streaming, and remote installations are not supported.'
  },
  {
    q: 'Why does Windows Defender flag the installer?',
    a: 'Security tools sometimes warn about new or unsigned apps. Before you run the installer, check that its hash matches the SHA-256 shown on the Downloads page. The source code is published at github.com/OpsRoomApp. The portable ZIP needs no installation.'
  },
  {
    q: 'How do I connect SimBrief?',
    a: 'Go to Settings › Integrations › SimBrief and enter your SimBrief username or numeric pilot ID. OPS ROOM will fetch your latest OFP, weather, and NOTAMs. You can also import a specific flight by OFP ID from the Dispatch module.'
  },
  {
    q: 'How does the Black Box recorder work?',
    a: 'The Black Box continuously records telemetry at the configured sample rate. Recordings are stored as a local SQLite database on your PC. You can replay any recorded flight in Black Box with a scrubbable timeline. Black Box data is never uploaded anywhere.'
  },
  {
    q: 'Can I use OPS ROOM without VATSIM?',
    a: 'Yes. VATSIM integration is optional. The FIDS module shows VATSIM traffic when connected, but every other module works independently of any online network. The Live Map module shows your ownship position regardless of VATSIM connection.'
  },
  {
    q: 'Does OPS ROOM require an internet connection?',
    a: 'An internet connection is needed for SimBrief fetching, ChartFox/Navigraph charts, VATSIM data, CPDLC, and update checks. Core telemetry, Black Box recording, logbook, and analysis work fully offline. You can disable online features in Settings.'
  },
  {
    q: 'How do I update OPS ROOM?',
    a: 'OPS ROOM checks opsroom.live for new versions on startup. When an update is available, you will see a notification in the status bar. Download the new installer or portable ZIP from the Download page. The updater validates SHA256 checksums before installing.'
  },
  {
    q: 'Where are my flight records stored?',
    a: 'All app data stays local. Settings, logs and WebView2 data live in %LOCALAPPDATA%\\Ops Room\\, and Black Box recordings and your logbook stay on your PC. Nothing is synced to a cloud service unless you turn on the Pro cloud logbook or opt in to public visibility.'
  },
  {
    q: 'How do I report a bug?',
    a: 'Join our Discord server or email support@opsroom.live. Include your OPS ROOM version, aircraft, simulator version, FSUIPC version, and a description of the issue. Log files from the app data folder are helpful for diagnostics.'
  },
  {
    q: 'How do I get a flight recorder and landing replay in MSFS?',
    a: 'MSFS has no built-in flight replay tool, so the common solution is a third-party flight recorder. OPS ROOM Black Box continuously records every flight as a local SQLite database and replays it in the Flight Analysis module with a scrubbable timeline, landing analysis, G-loading and CSV, GPX and KML export. It works with Microsoft Flight Simulator 2020 and 2024 and with X-Plane 12.'
  },
  {
    q: 'Is there a free MSFS flight tracker?',
    a: 'Yes. OPS ROOM is free during public beta and tracks every flight automatically through the Black Box recorder. Your flights appear on the community Live Map and leaderboard if you opt into public visibility, with flight hours, landing rate and best landing tracked across pilots.'
  },
  {
    q: 'How do I get a dispatch OFP in Microsoft Flight Simulator?',
    a: 'OPS ROOM Dispatch pulls your latest OFP from SimBrief, then scores routes against your aircraft type and ATC, cross-checks fuel and alternates, and gives you a signed loadsheet workflow before departure. The briefing module renders the full OFP with charts, weather, METAR and TAF in one signed view.'
  },
  {
    q: 'What is the best MSFS 2024 EFB app?',
    a: 'For a full cockpit ops suite, OPS ROOM runs as a native app inside the MSFS 2024 EFB and as a toolbar panel in both MSFS 2020 and 2024. It covers dispatch, FIDS, Black Box, RAAS, announcements and GSX automation. The EFB app and the toolbar panel are MSFS only. On X-Plane 12, OPS ROOM runs in the desktop app, a browser or a tablet. See the best MSFS 2024 EFB apps guide on this site for a comparison with Navigraph, Sky4Sim and the others.'
  },
  {
    q: 'Is OPS ROOM free?',
    a: `OPS ROOM is free. VATSIM features stay free forever. 6 announcement packs are free: DLH, BAW, UAE, BWA, QXE, VOZ. Pro is coming soon. When it opens it will cost €24.99 including VAT, once, not a subscription, for up to 6 PCs, and will add first officer and cabin crew voices, 140 more packs, pilot career, cloud logbook and streamer kit. Checkout and activation are not open yet.`
  }
];

export default function FAQ() {
  return (
    <>
      <SEO title={PAGE_TITLES.faq} description="Frequently asked questions about OPS ROOM. Installation, aircraft support, integrations, Black Box, and troubleshooting." path="/faq" />

      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{
          __html: JSON.stringify({
            '@context': 'https://schema.org',
            '@type': 'FAQPage',
            mainEntity: FAQS.map((item) => ({
              '@type': 'Question',
              name: item.q,
              acceptedAnswer: { '@type': 'Answer', text: item.a },
            })),
          }),
        }}
      />

      <section className="page">
        <div className="container container--narrow">
          <div className="page-head">
            <h1>Frequently asked questions.</h1>
          </div>

          <div className="faq-list">
            {FAQS.map((item, i) => (
              <details key={i} className="faq-item">
                <summary className="faq-q">
                  <span>{item.q}</span>
                  <span className="faq-chevron" aria-hidden="true" />
                </summary>
                <p className="faq-a">{item.a}</p>
              </details>
            ))}
          </div>

          <div className="faq-foot">
            <div className="btn-row">
              <Link to="/support" className="btn btn-secondary btn-sm">Contact support</Link>
              <Link to="/discord" className="btn btn-ghost btn-sm">Join the Discord</Link>
            </div>
          </div>
        </div>
      </section>
    </>
  );
}
