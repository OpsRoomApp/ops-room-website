import { useState, useEffect } from 'react';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
import './secondary-a.css';

const PRESS = {
  en: {
    release: 'FOR IMMEDIATE RELEASE',
    headline: 'OPS ROOM 0.74.0 Adds X-Plane 12 Support and a Pro Tier for Voice, Airline Packs and Career',
    lead: 'OPS ROOM 0.74.0 is available for Windows. The cockpit operations suite now runs with Microsoft Flight Simulator 2020 and 2024 and with X-Plane 12, and adds an optional Pro licence for cloud voices, 77 airline announcement packs and backgrounds, a pilot career, a cloud logbook and a cabin and crew simulation.',
    intro: [
      'OPS ROOM turns a home flight deck into an airline operations center. Dispatch, briefing, flight watch, flight recording, checklists, VATSIM tools and ground services sit in one workspace. It runs as a desktop app, in a browser, on a tablet or iPad over the local network, and inside MSFS as a toolbar tablet panel and the MSFS 2024 EFB app.',
      'The core app stays free, and every VATSIM feature stays free forever. Pro is one payment of 24.99 EUR and covers up to 6 PCs, with no subscription.',
    ],
    sections: [
      {
        title: 'Free on every flight',
        paragraphs: [
          'Every VATSIM feature is free: FIDS, Network, Live Map, CPDLC Datalink, Ground Control and Runway Awareness. The free app also includes Status, Dispatch, Briefing, Performance, Procedures, Kneeboard, Scratchpad, the Logbook and PIREP review, and the Black Box recorder with replay and CSV, GPX and KML export.',
          'The free Announcer plays the default announcements with local voices. One airline background is included. No account is needed, and the core features run locally on the PC.',
        ],
      },
      {
        title: 'Two simulators',
        paragraphs: [
          'OPS ROOM connects to Microsoft Flight Simulator 2020 and 2024 through FSUIPC 7 or 8, with SimConnect as a fallback, and to X-Plane 12 (12.1.1 or later) through the X-Plane local API. The simulator is chosen in Settings > Simulator. Flight Watch, Black Box, the logbook, dispatch, announcements and radio tuning work with the selected simulator.',
          'Some features are MSFS only and stay marked as such: GSX Pro and Ground Control, the MSFS 2024 EFB app, the in-sim toolbar panel, the Fenix, PMDG, iniBuilds and FlyByWire aircraft adapters, and in-sim replay. X-Plane 12 support was tested against local test responders. A flight in a running X-Plane 12 is not yet verified.',
        ],
      },
      {
        title: 'Pro tier',
        paragraphs: [
          'Pro is a one-time purchase of 24.99 EUR for up to 6 PCs. It adds cloud neural voices and cabin crew voice packs, the first officer voice with checklists, callouts and spoken commands, all 77 airline announcement packs with airline backgrounds, airline SOP packs for the first officer checklists and cabin announcements, a cabin and crew simulation, a pilot career with ranks, contracts and pay, a cloud logbook with PDF export and a live flight page, a streamer kit with OBS overlays and MP4 clip export, and GSX turnaround automation.',
          'The generic SOP pack is free. The shipped airline SOP packs for Delta, PSA and Pakistan International Airlines change only the announcement lines that public sources document. Every other item comes from the generic SOP. The pilot career uses the logbook and adds pay, bonuses, delay penalties and reputation from each completed flight.',
        ],
      },
      {
        title: 'Cabin and crew simulation',
        paragraphs: [
          'The animated cabin view shows passengers and crew from above. Passengers board, find a seat and leave at the end of the flight. The crew greets at the door, runs the secure check, serves the trolley and sees passengers off. Comfort and PA quality make up the cabin score, and the crew uniform follows the airline colour.',
          'The purser answers status and cabin-ready requests over the intercom. Door arming is read only from the PMDG 777 SDK, for doors 1L and 1R. Other aircraft report door position at most, or nothing. A door that is not armed holds the pushback and counts as a ground delay. The four seat-level readiness items are scored only when a telemetry source reports them. The door and readiness model was tested with a telemetry file and a GSX replay, not in a live MSFS flight.',
        ],
        after: '"OPS ROOM started as a handful of cockpit tools and grew into the operations center I wanted to exist," said Nishant, developer of OPS ROOM. "The core stays free, including every VATSIM feature. Pro is for pilots who want airline voices, a first officer, a career and the cabin simulation."',
      },
    ],
    availability: [
      'OPS ROOM 0.74.0 is available for Windows 10 and 11. The core app is free. Pro is 24.99 EUR as a one-time purchase and covers up to 6 PCs. Download: https://opsroom.live/download. Live demo: https://opsroom.live/demo. Airline packs: https://opsroom.live/airline-packs.',
    ],
    about: [
      'OPS ROOM is a local-first cockpit operations suite for Microsoft Flight Simulator 2020 and 2024 and X-Plane 12. It brings dispatch, briefing, performance, flight recording, VATSIM tools, ground services, cabin and crew simulation, a pilot career and a logbook into one app. It is developed by Nishant with a community of testers.',
    ],
    contact: {
      heading: 'Media contact',
      name: 'Nishant',
      discord: '@exzonom on Discord',
      url: 'https://opsroom.live',
    },
  },
  de: {
    release: 'SOFORT ZUR VERÖFFENTLICHUNG',
    headline: 'OPS ROOM 0.74.0 bringt X-Plane-12-Unterstützung und eine Pro-Stufe für Stimmen, Airline-Pakete und Karriere',
    lead: 'OPS ROOM 0.74.0 ist für Windows verfügbar. Die Cockpit-Operations-Suite läuft jetzt mit Microsoft Flight Simulator 2020 und 2024 sowie mit X-Plane 12 und ergänzt eine optionale Pro-Lizenz für Cloud-Stimmen, 77 Airline-Ansagepakete und Hintergründe, eine Pilotenkarriere, ein Cloud-Logbuch und eine Kabinen- und Crew-Simulation.',
    intro: [
      'OPS ROOM macht aus einem heimischen Flugdeck ein Airline-Operations-Center. Dispatch, Briefing, Flight Watch, Flugaufzeichnung, Checklisten, VATSIM-Werkzeuge und Bodendienste liegen in einem Arbeitsbereich. Die App läuft als Desktop-App, im Browser, auf einem Tablet oder iPad im lokalen Netzwerk und im MSFS als Tablet-Panel in der Toolbar sowie als App im MSFS-2024-EFB.',
      'Die Kern-App bleibt kostenlos, und alle VATSIM-Funktionen bleiben dauerhaft kostenlos. Pro kostet einmalig 24,99 EUR und gilt für bis zu 6 PCs, ohne Abonnement.',
    ],
    sections: [
      {
        title: 'Kostenlos in jedem Flug',
        paragraphs: [
          'Alle VATSIM-Funktionen sind kostenlos: FIDS, Network, Live Map, CPDLC Datalink, Ground Control und Runway Awareness. Die kostenlose App enthält außerdem Status, Dispatch, Briefing, Performance, Procedures, Kneeboard, Scratchpad, Logbuch und PIREP-Auswertung sowie den Black-Box-Rekorder mit Wiedergabe und Export als CSV, GPX und KML.',
          'Der kostenlose Announcer spielt die Standard-Ansagen mit lokalen Stimmen ab. Ein Airline-Hintergrund ist enthalten. Ein Konto ist nicht nötig, und die Kernfunktionen laufen lokal auf dem PC.',
        ],
      },
      {
        title: 'Zwei Simulatoren',
        paragraphs: [
          'OPS ROOM verbindet sich mit Microsoft Flight Simulator 2020 und 2024 über FSUIPC 7 oder 8, mit SimConnect als Rückfallebene, und mit X-Plane 12 (12.1.1 oder neuer) über die lokale X-Plane-API. Der Simulator wird in den Einstellungen unter Simulator gewählt. Flight Watch, Black Box, Logbuch, Dispatch, Ansagen und Funkfrequenzen arbeiten mit dem gewählten Simulator.',
          'Einige Funktionen gelten nur für MSFS und sind dort auch so gekennzeichnet: GSX Pro und Ground Control, die App im MSFS-2024-EFB, das Toolbar-Panel im Simulator, die Flugzeug-Adapter für Fenix, PMDG, iniBuilds und FlyByWire sowie die Wiedergabe im Simulator. Die X-Plane-12-Unterstützung wurde gegen lokale Test-Gegenstellen geprüft. Ein Flug in einem laufenden X-Plane 12 ist noch nicht geprüft.',
        ],
      },
      {
        title: 'Pro-Stufe',
        paragraphs: [
          'Pro kostet einmalig 24,99 EUR und gilt für bis zu 6 PCs. Enthalten sind Cloud-Sprachstimmen und Stimm-Pakete für die Kabinen-Crew, die Stimme des Ersten Offiziers mit Checklisten, Callouts und Sprachbefehlen, alle 77 Airline-Ansagepakete mit Airline-Hintergründen, Airline-SOP-Pakete für die Checklisten des Ersten Offiziers und die Kabinen-Ansagen, eine Kabinen- und Crew-Simulation, eine Pilotenkarriere mit Rängen, Verträgen und Gehalt, ein Cloud-Logbuch mit PDF-Export und einer Live-Flugseite, ein Streamer-Kit mit OBS-Overlays und MP4-Clip-Export sowie die Automatisierung des GSX-Turnarounds.',
          'Das generische SOP-Paket ist kostenlos. Die mitgelieferten Airline-SOP-Pakete für Delta, PSA und Pakistan International Airlines ändern nur die Ansagetexte, die öffentliche Quellen belegen. Alle übrigen Punkte kommen aus dem generischen SOP. Die Pilotenkarriere nutzt das Logbuch und berechnet für jeden abgeschlossenen Flug Gehalt, Boni, Verspätungsabzüge und Reputation.',
        ],
      },
      {
        title: 'Kabinen- und Crew-Simulation',
        paragraphs: [
          'Die animierte Kabinenansicht zeigt Fluggäste und Crew von oben. Fluggäste gehen an Bord, suchen sich einen Platz und verlassen das Flugzeug am Ende des Flugs. Die Crew begrüßt an der Tür, prüft die Kabine, fährt den Servicewagen und verabschiedet die Fluggäste. Komfort und Ansagequalität bilden die Kabinennote, und die Crew-Uniform folgt der Airline-Farbe.',
          'Der Purser beantwortet Status- und Bereitschaftsanfragen über die Sprechanlage. Die Türverriegelung wird nur aus dem PMDG-777-SDK gelesen, für die Türen 1L und 1R. Andere Flugzeuge melden höchstens die Türposition oder nichts. Eine nicht verriegelte Tür hält den Pushback an und zählt als Bodenverzögerung. Die vier Bereitschaftspunkte auf Sitzplatzebene werden nur gewertet, wenn eine Telemetriequelle sie meldet. Das Tür- und Bereitschaftsmodell wurde mit einer Telemetriedatei und einer GSX-Aufzeichnung geprüft, nicht in einem laufenden MSFS-Flug.',
        ],
        after: '„OPS ROOM begann als eine Handvoll Cockpit-Werkzeuge und wurde zu dem Operations-Center, das ich haben wollte", sagt Nishant, Entwickler von OPS ROOM. „Der Kern bleibt kostenlos, einschließlich aller VATSIM-Funktionen. Pro ist für Piloten gedacht, die Airline-Stimmen, einen Ersten Offizier, eine Karriere und die Kabinen-Simulation wollen."',
      },
    ],
    availability: [
      'OPS ROOM 0.74.0 ist für Windows 10 und 11 verfügbar. Die Kern-App ist kostenlos. Pro kostet einmalig 24,99 EUR und gilt für bis zu 6 PCs. Download: https://opsroom.live/download. Live-Demo: https://opsroom.live/demo. Airline-Pakete: https://opsroom.live/airline-packs.',
    ],
    about: [
      'OPS ROOM ist eine lokal arbeitende Cockpit-Operations-Suite für Microsoft Flight Simulator 2020 und 2024 und für X-Plane 12. Sie bündelt Dispatch, Briefing, Performance, Flugaufzeichnung, VATSIM-Werkzeuge, Bodendienste, Kabinen- und Crew-Simulation, eine Pilotenkarriere und ein Logbuch in einer App. Entwickelt wird sie von Nishant mit einer Community von Testern.',
    ],
    contact: {
      heading: 'Pressekontakt',
      name: 'Nishant',
      discord: '@exzonom auf Discord',
      url: 'https://opsroom.live',
    },
  },
};

function Links({ text }) {
  // Turn bare https:// URLs in plain paragraphs into real links.
  // A sentence period after a URL is not part of the link.
  const parts = text.split(/(https:\/\/[^\s]+)/g);
  return (
    <>
      {parts.map((part, i) => {
        if (!part.startsWith('https://')) return <span key={i}>{part}</span>;
        const url = part.replace(/[.,;:]+$/, '');
        const tail = part.slice(url.length);
        return (
          <span key={i}>
            <a href={url} target="_blank" rel="noopener noreferrer">
              {url}
            </a>
            {tail}
          </span>
        );
      })}
    </>
  );
}

export default function PressRelease() {
  const [lang, setLang] = useState('en');

  // Remember the reader's choice so the toggle survives navigation.
  useEffect(() => {
    const saved = window.localStorage.getItem('opsroom-press-lang');
    if (saved === 'de' || saved === 'en') setLang(saved);
  }, []);
  useEffect(() => {
    window.localStorage.setItem('opsroom-press-lang', lang);
  }, [lang]);

  const c = PRESS[lang];
  const labelFor = {
    availability: lang === 'en' ? 'Availability' : 'Verfügbarkeit',
    about: lang === 'en' ? 'About OPS ROOM' : 'Über OPS ROOM',
  };

  return (
    <>
      <SEO
        title={PAGE_TITLES.press}
        description="Press release: OPS ROOM 0.74.0 adds X-Plane 12 support and a Pro tier for voice, airline packs, career and cabin simulation. Available in English and German."
        path="/press"
      />

      <section className="page press-page">
        <div className="container container--narrow">
          <div className="page-head">
            <h1>Press release.</h1>
            <div className="press-toggle" role="group" aria-label="Press release language">
              {['en', 'de'].map((code) => (
                <button
                  key={code}
                  type="button"
                  onClick={() => setLang(code)}
                  aria-pressed={lang === code}
                  className={lang === code ? 'press-toggle-btn active' : 'press-toggle-btn'}
                >
                  {code === 'en' ? 'English' : 'Deutsch'}
                </button>
              ))}
            </div>
          </div>

          <article className="press-article">
            <p className="press-release">{c.release}</p>
            <h2 className="press-headline">{c.headline}</h2>
            <p className="press-lead"><Links text={c.lead} /></p>

            {c.intro.map((p, i) => (
              <p key={`intro-${i}`}><Links text={p} /></p>
            ))}

            {c.sections.map((section, si) => (
              <section key={`sec-${si}`} className="press-section">
                <h3>{section.title}</h3>
                {section.paragraphs.map((p, pi) => (
                  <p key={pi}><Links text={p} /></p>
                ))}
                {section.after && <p><Links text={section.after} /></p>}
              </section>
            ))}

            <section className="press-section">
              <h3>{labelFor.availability}</h3>
              {c.availability.map((p, i) => (
                <p key={i}><Links text={p} /></p>
              ))}
            </section>

            <section className="press-section">
              <h3>{labelFor.about}</h3>
              {c.about.map((p, i) => (
                <p key={i}><Links text={p} /></p>
              ))}
            </section>

            <section className="press-section press-contact">
              <h3>{c.contact.heading}</h3>
              <p>{c.contact.name}</p>
              <p>{c.contact.discord}</p>
              <p>
                <a href={c.contact.url} target="_blank" rel="noopener noreferrer">
                  {c.contact.url}
                </a>
              </p>
            </section>
          </article>
        </div>
      </section>
    </>
  );
}
