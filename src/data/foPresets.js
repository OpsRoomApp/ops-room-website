/*
 * Real OPS ROOM first officer lines (round r22).
 *
 * Source: OPS ROOM 0.99.20 app data/first_officer_characters.json fallback
 * replies for Iris, spoken with Iris's local voice (Phonon Marlowe) through
 * the app's own speech endpoint. No generated or invented answers.
 */
export const FO_CHARACTER = {
  id: 'iris',
  name: 'Iris',
  role: 'Spanish first officer',
  img: '/crew/iris.jpg',
  flag: 'es',
  greeting: "Welcome aboard. I'm Iris, your first officer.",
};

export const FO_PRESETS = [
  {
    id: 'weather',
    kind: 'Flight',
    question: 'How is the weather?',
    answer: 'Weather is on the briefing page; I will call any change.',
    audio: '/audio/fo/iris-weather.mp3',
    seconds: 3.4,
  },
  {
    id: 'fuel',
    kind: 'Flight',
    question: 'How is the fuel?',
    answer: 'Fuel is on the flight page; I will keep an eye on it.',
    audio: '/audio/fo/iris-fuel.mp3',
    seconds: 3.2,
  },
  {
    id: 'landing',
    kind: 'Flight',
    question: 'What about the landing?',
    answer: 'Landing brief is ready when you are.',
    audio: '/audio/fo/iris-landing.mp3',
    seconds: 2.3,
  },
  {
    id: 'how-are-you',
    kind: 'Personal',
    question: 'How are you?',
    answer: 'All good up here!',
    audio: '/audio/fo/iris-how-are-you.mp3',
    seconds: 1.7,
  },
  {
    id: 'thanks',
    kind: 'Personal',
    question: 'Thanks, Iris.',
    answer: 'Any time, Captain!',
    audio: '/audio/fo/iris-thanks.mp3',
    seconds: 2.2,
  },
];
