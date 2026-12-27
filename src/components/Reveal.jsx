import { useEffect, useRef, useState } from 'react';
import './reveal.css';

/*
 * Calm scroll reveal that can never leave content hidden.
 *
 * - Nothing is hidden at load. First paint, crawlers, link previews, print and
 *   full-height screenshots always see the real page.
 * - One observer per block notes the first time the block is in view. A block
 *   that was seen once is never hidden again (for example when the visitor
 *   scrolls back to the top).
 * - A block that is still below the fold and not seen is armed only after
 *   scroll intent (wheel, touch, a scroll key, or a later scroll), only when it
 *   is shorter than 90% of the viewport, and never when the whole page fits
 *   the window (full-height capture) or in print.
 * - An armed block reveals on first intersection. It also disarms on pageshow
 *   (back-forward cache), before print, and when the window covers the page.
 * - A 1.6 s safety timer shows any armed block even if it is scrolled past.
 *
 * Use it on inner parts (a heading block, a row), not on a tall section.
 */
const SCROLL_KEYS = new Set(['ArrowDown', 'ArrowUp', 'PageDown', 'PageUp', 'Home', 'End', ' ']);
const SAFETY_MS = 1600;

export default function Reveal({ as: Tag = 'div', className = '', delay = 0, children, ...rest }) {
  const ref = useRef(null);
  const [armed, setArmed] = useState(false);
  const [shown, setShown] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    if (typeof IntersectionObserver === 'undefined') return undefined;
    if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;

    const mountedAt = Date.now();
    let io = null;
    let timer = 0;
    let hidden = false;
    let finished = false;
    let seen = false;

    const stopObserving = () => {
      if (io) io.disconnect();
      io = null;
    };

    const reveal = () => {
      if (finished || !hidden) return;
      finished = true;
      clearTimeout(timer);
      stopObserving();
      // Drop the armed class in the same render so a revealed block is never
      // left with the hidden state. .rv--in carries the transition.
      setArmed(false);
      setShown(true);
    };

    // Back to the plain, always-visible state with no transition.
    const disarm = () => {
      clearTimeout(timer);
      stopObserving();
      finished = true;
      hidden = false;
      setArmed(false);
      setShown(false);
    };

    const canHide = () => {
      const doc = document.documentElement;
      // Whole page fits the window (full-height capture) or print: stay visible.
      if (doc.scrollHeight <= window.innerHeight + 8) return false;
      if (window.matchMedia && window.matchMedia('print').matches) return false;
      const r = el.getBoundingClientRect();
      // Never hide a block tall enough to be a whole section.
      if (r.height > window.innerHeight * 0.9) return false;
      // Only blocks fully below the fold.
      return r.top >= window.innerHeight * 0.96;
    };

    // One observer for the life of the block. The first time the block enters
    // the view it counts as seen (never hidden again), and if it was armed it
    // reveals now.
    io = new IntersectionObserver(
      (entries) => {
        if (!entries.some((e) => e.isIntersecting)) return;
        seen = true;
        if (hidden) reveal();
        else stopObserving();
      },
      { rootMargin: '0px 0px -4% 0px', threshold: 0.05 }
    );
    io.observe(el);

    const maybeArm = () => {
      if (hidden || finished || seen) return;
      if (!canHide()) return;
      hidden = true;
      setArmed(true);
      timer = window.setTimeout(reveal, SAFETY_MS);
    };

    const onWheel = () => maybeArm();
    const onTouch = () => maybeArm();
    const onKey = (e) => { if (SCROLL_KEYS.has(e.key)) maybeArm(); };
    // Ignore the instant scroll-to-top that follows a client-side route change.
    const onScroll = () => { if (Date.now() - mountedAt > 350) maybeArm(); };
    const onResize = () => { if (hidden && !finished && !canHide()) disarm(); };
    const onPrint = () => { if (hidden) disarm(); };

    window.addEventListener('wheel', onWheel, { passive: true });
    window.addEventListener('touchmove', onTouch, { passive: true });
    window.addEventListener('keydown', onKey);
    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onResize);
    window.addEventListener('pageshow', onPrint);
    window.addEventListener('beforeprint', onPrint);
    const printMq = window.matchMedia ? window.matchMedia('print') : null;
    if (printMq && printMq.addEventListener) printMq.addEventListener('change', onPrint);

    return () => {
      clearTimeout(timer);
      stopObserving();
      window.removeEventListener('wheel', onWheel);
      window.removeEventListener('touchmove', onTouch);
      window.removeEventListener('keydown', onKey);
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('resize', onResize);
      window.removeEventListener('pageshow', onPrint);
      window.removeEventListener('beforeprint', onPrint);
      if (printMq && printMq.removeEventListener) printMq.removeEventListener('change', onPrint);
    };
  }, []);

  const cls = ['rv', armed ? 'rv--armed' : '', shown ? 'rv--in' : '', className].filter(Boolean).join(' ');
  return (
    <Tag ref={ref} className={cls} style={delay ? { '--rv-delay': `${delay}ms` } : undefined} {...rest}>
      {children}
    </Tag>
  );
}
