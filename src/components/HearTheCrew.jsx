import { useEffect, useRef, useState } from 'react';
import './crew-studio.css';

/*
 * Hear the crew: one calm row per first officer. The same four characters, names and
 * voice settings as the OPS ROOM app. Each row plays only the spoken introduction:
 * /audio/crew/<id>-intro.mp3. The separate sample clip lives in
 * /audio/crew/<id>-sample.mp3 (the contact departure line, same text for all
 * four) for the app crew page and is not played here. One shared audio element
 * with preload="none" serves every row, so nothing loads until a visitor presses
 * play. The intro ?v= value (2026-12-30b) is a cache key only; the sample files
 * use the newer key 2026-12-30d.
 */
const CLIP_VERSION = '2026-12-30b';

const CLIPS = [
  {
    id: 'iris',
    name: 'Iris',
    meta: 'Bubbly, cheerful and friendly, with the occasional cute roast.',
    src: `/audio/crew/iris-intro.mp3?v=${CLIP_VERSION}`,
    seconds: 14,
  },
  {
    id: 'miles',
    name: 'Miles',
    meta: 'Relaxed veteran with a dry sense of humour who stays calm.',
    src: `/audio/crew/miles-intro.mp3?v=${CLIP_VERSION}`,
    seconds: 11,
  },
  {
    id: 'sana',
    name: 'Sana',
    meta: 'Warm, calm and reassuring, precise with every callout.',
    src: `/audio/crew/sana-intro.mp3?v=${CLIP_VERSION}`,
    seconds: 13,
  },
  {
    id: 'rex',
    name: 'Rex',
    meta: 'Stern, by-the-book and no-nonsense, short and direct.',
    src: `/audio/crew/rex-intro.mp3?v=${CLIP_VERSION}`,
    seconds: 13,
  },
];

function formatTime(sec) {
  const s = Math.max(0, Math.floor(Number(sec) || 0));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

function PlayIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="M5.2 3.4 12.4 8l-7.2 4.6V3.4Z" fill="currentColor" />
    </svg>
  );
}

function PauseIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <rect x="4" y="3.2" width="3" height="9.6" rx="0.8" fill="currentColor" />
      <rect x="9" y="3.2" width="3" height="9.6" rx="0.8" fill="currentColor" />
    </svg>
  );
}

export default function HearTheCrew() {
  const audioRef = useRef(null);
  const [activeId, setActiveId] = useState(null); // loaded clip, playing or paused
  const [playingId, setPlayingId] = useState(null); // clip currently playing
  const [current, setCurrent] = useState(0);
  const [duration, setDuration] = useState(0);
  const [error, setError] = useState('');
  const [announce, setAnnounce] = useState('');

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio) return undefined;

    const onTime = () => {
      const d = Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : 0;
      setCurrent(audio.currentTime || 0);
      if (d) setDuration(d);
    };
    const onMeta = () => {
      const d = Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : 0;
      if (d) setDuration(d);
    };
    const onEnded = () => {
      setPlayingId(null);
      setActiveId(null);
      setCurrent(0);
      setDuration(0);
      setAnnounce('Finished.');
    };
    const onError = () => {
      if (!audio.getAttribute('src')) return;
      setError('Audio did not load.');
      setPlayingId(null);
      setActiveId(null);
      setCurrent(0);
      setDuration(0);
      setAnnounce('');
    };

    audio.addEventListener('timeupdate', onTime);
    audio.addEventListener('loadedmetadata', onMeta);
    audio.addEventListener('ended', onEnded);
    audio.addEventListener('error', onError);
    return () => {
      audio.removeEventListener('timeupdate', onTime);
      audio.removeEventListener('loadedmetadata', onMeta);
      audio.removeEventListener('ended', onEnded);
      audio.removeEventListener('error', onError);
      audio.pause();
      audio.removeAttribute('src');
      audio.load();
    };
  }, []);

  const fail = () => {
    setError('Audio did not load.');
    setPlayingId(null);
    setActiveId(null);
    setCurrent(0);
    setDuration(0);
    setAnnounce('');
  };

  const toggle = (clip) => {
    const audio = audioRef.current;
    if (!audio) return;
    setError('');

    if (playingId === clip.id) {
      audio.pause();
      setPlayingId(null);
      setAnnounce(`Paused ${clip.name}.`);
      return;
    }

    if (activeId === clip.id && audio.getAttribute('src')) {
      setPlayingId(clip.id);
      setAnnounce(`Playing ${clip.name}.`);
      const resumed = audio.play();
      if (resumed && typeof resumed.catch === 'function') {
        resumed.catch((err) => {
          if (err && err.name === 'AbortError') return;
          fail();
        });
      }
      return;
    }

    audio.pause();
    audio.src = clip.src;
    setActiveId(clip.id);
    setPlayingId(clip.id);
    setCurrent(0);
    setDuration(0);
    audio.load();
    setAnnounce(`Playing ${clip.name}.`);
    const started = audio.play();
    if (started && typeof started.catch === 'function') {
      started.catch((err) => {
        if (err && err.name === 'AbortError') return;
        fail();
      });
    }
  };

  return (
    <div className="crew-studio">
      <ul className="crew-list" aria-label="First officers">
        {CLIPS.map((clip) => {
          const isActive = activeId === clip.id;
          const isPlaying = playingId === clip.id;
          const total = isActive && duration > 0 ? duration : clip.seconds;
          const shownTime = isActive ? current : 0;
          const pct = isActive && total > 0 ? Math.min(100, Math.max(0, (shownTime / total) * 100)) : 0;
          const totalText = formatTime(Math.round(total));
          const timeText = isActive ? `${formatTime(current)} / ${totalText}` : totalText;

          return (
            <li key={clip.id} className="crew-item">
              <button
                type="button"
                className={`crew-row${isActive ? ' is-active' : ''}${isPlaying ? ' is-playing' : ''}`}
                onClick={() => toggle(clip)}
                aria-label={`${isPlaying ? 'Pause' : 'Play'} ${clip.name}: ${clip.meta}`}
              >
                <span className="crew-play" aria-hidden="true">
                  {isPlaying ? <PauseIcon /> : <PlayIcon />}
                </span>
                <span className="crew-main">
                  <span className="crew-top">
                    <span className="crew-name">{clip.name}</span>
                    <span className="crew-time" aria-hidden="true">{timeText}</span>
                  </span>
                  <span className="crew-meta">{clip.meta}</span>
                  <span className="crew-progress" aria-hidden="true">
                    <span className="crew-progress-fill" style={{ width: `${pct}%` }} />
                  </span>
                </span>
              </button>
            </li>
          );
        })}
      </ul>
      {error && (
        <p className="crew-error" role="status">
          {error}
        </p>
      )}
      <audio ref={audioRef} preload="none" aria-hidden="true" />
      <span className="sr-only" aria-live="polite">
        {announce}
      </span>
    </div>
  );
}
