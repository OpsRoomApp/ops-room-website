import { AIRLINE_LOOKS } from '../data/airlines.js';
import './feature-moments.css';

/*
 * Four real OPS ROOM captures, one per airline theme. No fake switcher and
 * no floating crop panel. Each shot is the current app build with the airline
 * override set on the Announcer page.
 */
export default function AirlineSwitcher() {
  return (
    <div className="fm-airline-showcase" aria-label="Airline themes in OPS ROOM">
      {AIRLINE_LOOKS.map((look, index) => (
        <figure className="fm-airline-card" key={look.id}>
          <div className="fm-airline-frame">
            <img
              src={look.image}
              alt={look.alt}
              width={1600}
              height={1000}
              loading="lazy"
              decoding="async"
            />
          </div>
          <figcaption className="fm-airline-cap">
            <span className="fm-airline-no">{String(index + 1).padStart(2, '0')}</span>
            <span className="fm-airline-name">{look.name}</span>
            <span className="fm-airline-code">{look.code}</span>
          </figcaption>
        </figure>
      ))}
    </div>
  );
}
