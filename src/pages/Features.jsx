import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
import { shotWebp, shotWebpSet } from '../config/shots.js';
import FirstOfficerChat from '../components/FirstOfficerChat.jsx';
import CabinBoard from '../components/CabinBoard.jsx';
import ChecklistDemo from '../components/ChecklistDemo.jsx';
import CockpitRadio from '../components/CockpitRadio.jsx';
import AirlineSwitcher from '../components/AirlineSwitcher.jsx';
import CareerRanks from '../components/CareerRanks.jsx';
import AnnouncementPlayer from '../components/AnnouncementPlayer.jsx';
import HomeLivePanel from '../components/HomeLivePanel.jsx';
import './home.css';
import './features.css';

function Shot({ file, alt, label, crop, flip = false }) {
  return (
    <figure className={`shot-visual${flip ? ' shot-visual--flip' : ''}`}>
      <div className="shot-visual-frame">
        <img
          src={shotWebp(file, 800)}
          srcSet={shotWebpSet(file)}
          sizes="(max-width: 1280px) calc(100vw - 40px), 1120px"
          alt={alt}
          width={1600}
          height={1000}
          loading="lazy"
          decoding="async"
        />
      </div>
      {crop ? (
        <div className="shot-visual-detail" aria-hidden="true" style={{ '--crop': crop }}>
          <img src={shotWebp(file, 400)} alt="" width={400} height={250} loading="lazy" decoding="async" />
        </div>
      ) : null}
      {label ? (
        <figcaption className="shot-visual-chip"><span className="shot-visual-chip-dot" aria-hidden="true" />{label}</figcaption>
      ) : null}
    </figure>
  );
}

function DirectShot({ src, alt, label, crop, flip = false }) {
  return (
    <figure className={`shot-visual${flip ? ' shot-visual--flip' : ''}`}>
      <div className="shot-visual-frame">
        <img src={src} alt={alt} width={1440} height={900} loading="lazy" decoding="async" />
      </div>
      {crop ? (
        <div className="shot-visual-detail" aria-hidden="true" style={{ '--crop': crop }}>
          <img src={src} alt="" width={1440} height={900} loading="lazy" decoding="async" />
        </div>
      ) : null}
      {label ? (
        <figcaption className="shot-visual-chip"><span className="shot-visual-chip-dot" aria-hidden="true" />{label}</figcaption>
      ) : null}
    </figure>
  );
}

function Head({ tag, pro = false, title, line, id }) {
  return (
    <div className="hp-head">
      <p className="hp-tag">{tag}{pro && <span>Pro</span>}</p>
      <h2 id={id}>{title}</h2>
      <p>{line}</p>
    </div>
  );
}

export default function Features() {
  return (
    <div className="fx-page">
      <SEO
        title={PAGE_TITLES.features}
        description="Try the real OPS ROOM feature moments: first officer chat, cabin boarding map, checklist, radio clip, airline theme switcher, career ranks and live VATSIM FIDS."
        path="/features"
      />

      <section className="page fx-intro">
        <div className="container">
          <div className="hp-head">
            <p className="hp-tag">Inside the app</p>
            <h1>See each <span className="tone-acc">feature work.</span></h1>
            <p>Real OPS ROOM screens with live moments you can try in the browser before you install.</p>
          </div>
        </div>
      </section>

      <section className="hp-section" id="fx-first-officer" aria-labelledby="fx-fo-title">
        <div className="container">
          <Head
            id="fx-fo-title"
            tag="Talking first officer on board"
            pro
            title={<>Your first officer <span className="tone-acc">talks back.</span></>}
            line="Four voices answer on push to talk and remember your flights. Type a question below and read the reply."
          />
          <DirectShot src="/screenshots/lufthansa-crew.webp" alt="OPS ROOM Crew page with Iris, Miles, Sana and Rex and crew settings" label="Crew page" crop="38% 34%" />
          <div className="hp-moment"><FirstOfficerChat /></div>
        </div>
      </section>

      <section className="hp-section hp-alt" id="fx-cabin" aria-labelledby="fx-cabin-title">
        <div className="container">
          <Head
            id="fx-cabin-title"
            tag="A cabin that moves with you"
            pro
            title={<>The cabin follows <span className="tone-acc">the flight.</span></>}
            line="Passengers fill the seats while cabin crew work the aisle. Click a seat or board the whole cabin."
          />
          <DirectShot src="/screenshots/lufthansa-cabin.webp" alt="OPS ROOM cabin deck with the A320 seat plan, exits, cabin crew and boarding stage" label="Cabin deck" crop="42% 54%" />
          <div className="hp-moment"><CabinBoard /></div>
        </div>
      </section>

      <section className="hp-section" id="fx-radio" aria-labelledby="fx-radio-title">
        <div className="container">
          <Head
            id="fx-radio-title"
            tag="Cockpit radio and cabin audio"
            title={<>Real voices from <span className="tone-acc">the flight deck.</span></>}
            line="Play a real departure call from the app, then hear a real airline cabin announcement."
          />
          <Shot file="announcer-099.png" alt="OPS ROOM Announcer page with cabin crew, passengers and cabin service controls" label="Announcer" crop="40% 30%" />
          <div className="hp-moment">
            <CockpitRadio />
            <div className="hp-audio"><AnnouncementPlayer /></div>
          </div>
        </div>
      </section>

      <section className="hp-section hp-alt" id="fx-theme" aria-labelledby="fx-theme-title">
        <div className="container">
          <Head
            id="fx-theme-title"
            tag="Airline themes and liveries"
            title={<>One app, <span className="tone-acc">four liveries.</span></>}
            line="Switch from Lufthansa to easyJet or Austrian and watch the accent, background and logo repaint the app. Pick a look and a screen to see the real capture change."
          />
          <AirlineSwitcher />
        </div>
      </section>

      <section className="hp-section" id="fx-checklist" aria-labelledby="fx-checklist-title">
        <div className="container">
          <Head
            id="fx-checklist-title"
            tag="Checklists, flows and procedures"
            title={<>Checks that tick <span className="tone-acc">with the flight.</span></>}
            line="Tick each item yourself or run the flow. Every check updates the progress bar."
          />
          <Shot file="briefing-098.png" alt="OPS ROOM Briefing page with weather, NOTAMs, fuel and operational briefing sections" label="Briefing" crop="54% 22%" />
          <div className="hp-moment"><ChecklistDemo /></div>
        </div>
      </section>

      <section className="hp-section hp-alt" id="fx-career" aria-labelledby="fx-career-title">
        <div className="container">
          <Head
            id="fx-career-title"
            tag="Career, ranks and pay"
            pro
            title={<>A career that follows <span className="tone-acc">every sector.</span></>}
            line="Seven ranks, eight profiles and pay that grows with every landing. Move the slider to see the next gate."
          />
          <DirectShot src="/screenshots/lufthansa-career.webp" alt="OPS ROOM Career page with rank progress, pay totals and passenger experience" label="Career page" crop="42% 36%" />
          <div className="hp-moment"><CareerRanks /></div>
        </div>
      </section>

      <section className="hp-section" id="fx-live" aria-labelledby="fx-live-title">
        <div className="container">
          <Head
            id="fx-live-title"
            tag="Live board and FIDS"
            title={<>The VATSIM board <span className="tone-acc">is live.</span></>}
            line="Search any airport for departures and arrivals from the real VATSIM feed. The FIDS and live map are free forever."
          />
          <HomeLivePanel />
        </div>
      </section>

      <section className="fx-close">
        <div className="container">
          <h2>Try it <span className="tone-acc">in the app.</span></h2>
          <div className="btn-row">
            <Link to="/download" className="btn btn-primary">Download for Windows</Link>
            <Link to="/pro" className="text-link">See what Pro adds</Link>
          </div>
        </div>
      </section>
    </div>
  );
}
