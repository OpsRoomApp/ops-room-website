import { useEffect, useRef, useState } from 'react';
import './crew-studio.css';

/*
 * Four first officer cards with their real app portraits and real listening
 * clips. Intro and radio call are the matching app sample files. The radio
 * call is the existing listening-page departure line, not the old seventy
 * knots sample. No synthetic lines, no invented transcripts. One shared
 * audio element with preload="none" means nothing loads until play is pressed.
 */
const CLIP_VERSION = '2026-12-30f';

const CREW = [
  {
    id: 'iris',
    name: 'Iris',
    nationality: 'Spanish',
    flag: 'es',
    meta: 'Bubbly, cheerful and friendly, with the occasional cute roast.',
    clips: [
      { key: 'iris-intro', label: 'Intro', kind: 'intro', src: `/audio/crew/iris-intro.mp3?v=${CLIP_VERSION}`, seconds: 13.9 },
      { key: 'iris-sample', label: 'Radio call', kind: 'radio', src: `/audio/crew/iris-sample.mp3?v=${CLIP_VERSION}`, seconds: 3.4 },
    ],
  },
  {
    id: 'miles',
    name: 'Miles',
    nationality: 'British',
    flag: 'gb',
    meta: 'Young, relaxed and friendly, with a dry sense of humour.',
    clips: [
      { key: 'miles-intro', label: 'Intro', kind: 'intro', src: `/audio/crew/miles-intro.mp3?v=${CLIP_VERSION}`, seconds: 11.0 },
      { key: 'miles-sample', label: 'Radio call', kind: 'radio', src: `/audio/crew/miles-sample.mp3?v=${CLIP_VERSION}`, seconds: 3.6 },
    ],
  },
  {
    id: 'sana',
    name: 'Sana',
    nationality: 'Indian',
    flag: 'in',
    meta: 'Warm, calm and reassuring, precise with every callout.',
    clips: [
      { key: 'sana-intro', label: 'Intro', kind: 'intro', src: `/audio/crew/sana-intro.mp3?v=${CLIP_VERSION}`, seconds: 12.9 },
      { key: 'sana-sample', label: 'Radio call', kind: 'radio', src: `/audio/crew/sana-sample.mp3?v=${CLIP_VERSION}`, seconds: 3.5 },
    ],
  },
  {
    id: 'rex',
    name: 'Rex',
    nationality: 'American',
    flag: 'us',
    meta: 'Stern, by-the-book and no-nonsense, short and direct.',
    clips: [
      { key: 'rex-intro', label: 'Intro', kind: 'intro', src: `/audio/crew/rex-intro.mp3?v=${CLIP_VERSION}`, seconds: 13.1 },
      { key: 'rex-sample', label: 'Radio call', kind: 'radio', src: `/audio/crew/rex-sample.mp3?v=${CLIP_VERSION}`, seconds: 3.8 },
    ],
  },
];

function formatTime(sec) {
  const s = Math.max(0, Math.floor(Number(sec) || 0));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

function PlayIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="M5.2 3.4 12.4 8l-7.2 4.6V3.4Z" fill="currentColor" />
    </svg>
  );
}

function PauseIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <rect x="4" y="3.2" width="3" height="9.6" rx="0.8" fill="currentColor" />
      <rect x="9" y="3.2" width="3" height="9.6" rx="0.8" fill="currentColor" />
    </svg>
  );
}

function Flag({ code, label }) {
  const title = `${label} flag`;
  if (code === 'es') {
    return (
      <svg className="fo-flag" viewBox="0 0 22 15" role="img" aria-label={title}>
        <rect width="22" height="15" rx="2" fill="#c60b1e" />
        <rect y="4" width="22" height="7" fill="#ffc400" />
      </svg>
    );
  }
  if (code === 'gb') {
    return (
      <svg className="fo-flag" viewBox="0 0 22 15" role="img" aria-label={title}>
        <rect width="22" height="15" rx="2" fill="#012169" />
        <path d="M0 0 22 15M22 0 0 15" stroke="#fff" strokeWidth="3" />
        <path d="M0 0 22 15M22 0 0 15" stroke="#c8102e" strokeWidth="1.4" />
        <path d="M11 0v15M0 7.5h22" stroke="#fff" strokeWidth="5" />
        <path d="M11 0v15M0 7.5h22" stroke="#c8102e" strokeWidth="3" />
      </svg>
    );
  }
  if (code === 'in') {
    return (
      <svg className="fo-flag" viewBox="0 0 22 15" role="img" aria-label={title}>
        <rect width="22" height="5" rx="2" fill="#ff9933" />
        <rect y="5" width="22" height="5" fill="#f7f7f7" />
        <rect y="10" width="22" height="5" fill="#138808" />
        <circle cx="11" cy="7.5" r="1.8" fill="none" stroke="#000080" strokeWidth="0.8" />
      </svg>
    );
  }
  return (
    <svg className="fo-flag" viewBox="0 0 22 15" role="img" aria-label={title}>
      <rect width="22" height="15" rx="2" fill="#fff" />
      {[1.5, 4.5, 7.5, 10.5, 13.5].map((y) => (
        <rect key={y} y={y} width="22" height="1.5" fill="#b22234" />
      ))}
      <rect width="10" height="8" fill="#3c3b6e" />
      <circle cx="3" cy="2.5" r="0.7" fill="#fff" />
      <circle cx="6" cy="2.5" r="0.7" fill="#fff" />
      <circle cx="4.5" cy="5" r="0.7" fill="#fff" />
      <circle cx="7.5" cy="5" r="0.7" fill="#fff" />
    </svg>
  );
}

export default function HearTheCrew() {
  const audioRef = useRef(null);
  const [activeKey, setActiveKey] = useState(null);
  const [playingKey, setPlayingKey] = useState(null);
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
      setPlayingKey(null);
      setActiveKey(null);
      setCurrent(0);
      setDuration(0);
      setAnnounce('Finished.');
    };
    const onError = () => {
      if (!audio.getAttribute('src')) return;
      setError('Audio did not load.');
      setPlayingKey(null);
      setActiveKey(null);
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
    };
  }, []);

  const fail = () => {
    setError('Audio did not load.');
    setPlayingKey(null);
    setActiveKey(null);
    setCurrent(0);
    setDuration(0);
    setAnnounce('');
  };

  const toggle = (clip) => {
    const audio = audioRef.current;
    if (!audio) return;
    setError('');
    if (playingKey === clip.key) {
      audio.pause();
      setPlayingKey(null);
      setAnnounce(`Paused ${clip.name}.`);
      return;
    }
    if (activeKey === clip.key && audio.getAttribute('src')) {
      setPlayingKey(clip.key);
      setAnnounce(`Playing ${clip.name}.`);
      const resumed = audio.play();
      if (resumed && typeof resumed.catch === 'function') {
        resumed.catch((err) => { if (!err || err.name !== 'AbortError') fail(); });
      }
      return;
    }
    audio.pause();
    audio.src = clip.src;
    setActiveKey(clip.key);
    setPlayingKey(clip.key);
    setCurrent(0);
    setDuration(0);
    audio.load();
    setAnnounce(`Playing ${clip.name}, ${clip.label}.`);
    const started = audio.play();
    if (started && typeof started.catch === 'function') {
      started.catch((err) => { if (!err || err.name !== 'AbortError') fail(); });
    }
  };

  return (
    <div className="crew-studio">
      <ul className="crew-grid" aria-label="First officers and their audio clips">
        {CREW.map((person) => (
          <li key={person.id} className="crew-card">
            <div className="crew-person">
              <div className="crew-portrait">
                <img
                  src={`/crew/${person.id}.jpg?v=2026-12-30b`}
                  alt={`${person.name}, OPS ROOM first officer`}
                  width="2048"
                  height="2048"
                  loading="lazy"
                  decoding="async"
                />
                <Flag code={person.flag} label={person.nationality} />
              </div>
              <div className="crew-id">
                <h3 className="crew-name">{person.name}</h3>
                <p className="crew-role">{person.nationality} first officer</p>
              </div>
            </div>
            <p className="crew-meta">{person.meta}</p>
            <div className="crew-clips">
              {person.clips.map((clip) => {
                const isActive = activeKey === clip.key;
                const isPlaying = playingKey === clip.key;
                const total = isActive && duration > 0 ? duration : clip.seconds;
                const shownTime = isActive ? current : 0;
                const pct = isActive && total > 0 ? Math.min(100, Math.max(0, (shownTime / total) * 100)) : 0;
                const timeText = isActive ? `${formatTime(current)} / ${formatTime(Math.round(total))}` : formatTime(Math.round(total));
                return (
                  <button
                    key={clip.key}
                    type="button"
                    className={`crew-clip crew-clip--${clip.kind}${isActive ? ' is-active' : ''}${isPlaying ? ' is-playing' : ''}`}
                    onClick={() => toggle({ ...clip, name: person.name })}
                    aria-label={`${isPlaying ? 'Pause' : 'Play'} ${person.name} ${clip.kind === 'intro' ? 'introduction' : 'radio call'}`}
                  >
                    <span className="crew-clip-icon" aria-hidden="true">
                      {isPlaying ? <PauseIcon /> : <PlayIcon />}
                    </span>
                    <span className="crew-clip-label">{clip.label}</span>
                    <span className="crew-clip-time" aria-hidden="true">{timeText}</span>
                    <span className="crew-progress" aria-hidden="true">
                      <span className="crew-progress-fill" style={{ width: `${pct}%` }} />
                    </span>
                  </button>
                );
              })}
            </div>
          </li>
        ))}
      </ul>
      {error && <p className="crew-error" role="status">{error}</p>}
      <audio ref={audioRef} preload="none" aria-hidden="true" />
      <span className="sr-only" aria-live="polite">{announce}</span>
    </div>
  );
}
