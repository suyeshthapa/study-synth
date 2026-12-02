import { useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import api from "../api/apiClient";

// return a new array in random order using Fisher-Yates algorithm
function shuffle(items) {
  const copy = [...items];
  for (let i = copy.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [copy[i], copy[j]] = [copy[j], copy[i]];
  }
  return copy;
}

export default function StudyPage() {
  const { id } = useParams();
  const [deck, setDeck] = useState(null);
  const [cards, setCards] = useState([]);
  const [index, setIndex] = useState(0); // which card we're on
  const [showBack, setShowBack] = useState(false);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");

  useEffect(() => {
    const load = async () => {
      try {
        const [deckRes, cardsRes] = await Promise.all([
          api.get(`/decks/${id}/`),
          api.get(`/cards/?deck=${id}`),
        ]);
        setDeck(deckRes.data);
        setCards(shuffle(cardsRes.data)); // shuffled once when the page opens
      } catch (err) {
        setLoadError(
          err.response?.status === 404
            ? "Deck not found."
            : "Couldn't load this deck. Please try again."
        );
      } finally {
        setLoading(false);
      }
    };
    load();
  }, [id]);

  const goNext = () => {
    setIndex((i) => Math.min(i + 1, cards.length - 1));
    setShowBack(false); // every new card starts on its front
  };

  const goPrev = () => {
    setIndex((i) => Math.max(i - 1, 0));
    setShowBack(false);
  };

  const reshuffle = () => {
    setCards(shuffle(cards));
    setIndex(0);
    setShowBack(false);
  };

  // left and right arrow keys move between cards
  useEffect(() => {
    const onKeyDown = (e) => {
      if (e.key === "ArrowRight") goNext();
      if (e.key === "ArrowLeft") goPrev();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown); // cleanup
  }, [cards.length]);

  if (loading) return <p className="p-8 text-gray-600">Loading...</p>;

  if (loadError) {
    return (
      <div className="p-8">
        <Link to="/" className="text-blue-600 hover:underline">
          ← Back to decks
        </Link>
        <p className="mt-4 text-red-600">{loadError}</p>
      </div>
    );
  }

  const card = cards[index];

  return (
    <div className="min-h-screen bg-gray-100 p-8">
      <div className="max-w-2xl mx-auto">
        <Link to={`/decks/${id}`} className="text-blue-600 hover:underline">
          ← Back to deck
        </Link>

        <h1 className="text-2xl font-bold text-gray-900 mt-4">
          Studying: {deck.title}
        </h1>

        {cards.length === 0 ? (
          <p className="mt-6 text-gray-600">
            This deck has no cards yet. Add some on the deck page first.
          </p>
        ) : (
          <>
            <p className="text-sm text-gray-600 mt-1">
              Card {index + 1} of {cards.length}
            </p>

            {/* Flip the study card in 3D while keeping both sides in the layout. */}
            <button
              type="button"
              onClick={() => setShowBack(!showBack)}
              aria-label={showBack ? "Show question" : "Show answer"}
              aria-pressed={showBack}
              className="study-flip-scene mt-6 w-full rounded-xl text-left focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-indigo-600"
            >
              <span className={`study-flip-card${showBack ? " is-flipped" : ""}`}>
                <span
                  aria-hidden={showBack}
                  className="study-flip-face rounded-xl border border-indigo-100 bg-white p-8 text-center shadow-md transition-shadow hover:shadow-lg"
                >
                  <span className="text-xs font-semibold uppercase tracking-wide text-indigo-600">
                    Question · click to reveal
                  </span>
                  <span className="mt-4 text-xl text-gray-900 whitespace-pre-wrap">
                    {card.front}
                  </span>
                </span>
                <span
                  aria-hidden={!showBack}
                  className="study-flip-face study-flip-back rounded-xl border border-emerald-100 bg-emerald-50 p-8 text-center shadow-md"
                >
                  <span className="text-xs font-semibold uppercase tracking-wide text-emerald-700">
                    Answer · click to return
                  </span>
                  <span className="mt-4 text-xl text-gray-900 whitespace-pre-wrap">
                    {card.back}
                  </span>
                </span>
              </span>
            </button>
            <div className="flex items-center justify-between mt-6">
              <button
                onClick={goPrev}
                disabled={index === 0}
                className="bg-gray-200 text-gray-800 px-4 py-2 rounded-lg hover:bg-gray-300 disabled:opacity-40"
              >
                ← Previous
              </button>

              <button
                onClick={reshuffle}
                className="text-blue-600 hover:underline"
              >
                Shuffle again
              </button>

              <button
                onClick={goNext}
                disabled={index === cards.length - 1}
                className="bg-blue-600 text-white px-4 py-2 rounded-lg hover:bg-blue-700 disabled:opacity-40"
              >
                Next →
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}