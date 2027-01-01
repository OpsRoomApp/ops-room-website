import { useEffect, useRef, useState } from 'react';
import './feature-moments.css';

const CLIPS = [
  { id: 'iris', name: 'Iris', role: 'Spanish first officer on radio', flag: 'es', src: '/audio/crew/iris-sample.mp3', seconds: 3.4 },
  { id: 'miles', name: 'Miles', role: 'British first officer on radio', flag: 'gb', src: '/audio/crew/miles-sample.mp3', seconds: 3.6 },
  { id: 'sana', name: 'Sana', role: 'Indian first officer on radio', flag: 'in', src: '/audio/crew/sana-sample.mp3', seconds: 3.5 },
  { id: 'rex', name: 'Rex', role: 'American first officer on radio', flag: 'us', src: '/audio/crew/rex-sample.mp3', seconds: 3.8 },
];

const BARS = [0.42, 0.78, 0.55, 0.96, 0.68, 0.52, 0.88, 0.74, 0.44, 0.92, 0.62, 0.48, 0.84, 0.7, 0.4, 0.8, 0.58, 0.9, 0.64, 0.5, 0.86, 0.72, 0.46, 0.76];

function fmt(value) {
  const s = Math.max(0, Math.floor(Number(value) || 0));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

export default function CockpitRadio() {
  const audioRef = useRef(null);
  const [activeId, setActiveId] = useState('iris');
  const [playing, setPlaying] = useState(false);
  const [current, setCurrent] = useState(0);
  const [duration, setDuration] = useState(0);
  const [error, setError] = useState('');

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio) return undefined;
    const onTime = () => {
      setCurrent(audio.currentTime || 0);
      if (Number.isFinite(audio.duration) && audio.duration > 0) setDuration(audio.duration);
    };
    const onEnded = () => {
      setPlaying(false);
      setCurrent(0);
    };
    const onError = () => {
      if (!audio.getAttribute('src')) return;
      setError('This radio clip could not play. Try again.');
      setPlaying(false);
    };
    audio.addEventListener('timeupdate', onTime);
    audio.addEventListener('loadedmetadata', onTime);
    audio.addEventListener('ended', onEnded);
    audio.addEventListener('error', onError);
    return () => {
      audio.removeEventListener('timeupdate', onTime);
      audio.removeEventListener('loadedmetadata', onTime);
      audio.removeEventListener('ended', onEnded);
      audio.removeEventListener('error', onError);
      audio.pause();
      audio.removeAttribute('src');
      audio.load();
    };
  }, []);

  const clip = CLIPS.find((item) => item.id === activeId) || CLIPS[0];

  const choose = (id) => {
    if (id === activeId) return;
    const audio = audioRef.current;
    if (audio) {
      audio.pause();
      audio.removeAttribute('src');
      audio.load();
    }
    setActiveId(id);
    setPlaying(false);
    setCurrent(0);
    setDuration(0);
    setError('');
  };

  const toggle = () => {
    const audio = audioRef.current;
    if (!audio) return;
    setError('');
    if (playing) {
      audio.pause();
      setPlaying(false);
      return;
    }
    if (audio.getAttribute('src') !== clip.src) {
      audio.src = clip.src;
      setCurrent(0);
      setDuration(0);
    }
    setPlaying(true);
    const started = audio.play();
    if (started && typeof started.catch === 'function') {
      started.catch((err) => {
        if (err && err.name === 'AbortError') return;
        setError('This radio clip could not play. Try again.');
        setPlaying(false);
      });
    }
  };

  const total = duration > 0 ? duration : clip.seconds;
  const pct = Math.min(100, Math.max(0, (current / total) * 100));
  const bars = BARS.map((height, index) => (playing ? height * (0.72 + 0.28 * Math.abs(Math.sin((current * 5) + index))) : height));

  return (
    <div className="fm-card fm-radio" aria-label="Radio call demo">
      <div className="fm-radio-row" role="group" aria-label="Choose a crew radio call">
        {CLIPS.map((item) => (
          <button
            key={item.id}
            type="button"
            className={`fm-radio-person${item.id === activeId ? ' is-active' : ''}`}
            aria-pressed={item.id === activeId}
            onClick={() => choose(item.id)}
          >
            <span className="fm-radio-name">{item.name},</span>
            <span className="fm-radio-role">{item.role}</span>
            <img className="fm-flag" src={`/flags/${item.flag}.svg`} alt="" width="20" height="14" loading="lazy" />
          </button>
        ))}
      </div>

      <div className="fm-radio-player">
        <button type="button" className="fm-radio-play" onClick={toggle} aria-label={playing ? `Pause ${clip.name} radio call` : `Play ${clip.name} radio call`}>
          {playing ? (
            <svg viewBox="0 0 16 16" width="16" height="16" fill="currentColor" aria-hidden="true"><rect x="4" y="3" width="3" height="10" rx="0.8" /><rect x="9" y="3" width="3" height="10" rx="0.8" /></svg>
          ) : (
            <svg viewBox="0 0 16 16" width="16" height="16" fill="currentColor" aria-hidden="true"><path d="M5.2 3.2 12.6 8l-7.4 4.8V3.2Z" /></svg>
          )}
        </button>
        <div className="fm-radio-main">
          <div className="fm-radio-head">
            <span>{clip.name} departure radio call</span>
            <span className="fm-radio-time">{fmt(current)} / {fmt(total)}</span>
          </div>
          <div className="fm-radio-wave" aria-hidden="true">
            {bars.map((height, index) => (
              <i key={index} style={{ height: `${Math.round(height * 100)}%`, opacity: (index / BARS.length) <= (pct / 100) ? 1 : 0.36 }} />
            ))}
          </div>
          <div className="fm-meter" aria-hidden="true"><span style={{ width: `${pct}%` }} /></div>
        </div>
      </div>
      <p className="fm-hint" role="status" aria-live="polite">{error || `Real departure radio call from the app. ${playing ? 'Playing now.' : 'Press play to hear it.'}`}</p>
      <audio ref={audioRef} preload="none" aria-hidden="true" />
    </div>
  );
}
