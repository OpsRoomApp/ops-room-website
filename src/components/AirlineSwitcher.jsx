import { useState } from 'react';
import { AIRLINE_LOOKS, LOOK_SCREENS } from '../data/airlines.js';
import './feature-moments.css';

export default function AirlineSwitcher() {
  const [lookId, setLookId] = useState('lufthansa');
  const [screenId, setScreenId] = useState('status-board');

  const look = AIRLINE_LOOKS.find((item) => item.id === lookId) || AIRLINE_LOOKS[0];
  const screen = LOOK_SCREENS.find((item) => item.id === screenId) || LOOK_SCREENS[0];
  const src = `/screenshots/${look.id}-${screen.id}.webp`;

  return (
    <div className="fm-card fm-airline" aria-label="Airline theme switcher">
      <div className="fm-airline-controls">
        <div className="fm-switch-group" role="group" aria-label="Choose an airline look">
          <p className="fm-kicker">Choose an airline look</p>
          <div className="fm-switch-row">
            {AIRLINE_LOOKS.map((item) => (
              <button
                key={item.id}
                type="button"
                className={`fm-look-btn${item.id === lookId ? ' is-active' : ''}`}
                aria-pressed={item.id === lookId}
                onClick={() => setLookId(item.id)}
              >
                <img src={item.logo} alt="" width="22" height="22" loading="lazy" />
                <span>{item.label}</span>
              </button>
            ))}
          </div>
        </div>
        <div className="fm-switch-group" role="group" aria-label="Choose a screen">
          <p className="fm-kicker">Choose an app screen</p>
          <div className="fm-switch-row fm-switch-row--screens">
            {LOOK_SCREENS.map((item) => (
              <button
                key={item.id}
                type="button"
                className={`fm-screen-btn${item.id === screenId ? ' is-active' : ''}`}
                aria-pressed={item.id === screenId}
                onClick={() => setScreenId(item.id)}
              >{item.label}</button>
            ))}
          </div>
        </div>
      </div>

      <div className="fm-airline-frame">
        <div className="fm-airline-frame-head">
          <span className="fm-airline-brand">
            <img src={look.logo} alt="" width="22" height="22" />
            {look.label}
          </span>
          <span className="fm-airline-frame-tag" aria-live="polite">{screen.label}</span>
        </div>
        <figure className="fm-airline-shot">
          <img
            key={src}
            src={src}
            alt={`${look.label} ${screen.label.toLowerCase()} screen from OPS ROOM 0.99.`}
            width="1440"
            height="900"
            loading="lazy"
            decoding="async"
          />
        </figure>
      </div>
      <p className="fm-hint">The same app, repainted by the active airline. Four looks from OPS ROOM 0.99.</p>
    </div>
  );
}
