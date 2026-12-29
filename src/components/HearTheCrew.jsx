import { useEffect, useRef, useState } from 'react';
import './crew-studio.css';

/*
 * Hear the crew: real clips from the voice listening test, copied into
 * public/audio/crew as small mono MP3s. One shared <audio preload="none">
 * element serves every row. Nothing loads until a visitor presses play.
 */
const CLIPS = [
  { id: 'iris', name: 'Iris', meta: 'Spanish · ElevenLabs Gigi', src: '/audio/crew/iris.mp3', seconds: 2.2 },
  { id: 'rex', name: 'Rex', meta: 'American · ElevenLabs Frank', src: '/audio/crew/rex.mp3', seconds: 2.8 },
  { id: 'sana', name: 'Sana', meta: 'Indian · ElevenLabs Alisha', src: '/audio/crew/sana.mp3', seconds: 2.6 },
  { id: 'miles', name: 'Miles', meta: 'British · ElevenLabs Grant', src: '/audio/crew/miles.mp3', seconds: 2.1 },
  { id: 'cabin', name: 'Cabin Crew', meta: 'Madrid · ElevenLabs Monica', src: '/audio/crew/cabin-madrid.mp3', seconds: 3.7, group: 'cabin' },
];

const FIRST_OFFICERS = CLIPS.filter((clip) => clip.group !== 'cabin');
const CABIN_CLIPS = CLIPS.filter((clip) => clip.group === 'cabin');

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
    audio.addEventListener('ended', onEnded);
    audio.addEventListener('error', onError);
    return () => {
      audio.removeEventListener('timeupdate', onTime);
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

    // Same clip while playing: pause and keep the position.
    if (playingId === clip.id) {
      audio.pause();
      setPlayingId(null);
      setAnnounce(`Paused ${clip.name}.`);
      return;
    }

    // Same clip while paused: resume from where it stopped.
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

    // Another clip or nothing loaded yet: stop and start this one from zero.
    audio.pause();
    audio.src = clip.src;
    setActiveId(clip.id);
    setPlayingId(clip.id);
    setCurrent(0);
    setDuration(0);
    setAnnounce(`Playing ${clip.name}.`);
    const started = audio.play();
    if (started && typeof started.catch === 'function') {
      started.catch((err) => {
        if (err && err.name === 'AbortError') return;
        fail();
      });
    }
  };

  const renderRow = (clip) => {
    const isActive = activeId === clip.id;
    const isPlaying = playingId === clip.id;
    const total = isActive && duration > 0 ? duration : clip.seconds;
    const shownTime = isActive ? current : 0;
    const pct = isActive && total > 0 ? Math.min(100, Math.max(0, (shownTime / total) * 100)) : 0;
    const timeText = isActive
      ? `${formatTime(current)} / ${formatTime(total)}`
      : formatTime(clip.seconds);

    return (
      <li key={clip.id} className="crew-row-item">
        <button
          type="button"
          className={`crew-row${isActive ? ' is-active' : ''}${isPlaying ? ' is-playing' : ''}`}
          onClick={() => toggle(clip)}
          aria-pressed={isActive}
          aria-label={`${isPlaying ? 'Pause' : 'Play'} ${clip.name}, ${clip.meta}`}
        >
          <span className="crew-icon" aria-hidden="true">
            {isPlaying ? <PauseIcon /> : <PlayIcon />}
          </span>
          <span className="crew-info">
            <span className="crew-name">{clip.name}</span>
            <span className="crew-meta">{clip.meta}</span>
          </span>
          <span className="crew-progress" aria-hidden="true">
            <span className="crew-progress-fill" style={{ width: `${pct}%` }} />
          </span>
          <span className="crew-time" aria-hidden="true">{timeText}</span>
        </button>
      </li>
    );
  };

  return (
    <section className="section home-crew crew-studio crew-studio--hear" id="hear-the-crew" aria-labelledby="hear-the-crew-title">
      <div className="container">
        <div className="section-head">
          <h2 id="hear-the-crew-title">Hear the crew.</h2>
          <p>Real clips from the OPS ROOM voice test.</p>
        </div>
        <div className="crew-panel crew-hear">
          <ul className="crew-rows">
            {FIRST_OFFICERS.map(renderRow)}
            <li className="crew-divider">
              <span>Cabin PA</span>
            </li>
            {CABIN_CLIPS.map(renderRow)}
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
      </div>
    </section>
  );
}
