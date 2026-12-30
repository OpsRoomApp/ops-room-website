import { useEffect, useRef } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import Header from './Header.jsx';
import Footer from './Footer.jsx';
import { ProPageProvider } from './ProGate.jsx';

/*
 * Deep links (round 0.69.0 cleanup).
 * The prerendered HTML already holds the anchor targets (for example
 * /flight#phase-7), but React mounts with createRoot and rebuilds that HTML,
 * so the browser's own jump on load finds no target and does not retry.
 * This hook runs the jump after React has painted: on a cold load or a reload
 * with a hash, and when a link from another route arrives with a hash.
 * It uses the same landing position as a tap on an in-page anchor
 * (scroll-padding-top on html + scroll-margin-top on the target).
 * Same-page anchor clicks are left to the browser, so their smooth scroll
 * stays as it is.
 */
function useHashJump() {
  const { pathname, hash } = useLocation();
  const lastPath = useRef(null);

  useEffect(() => {
    const samePage = lastPath.current === pathname;
    lastPath.current = pathname;
    if (!hash || hash.length < 2 || samePage) return undefined;

    let id;
    try {
      id = decodeURIComponent(hash.slice(1));
    } catch {
      id = hash.slice(1);
    }

    let stopped = false;
    let timer = 0;
    let el = null;
    let landedTop = null;
    let tries = 0;

    const jump = () => {
      el.scrollIntoView({ block: 'start', inline: 'nearest', behavior: 'instant' });
      landedTop = el.getBoundingClientRect().top;
    };
    const onLoad = () => {
      if (!stopped && el) jump();
    };
    // A person who scrolls or presses a key owns the page from then on.
    const events = ['wheel', 'touchstart', 'pointerdown', 'keydown'];
    const stop = () => {
      stopped = true;
    };
    events.forEach((name) => window.addEventListener(name, stop, { passive: true }));

    const tick = () => {
      if (stopped) return;
      if (!el) {
        el = document.getElementById(id);
        if (el) {
          jump();
          window.addEventListener('load', onLoad);
        }
      } else if (landedTop !== null && Math.abs(el.getBoundingClientRect().top - landedTop) > 2) {
        // An image or a panel above the target changed the layout: land again.
        jump();
      }
      tries += 1;
      if (tries < 30) timer = window.setTimeout(tick, 100);
    };
    tick();

    return () => {
      stopped = true;
      window.clearTimeout(timer);
      window.removeEventListener('load', onLoad);
      events.forEach((name) => window.removeEventListener(name, stop));
    };
  }, [pathname, hash]);
}

export default function Layout() {
  useHashJump();
  const { pathname } = useLocation();
  const warm = pathname === '/' || pathname === '/pro';
  return (
    <ProPageProvider>
      <div className={warm ? 'site site-warm' : 'site'}>
        <a href="#main" className="skip-link">Skip to content</a>
        <Header />
        <main id="main">
          <Outlet />
        </main>
        <Footer />
      </div>
    </ProPageProvider>
  );
}
