import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import useLatestVersion from '../hooks/useLatestVersion.js';
import { PAGE_TITLES } from '../config/seo.js';
import { shotWebp, shotWebpSet } from '../config/shots.js';
import Reveal from '../components/Reveal.jsx';
import FreeProTable from '../components/FreeProTable.jsx';
import HearTheCrew from '../components/HearTheCrew.jsx';
import TryFirstOfficer from '../components/TryFirstOfficer.jsx';
import { useProPage } from '../hooks/useProPage.js';
import {
  PRICE_EUR,
  PRICE_SMALL,
  PRICE_TAX_LINE,
  PRICE_TAX_NOTE,
  PRO_COMING_SOON,
  PRO_COMING_SOON_NOTE,
  PRO_ITEMS,
  PRO_EXTRAS,
  FREE_ITEMS,
  PRO_PACK_COUNT,
  SIMS,
  XPLANE_LINE,
} from '../data/proOffer.js';
import './home.css';

/* Four chapters, each with a real OPS ROOM 0.99.0 screen captured on
   2026-12-30 from the installed build. The hero uses the 150% DPI capture;
   the chapters use the 100% captures. */
const CHAPTERS = [
  {
    id: 'crew',
    num: '01',
    label: 'First officer',
    title: 'Four first officers. Not one generic voice.',
    body: [
      'Iris, Miles, Sana and Rex each have their own face, voice and personality. They answer PTT commands for gear, flaps, heading, speed, altitude, autopilot and lights, run callouts from taxi to shutdown, and remember the hours you fly together.',
    ],
    points: [
      '4 characters: Iris, Miles, Sana and Rex',
      'PTT commands for 7 aircraft systems',
      'Hush, favourite per airline and incoming calls',
      'Works on MSFS and X-Plane 12',
    ],
    shot: 'crew-099.png',
    alt: 'OPS ROOM 0.99 Crew page with Iris, Miles, Rex and Sana and the list of Pro features',
    caption: 'Crew page in OPS ROOM 0.99 at 100% scaling. Free tier shows the preview; Pro opens the full roster.',
  },
  {
    id: 'cabin-ground',
    num: '02',
    label: 'Cabin and ground',
    title: 'The cabin and the ramp keep pace with you.',
    body: [
      'Cabin service timeline, PA quality score, special passengers and airline SOP packs run off the same sim events as the announcer. On the ground, one press runs the GSX departure, arrival or turnaround flow on MSFS with GSX Pro, and every service is logged against the flight. X-Plane 12 uses its own native nine-step turnaround.',
    ],
    points: [
      'Cabin timeline, PA score and special passengers',
      'GSX flows on MSFS with GSX Pro',
      'X-Plane 12 native nine-step turnaround',
      'Live taxi route and follow-me on the map',
    ],
    shot: 'ground-099.png',
    alt: 'OPS ROOM 0.99 Ground Control with the turnaround status, service sequence and GSX panel',
    caption: 'Ground Control in OPS ROOM 0.99. GSX runs on MSFS with GSX Pro; X-Plane 12 has a native turnaround.',
  },
  {
    id: 'career',
    num: '03',
    label: 'Career and fleet',
    title: 'Seven ranks. Real gates. Your own airline.',
    body: [
      'Every career starts as a Cadet. Hours, sectors, landing quality, pay and reputation move you toward Check Captain. Free stops at Second Officer with one profile. Pro opens First Officer through Check Captain, up to 8 profiles, extra contracts, type ratings and duty lines built from real airline schedules where available. Completed flights also build a fleet hangar, with wear and service costs.',
    ],
    points: [
      '7 ranks from Cadet to Check Captain',
      '1 profile free, up to 8 with Pro',
      'Duty lines from real schedules, with a fictional fallback',
      'Fleet hangar with per-airframe wear and service',
    ],
    shot: 'career-099.png',
    alt: 'OPS ROOM 0.99 Career page with the Cadet rank, career record, contract and type ratings',
    caption: 'Career in OPS ROOM 0.99. Cadet and Second Officer are free; Pro opens First Officer and above.',
  },
  {
    id: 'packs',
    num: '04',
    label: 'Packs, logbook and stream',
    title: 'Your airline on the tablet. Your flights on every PC.',
    body: [
      `146 airline packs are in the library. Six are free: DLH, BAW, UAE, BWA, QXE and VOZ. Pro adds the other ${PRO_PACK_COUNT}, extra theme packs and the airline background library. Your logbook, career, scratchpad and aircraft bindings sync across your PCs, and the streamer kit gives you OBS overlays and an opt-in live flight page.`,
    ],
    points: [
      `146 airline packs: 6 free, ${PRO_PACK_COUNT} with Pro`,
      'Extra theme packs and airline backgrounds',
      'Cloud sync and A4 PDF logbook export',
      'OBS overlays and live flight page',
    ],
    shot: 'packs-099.png',
    alt: 'OPS ROOM 0.99 Theme and airline packs page with the theme pack list and licence box',
    caption: 'Theme and airline packs in OPS ROOM 0.99.',
  },
];

const FAQ = [
  {
    q: 'Is OPS ROOM free?',
    a: 'Yes. The free app includes every VATSIM module, Status Board, Dispatch, Briefing, Flight Watch, Black Box, a local logbook, local announcer voices and 6 airline packs. No OPS ROOM account is needed. VATSIM features stay free forever.',
  },
  {
    q: 'What does Pro add?',
    a: 'Four first officers with PTT commands and callouts, cabin service and passengers, First Officer through Check Captain ranks, up to 8 career profiles, a fleet hangar, live taxi guidance, a diversion report, GSX automation and X-Plane turnaround, 140 more airline packs, cloud voices, speech recognition training, cloud logbook sync, OBS overlays, a live flight page and Black Box MP4 clips up to 5 minutes.',
  },
  {
    q: 'What does Pro cost?',
    a: `€${PRICE_EUR} including VAT, paid once. That is the total charged at checkout: €${PRICE_EUR}. It is not a subscription and covers up to 6 PCs. Pro is coming soon: checkout and activation are not open yet, so nothing is charged today.`,
  },
  {
    q: 'Which simulators work?',
    a: 'Microsoft Flight Simulator 2020 and 2024, and X-Plane 12. MSFS uses FSUIPC 7 or 8, with SimConnect as a fallback. X-Plane 12 uses its local API and needs no FSUIPC. GSX Pro, the EFB app and the in-sim toolbar panel are MSFS only. X-Plane 12 has its own native ground turnaround.',
  },
  {
    q: 'Do I need VATSIM or an account?',
    a: 'No. VATSIM is optional and there is no OPS ROOM account for the free app. Core telemetry, Black Box recording, logbook and analysis work offline. Cloud sync and the streamer live page need a Pro licence and a network connection.',
  },
];

function Shot({ file, alt, width = 1600, height = 1000, sizes, priority = false }) {
  return (
    <img
      src={shotWebp(file, 800)}
      srcSet={shotWebpSet(file)}
      sizes={sizes}
      alt={alt}
      width={width}
      height={height}
      loading={priority ? 'eager' : 'lazy'}
      fetchPriority={priority ? 'high' : undefined}
      decoding="async"
    />
  );
}

export default function Home() {
  const version = useLatestVersion();
  const { enabled: proEnabled } = useProPage();

  return (
    <div className="home">
      <SEO
        title={PAGE_TITLES.home}
        description="OPS ROOM is a free flight ops suite for MSFS 2020, 2024 and X-Plane 12. Pro adds four first officers, a working cabin, a seven-rank career and 140 more airline packs for €24.99 once, up to 6 PCs."
        path="/"
      />

      {/* 1. Hero: one promise, the real Crew screen at 150% DPI, price in plain sight */}
      <section className="home-hero">
        <div className="container">
          <div className="home-hero-grid">
            <div className="home-hero-copy">
              <p className="home-kicker">OPS ROOM Pro · MSFS 2020, 2024 and X-Plane 12</p>
              <h1>A first officer who knows your airline.</h1>
              <p className="lead">
                OPS ROOM is a free flight ops suite. Pro adds four first officers, a working cabin,
                a seven-rank career and 140 more airline packs. One payment of €{PRICE_EUR}, on up to 6 PCs.
              </p>
              <div className="btn-row">
                <Link to="/download" className="btn btn-primary">Download free</Link>
                <a href="#hear-it" className="btn btn-secondary">Hear the crew</a>
              </div>
              <ul className="home-hero-sims" aria-label="Supported simulators">
                {SIMS.map((sim) => <li key={sim}>{sim}</li>)}
              </ul>
              <p className="home-hero-meta small faint">
                Free app · Pro is coming soon · Windows 10 and 11 · Build v{version}
              </p>
            </div>

            <figure className="home-hero-shot">
              <Shot
                file="crew-099-150.png"
                alt="OPS ROOM 0.99 Crew page at 150% display scaling, with Iris, Miles, Rex and Sana and the list of Pro features"
                sizes="(max-width: 640px) calc(100vw - 40px), (max-width: 980px) calc(100vw - 80px), 640px"
                priority
              />
              <figcaption>Crew page in OPS ROOM 0.99 at 150% Windows scaling. The full roster opens with Pro.</figcaption>
            </figure>
          </div>

          <ul className="home-facts" aria-label="OPS ROOM facts">
            <li className="home-fact"><strong>4</strong><span>first officers with voices and PTT</span></li>
            <li className="home-fact"><strong>146</strong><span>airline packs. 6 free, 140 with Pro</span></li>
            <li className="home-fact"><strong>7</strong><span>career ranks, Cadet to Check Captain</span></li>
            <li className="home-fact"><strong>6</strong><span>PCs on one Pro licence</span></li>
          </ul>
        </div>
      </section>

      {/* 2. Real proof: voice-test clips and the live first officer relay */}
      <section className="section home-proof" id="hear-it" aria-labelledby="proof-title">
        <div className="container">
          <Reveal className="home-head">
            <p className="home-kicker">Hear it</p>
            <h2 id="proof-title">Press play. Then type a line.</h2>
            <p>
              Five clips from the OPS ROOM voice test, then a live try of the public first officer
              relay. Type a line and pick one of the four voices.
            </p>
          </Reveal>
          <div className="home-proof-grid">
            <Reveal><HearTheCrew /></Reveal>
            <Reveal delay={80}><TryFirstOfficer /></Reveal>
          </div>
        </div>
      </section>

      {/* 3. Free vs Pro: what changes when a free user pays */}
      <section className="section home-compare-section" id="compare" aria-labelledby="compare-title">
        <div className="container home-compare">
          <Reveal className="home-head">
            <p className="home-kicker">Free vs Pro</p>
            <h2 id="compare-title">What changes when you pay.</h2>
            <p>
              Free is not a trial. Pro adds the crew, the cabin, the career, the packs and the tools
              that connect your flights.
            </p>
          </Reveal>
          <Reveal delay={60}>
            <FreeProTable />
          </Reveal>
        </div>
      </section>

      {/* 4. Pro chapters with real 0.99 screens */}
      <section className="section home-pro" id="pro" aria-labelledby="pro-title">
        <div className="container">
          <Reveal className="home-head">
            <p className="home-kicker">Inside Pro</p>
            <h2 id="pro-title">What Pro adds, screen by screen.</h2>
            <p>
              Every screen here is from OPS ROOM 0.99. Where you see a PRO label, that section opens
              when a licence is active.
            </p>
          </Reveal>

          <div className="home-chapters">
            {CHAPTERS.map((ch, i) => (
              <Reveal as="article" key={ch.id} className={`home-chapter${i % 2 ? ' is-flip' : ''}`}>
                <figure className="home-chapter-shot">
                  <Shot
                    file={ch.shot}
                    alt={ch.alt}
                    sizes="(max-width: 900px) calc(100vw - 40px), 600px"
                  />
                  <figcaption>{ch.caption}</figcaption>
                </figure>
                <div className="home-chapter-copy">
                  <p className="home-chapter-num"><span>{ch.num}</span>{ch.label}</p>
                  <h3>{ch.title}</h3>
                  {ch.body.map((line) => <p key={line}>{line}</p>)}
                  <ul className="home-points">
                    {ch.points.map((pt) => <li key={pt}>{pt}</li>)}
                  </ul>
                </div>
              </Reveal>
            ))}
          </div>

          <Reveal className="home-also">
            <h3>Also in Pro</h3>
            <ul>
              {PRO_EXTRAS.map((line) => <li key={line}>{line}</li>)}
            </ul>
          </Reveal>
        </div>
      </section>

      {/* 5. Price and licence: plain total, VAT wording, availability */}
      <section className="section home-price" id="price" aria-labelledby="price-title">
        <div className="container home-price-grid">
          <Reveal className="home-price-copy">
            <p className="home-kicker">The licence</p>
            <h2 id="price-title">One payment. Six PCs.</h2>
            <p className="home-price-big">
              <span className="home-price-cur">€</span>{PRICE_EUR}
            </p>
            <p className="home-price-tax">{PRICE_TAX_LINE}</p>
            <p className="home-price-small">{PRICE_SMALL}</p>
            <p className="home-price-vat">{PRICE_TAX_NOTE}</p>
            <div className="home-price-state">
              <span className="pill pill--warn"><span className="dot" aria-hidden="true" /> Coming soon</span>
              <span>{PRO_COMING_SOON} {PRO_COMING_SOON_NOTE}</span>
            </div>
            <div className="btn-row home-price-actions">
              <Link to="/download" className="btn btn-primary">Download free</Link>
              {proEnabled && <Link to="/pro" className="btn btn-secondary">Open the Pro page</Link>}
            </div>
          </Reveal>
          <Reveal className="home-price-list" delay={80}>
            <h3>Everything in Pro</h3>
            <ul>
              {PRO_ITEMS.map((item) => <li key={item.id}>{item.title}</li>)}
              <li>Early access to unfinished features</li>
              <li>One licence for up to 6 PCs</li>
            </ul>
            <p className="home-price-list-note">
              Free keeps every VATSIM module, local voices, 6 airline packs and the local logbook.
            </p>
          </Reveal>
        </div>
      </section>

      {/* 6. The free app stays free */}
      <section className="section home-free" id="free" aria-labelledby="free-title">
        <div className="container home-free-grid">
          <Reveal className="home-free-copy">
            <p className="home-kicker">Free download</p>
            <h2 id="free-title">The free app is not a trial.</h2>
            <p>
              Download the suite, fly with VATSIM, record Black Box, keep a local logbook and use
              six airline packs. No account is needed.
            </p>
            <div className="btn-row">
              <Link to="/download" className="btn btn-primary">Download free</Link>
              <Link to="/features" className="text-link">See every module</Link>
            </div>
          </Reveal>
          <Reveal delay={80}>
            <ul className="home-free-list">
              {FREE_ITEMS.map((line) => <li key={line}>{line}</li>)}
            </ul>
          </Reveal>
        </div>
      </section>

      {/* 7. Setup */}
      <section className="section home-setup" id="setup" aria-labelledby="setup-title">
        <div className="container">
          <Reveal className="home-head">
            <p className="home-kicker">Setup</p>
            <h2 id="setup-title">Two sims. One app.</h2>
          </Reveal>
          <div className="home-setup-grid">
            <Reveal className="home-setup-card">
              <h3>MSFS 2024 and MSFS 2020</h3>
              <p>
                Install FSUIPC 7 or 8 before your first flight. SimConnect works as a fallback for
                basic data. GSX Pro, the EFB app and the in-sim toolbar panel are MSFS only.
              </p>
              <Link to="/getting-started" className="text-link">MSFS setup guide</Link>
            </Reveal>
            <Reveal className="home-setup-card" delay={80}>
              <h3>X-Plane 12</h3>
              <p>{XPLANE_LINE} Ground Control uses the X-Plane native ground turnaround.</p>
              <Link to="/getting-started" className="text-link">X-Plane 12 setup</Link>
            </Reveal>
          </div>
        </div>
      </section>

      {/* 8. FAQ */}
      <section className="section home-faq" id="faq" aria-labelledby="home-faq-title">
        <div className="container home-faq-grid">
          <Reveal className="home-faq-head">
            <p className="home-kicker">Questions</p>
            <h2 id="home-faq-title">Before you buy.</h2>
            <Link to="/faq" className="text-link">All questions</Link>
          </Reveal>
          <div className="home-faq-list">
            {FAQ.map((row) => (
              <details key={row.q} className="home-faq-item">
                <summary className="home-faq-q">
                  <span>{row.q}</span>
                  <span className="home-faq-plus" aria-hidden="true" />
                </summary>
                <p className="home-faq-a">{row.a}</p>
              </details>
            ))}
          </div>
        </div>
      </section>
    </div>
  );
}
