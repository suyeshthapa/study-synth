import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import api from "../api/apiClient";

const quickLinks = [
  {
    to: "/chat",
    title: "AI Study Chat",
    description: "Ask questions, generate notes, or create flashcards with Groq & RAG.",
    accent: "bg-indigo-600 text-white hover:bg-indigo-700",
    badge: "AI Tutor",
  },
  {
    to: "/decks",
    title: "Flashcard Decks",
    description: "Browse, create, and study your spaced-repetition flashcard decks.",
    accent: "bg-emerald-600 text-white hover:bg-emerald-700",
    badge: "Decks",
  },
  {
    to: "/notes",
    title: "Study Notes",
    description: "Review structured notes and key terms generated from your materials.",
    accent: "bg-amber-500 text-white hover:bg-amber-600",
    badge: "Notes",
  },
  {
    to: "/quizzes",
    title: "Practice Quizzes",
    description: "Test your understanding with multiple-choice and multi-select quizzes.",
    accent: "bg-violet-600 text-white hover:bg-violet-700",
    badge: "Quizzes",
  },
];

export default function Dashboard() {
  const [decks, setDecks] = useState([]);
  const [notesCount, setNotesCount] = useState(0);
  const [quizzesCount, setQuizzesCount] = useState(0);
  const [chatsCount, setChatsCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const navigate = useNavigate();

  useEffect(() => {
    let ignore = false;

    const loadDashboard = async () => {
      const [decksRes, notesRes, quizzesRes, chatsRes] = await Promise.allSettled([
        api.get("/decks/"),
        api.get("/notes/"),
        api.get("/quizzes/"),
        api.get("/chat/sessions/"),
      ]);

      if (ignore) return;

      if (decksRes.status === "fulfilled" && Array.isArray(decksRes.value.data)) {
        setDecks(decksRes.value.data);
      }
      if (notesRes.status === "fulfilled" && Array.isArray(notesRes.value.data)) {
        setNotesCount(notesRes.value.data.length);
      }
      if (quizzesRes.status === "fulfilled" && Array.isArray(quizzesRes.value.data)) {
        setQuizzesCount(quizzesRes.value.data.length);
      }
      if (chatsRes.status === "fulfilled" && Array.isArray(chatsRes.value.data)) {
        setChatsCount(chatsRes.value.data.length);
      }
      setLoading(false);
    };

    loadDashboard();
    return () => {
      ignore = true;
    };
  }, []);

  const metrics = useMemo(() => {
    const totalDecks = decks.length;
    const totalCards = decks.reduce(
      (sum, deck) => sum + (deck.card_count ?? deck.cards?.length ?? 0),
      0
    );
    const dueCards = decks.reduce(
      (sum, deck) => sum + (deck.due_count ?? 0),
      0
    );
    return { totalDecks, totalCards, dueCards };
  }, [decks]);

  const handleLogout = () => {
    localStorage.removeItem("access");
    localStorage.removeItem("refresh");
    navigate("/login");
  };

  return (
    <div className="min-h-screen bg-[#f7f8fc] text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
              StudySynth
            </p>
            <h1 className="text-2xl font-bold text-slate-900">Study Dashboard</h1>
          </div>
          <nav className="flex flex-wrap items-center gap-2">
            <Link
              to="/chat"
              className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-indigo-700"
            >
              Open AI Chat
            </Link>
            <Link
              to="/decks"
              className="rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition hover:bg-slate-50"
            >
              Flashcards
            </Link>
            <button
              onClick={handleLogout}
              className="rounded-lg bg-slate-100 px-4 py-2 text-sm font-medium text-slate-700 transition hover:bg-slate-200"
            >
              Log out
            </button>
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-8 px-6 py-8">
        {/* Study Metrics */}
        <section aria-label="Study metrics" className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <p className="text-sm font-medium text-slate-500">Flashcard Decks</p>
            <p className="mt-2 text-3xl font-bold text-slate-900">
              {loading ? "—" : metrics.totalDecks}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              {metrics.totalCards} total cards across decks
            </p>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <p className="text-sm font-medium text-slate-500">Cards Due</p>
            <p className="mt-2 text-3xl font-bold text-indigo-600">
              {loading ? "—" : metrics.dueCards}
            </p>
            <p className="mt-1 text-xs text-slate-500">Ready for active recall</p>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <p className="text-sm font-medium text-slate-500">Study Notes</p>
            <p className="mt-2 text-3xl font-bold text-emerald-600">
              {loading ? "—" : notesCount}
            </p>
            <p className="mt-1 text-xs text-slate-500">Structured topic summaries</p>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <p className="text-sm font-medium text-slate-500">Quizzes & Chats</p>
            <p className="mt-2 text-3xl font-bold text-violet-600">
              {loading ? "—" : quizzesCount + chatsCount}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              {quizzesCount} quizzes · {chatsCount} AI sessions
            </p>
          </div>
        </section>

        {/* Quick Navigation */}
        <section aria-label="Study workspaces">
          <h2 className="mb-4 text-lg font-semibold text-slate-900">Study Workspaces</h2>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {quickLinks.map((item) => (
              <Link
                key={item.to}
                to={item.to}
                className="group flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-6 shadow-sm transition hover:border-indigo-300 hover:shadow-md"
              >
                <div>
                  <span className="inline-block rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-700">
                    {item.badge}
                  </span>
                  <h3 className="mt-3 text-lg font-semibold text-slate-900 group-hover:text-indigo-600">
                    {item.title}
                  </h3>
                  <p className="mt-1 text-sm text-slate-600">{item.description}</p>
                </div>
                <div className="mt-4">
                  <span className={`inline-flex rounded-lg px-3.5 py-2 text-xs font-semibold transition ${item.accent}`}>
                    Open {item.badge} →
                  </span>
                </div>
              </Link>
            ))}
          </div>
        </section>

        {/* Recent Decks */}
        <section aria-label="Recent decks" className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-lg font-semibold text-slate-900">Recent Flashcard Decks</h2>
            <Link to="/decks" className="text-sm font-medium text-indigo-600 hover:text-indigo-700">
              View all decks →
            </Link>
          </div>

          {loading ? (
            <p className="text-sm text-slate-500">Loading your study decks...</p>
          ) : decks.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-200 p-6 text-center">
              <p className="text-sm text-slate-600">No flashcard decks yet.</p>
              <Link
                to="/decks"
                className="mt-3 inline-block rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
              >
                Create your first deck
              </Link>
            </div>
          ) : (
            <div className="divide-y divide-slate-100">
              {decks.slice(0, 5).map((deck) => (
                <div key={deck.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                  <div>
                    <Link
                      to={`/decks/${deck.id}`}
                      className="font-medium text-slate-900 hover:text-indigo-600"
                    >
                      {deck.title}
                    </Link>
                    {deck.description && (
                      <p className="text-xs text-slate-500">{deck.description}</p>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    <Link
                      to={`/decks/${deck.id}/study`}
                      className="rounded-lg bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-700 hover:bg-indigo-100"
                    >
                      Study
                    </Link>
                    <Link
                      to={`/decks/${deck.id}`}
                      className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      Open
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
