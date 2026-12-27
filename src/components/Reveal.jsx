import { useEffect, useRef, useState } from 'react';
import './reveal.css';

/**
 * Calm scroll reveal. Content renders visible (SSR and no-JS safe). Only an
 * element that sits below the fold at mount is armed (hidden) and then shown
 * with one short fade and lift when it comes into view. Transform and opacity
 * only, so there is no layout shift. Reduced motion skips it entirely.
 */
export default function Reveal({ as: Tag = 'div', className = '', delay = 0, children, ...rest }) {
  const ref = useRef(null);
  const [armed, setArmed] = useState(false);
  const [shown, setShown] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    if (typeof IntersectionObserver === 'undefined') return undefined;
    if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    if (el.getBoundingClientRect().top < window.innerHeight * 0.94) return undefined;

    setArmed(true);
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setShown(true);
          io.disconnect();
        }
      },
      { rootMargin: '0px 0px -6% 0px', threshold: 0.04 }
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);

  const cls = ['rv', armed ? 'rv--armed' : '', shown ? 'rv--in' : '', className].filter(Boolean).join(' ');
  return (
    <Tag ref={ref} className={cls} style={delay ? { '--rv-delay': `${delay}ms` } : undefined} {...rest}>
      {children}
    </Tag>
  );
}
