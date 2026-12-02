import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";
import api from "../api/apiClient";
import MiniPrompt from "../components/MiniPrompt";

function MarkdownText({ children }) {
  if (typeof children !== "string" || !children.trim()) return null;
  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm, remarkMath]}
      rehypePlugins={[rehypeKatex]}
      components={{
        p: ({ children: c }) => <span className="leading-relaxed">{c}</span>,
        code: ({ children: c }) => (
          <code className="rounded bg-slate-100 px-1 py-0.5 font-mono text-xs text-indigo-700">{c}</code>
        ),
      }}
    >
      {children}
    </ReactMarkdown>
  );
}

export default function QuizzesPage() {
  const [quizzes, setQuizzes] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [activeQuiz, setActiveQuiz] = useState(null);
  const [answers, setAnswers] = useState({});
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState(null);

  const loadQuizzes = async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.get("/quizzes/");
      setQuizzes(res.data ?? []);
    } catch {
      setError("Failed to load quizzes.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let ignore = false;
    const fetchQuizzes = async () => {
      setLoading(true);
      setError("");
      try {
        const res = await api.get("/quizzes/");
        if (!ignore) setQuizzes(res.data ?? []);
      } catch {
        if (!ignore) setError("Failed to load quizzes.");
      } finally {
        if (!ignore) setLoading(false);
      }
    };
    fetchQuizzes();
    return () => { ignore = true; };
  }, []);

  const metrics = useMemo(() => {
    const totalQuizzes = quizzes.length;
    const allAttempts = quizzes.flatMap((q) => q.attempts ?? []);
    const totalAttempts = allAttempts.length;
    const scores = allAttempts.map((a) => Number(a.score ?? 0));
    const avgScore = scores.length
      ? (scores.reduce((sum, s) => sum + s, 0) / scores.length).toFixed(1)
      : "—";
    const bestScore = scores.length ? `${Math.max(...scores).toFixed(1)}%` : "—";
    return {
      totalQuizzes,
      totalAttempts,
      avgScore: scores.length ? `${avgScore}%` : "—",
      bestScore,
    };
  }, [quizzes]);

  const startQuiz = (quiz) => {
    setActiveQuiz(quiz);
    setAnswers({});
    setResult(null);
    setError("");
  };

  const handleSingleSelect = (qIndex, label) => {
    setAnswers((prev) => ({ ...prev, [String(qIndex)]: label }));
  };

  const handleMultiSelect = (qIndex, optionText) => {
    setAnswers((prev) => {
      const current = Array.isArray(prev[String(qIndex)]) ? prev[String(qIndex)] : [];
      const exists = current.includes(optionText);
      const next = exists ? current.filter((x) => x !== optionText) : [...current, optionText];
      return { ...prev, [String(qIndex)]: next };
    });
  };

  const submitQuiz = async (e) => {
    e.preventDefault();
    if (!activeQuiz) return;
    setSubmitting(true);
    setError("");
    try {
      const res = await api.post(`/quizzes/${activeQuiz.id}/attempt/`, { answers });
      setResult(res.data);
      await loadQuizzes();
    } catch {
      setError("Could not submit quiz attempt.");
    } finally {
      setSubmitting(false);
    }
  };

  const deleteQuiz = async (quizId) => {
    try {
      await api.delete(`/quizzes/${quizId}/`);
      if (activeQuiz?.id === quizId) {
        setActiveQuiz(null);
        setResult(null);
      }
      setQuizzes((prev) => prev.filter((q) => q.id !== quizId));
    } catch {
      setError("Failed to delete quiz.");
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-3">
            <Link to="/" className="text-sm font-medium text-slate-500 hover:text-slate-900">
              ← Home
            </Link>
            <span className="text-slate-300">/</span>
            <h1 className="text-lg font-semibold text-slate-900">Quizzes &amp; Metrics</h1>
          </div>
          <nav className="flex items-center gap-3 text-sm">
            <Link to="/chat" className="rounded-lg bg-indigo-600 px-3.5 py-1.5 font-medium text-white hover:bg-indigo-700">
              Generate in Chat
            </Link>
            <Link to="/notes" className="rounded-lg border border-slate-200 bg-white px-3.5 py-1.5 font-medium text-slate-700 hover:bg-slate-50">
              Notes
            </Link>
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-8 px-6 py-8">
        {error && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}

        {/* Assessment Metrics */}
        <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-2xl border border-slate-200 bg-white p-5">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Total Quizzes</p>
            <p className="mt-2 text-2xl font-semibold text-slate-900">{metrics.totalQuizzes}</p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-5">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Total Attempts</p>
            <p className="mt-2 text-2xl font-semibold text-slate-900">{metrics.totalAttempts}</p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-5">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Average Score</p>
            <p className="mt-2 text-2xl font-semibold text-indigo-600">{metrics.avgScore}</p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-5">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Best Score</p>
            <p className="mt-2 text-2xl font-semibold text-emerald-600">{metrics.bestScore}</p>
          </div>
        </section>

        <MiniPrompt kind="quiz" onSaved={(savedQuiz) => {
          setQuizzes((current) => current.map((quiz) => quiz.id === savedQuiz.id ? savedQuiz : quiz));
          if (activeQuiz?.id === savedQuiz.id) setActiveQuiz(savedQuiz);
        }} />

        {activeQuiz ? (
          <section className="rounded-2xl border border-slate-200 bg-white p-6">
            <div className="mb-6 flex items-center justify-between border-b border-slate-100 pb-4">
              <div>
                <h2 className="text-xl font-semibold text-slate-900">{activeQuiz.title}</h2>
                <p className="text-sm text-slate-500">{activeQuiz.questions?.length ?? 0} questions</p>
              </div>
              <button
                type="button"
                onClick={() => {
                  setActiveQuiz(null);
                  setResult(null);
                }}
                className="rounded-lg border border-slate-200 px-3 py-1.5 text-sm font-medium text-slate-600 hover:bg-slate-50"
              >
                Back to Quizzes
              </button>
            </div>

            {result && (
              <div className="mb-6 rounded-xl border border-indigo-200 bg-indigo-50 p-4">
                <p className="text-base font-semibold text-indigo-950">
                  Score: {Number(result.score).toFixed(1)}% ({result.correct_count} / {result.total_questions} correct)
                </p>
              </div>
            )}

            <form onSubmit={submitQuiz} className="space-y-6">
              {(activeQuiz.questions ?? []).map((q, idx) => {
                const expected = [q.correct_answer, ...(q.multiple_correct_answers ?? [])];
                const multiSelect = expected.length > 1;
                const options = multiSelect
                  ? q.options.map((opt, i) => ({ label: String.fromCharCode(65 + i), value: opt, text: opt }))
                  : Object.entries(q.options ?? {}).map(([label, text]) => ({ label, value: label, text }));

                const userAnswer = answers[String(idx)];

                return (
                  <div key={idx} style={{ animationDelay: `${Math.min(idx, 8) * 45}ms` }} className="animate-[quiz-enter_.45s_ease-out_both] rounded-xl border border-slate-200 p-4 transition-shadow hover:shadow-md">
                    <p className="text-xs font-semibold uppercase tracking-wide text-indigo-600">
                      Question {idx + 1} · {multiSelect ? "Select all that apply" : "Multiple choice"}
                    </p>
                    <div className="mt-2 font-medium text-slate-900">
                      <MarkdownText>{q.question}</MarkdownText>
                    </div>
                    <div className="mt-3 space-y-2">
                      {options.map((opt) => {
                        const checked = multiSelect
                          ? Array.isArray(userAnswer) && userAnswer.includes(opt.value)
                          : userAnswer === opt.value;

                        const isCorrectOpt = result
                          ? multiSelect
                            ? expected.includes(opt.value)
                            : expected[0] === opt.value
                          : false;

                        return (
                          <label
                            key={opt.label}
                            className={`flex cursor-pointer items-start gap-3 rounded-lg border px-3 py-2 text-sm transition ${
                              result && isCorrectOpt
                                ? "border-emerald-300 bg-emerald-50"
                                : checked
                                ? "border-indigo-300 bg-indigo-50"
                                : "border-slate-200 bg-slate-50 hover:bg-slate-100"
                            }`}
                          >
                            <input
                              type={multiSelect ? "checkbox" : "radio"}
                              name={`q-${idx}`}
                              checked={checked}
                              disabled={Boolean(result)}
                              onChange={() =>
                                multiSelect
                                  ? handleMultiSelect(idx, opt.value)
                                  : handleSingleSelect(idx, opt.value)
                              }
                              className="mt-1"
                            />
                            <span className="font-semibold text-indigo-700">{opt.label}.</span>
                            <span className="text-slate-800">
                              <MarkdownText>{opt.text}</MarkdownText>
                            </span>
                          </label>
                        );
                      })}
                    </div>
                    {result && (
                      <details className="mt-4 rounded-xl border border-indigo-100 bg-indigo-50/70 p-4 open:shadow-sm" open>
                        <summary className="cursor-pointer list-none text-sm font-semibold text-indigo-900">
                          <span className="mr-2 inline-block transition-transform open:rotate-90">›</span>
                          Explanation {result.results?.[idx]?.is_correct ? "· Correct" : "· Review this concept"}
                        </summary>
                        <div className="mt-3 border-t border-indigo-100 pt-3 text-sm leading-7 text-slate-700">
                          {q.explanation ? <MarkdownText>{q.explanation}</MarkdownText> : "No explanation was included for this question."}
                        </div>
                      </details>
                    )}
                  </div>
                );
              })}

              {!result && (
                <button
                  type="submit"
                  disabled={submitting}
                  className="rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
                >
                  {submitting ? "Submitting..." : "Submit Quiz"}
                </button>
              )}
            </form>
          </section>
        ) : (
          <section className="space-y-4">
            <h2 className="text-base font-semibold text-slate-900">Past Quizzes</h2>
            {loading ? (
              <p className="text-sm text-slate-500">Loading quizzes...</p>
            ) : quizzes.length === 0 ? (
              <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center">
                <p className="text-sm text-slate-600">
                  No quizzes saved yet. Ask the AI in Chat to generate a quiz, then save it here.
                </p>
                <Link
                  to="/chat"
                  className="mt-4 inline-block rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
                >
                  Go to Chat
                </Link>
              </div>
            ) : (
              <div className="grid gap-4 md:grid-cols-2">
                {quizzes.map((quiz) => {
                  const attempts = quiz.attempts ?? [];
                  const latest = attempts[0];
                  return (
                    <article
                      key={quiz.id}
                      className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-5"
                    >
                      <div>
                        <h3 className="text-base font-semibold text-slate-900">{quiz.title}</h3>
                        <p className="mt-1 text-xs text-slate-500">
                          {quiz.questions?.length ?? 0} questions · {attempts.length} attempt{attempts.length === 1 ? "" : "s"}
                        </p>
                        {latest && (
                          <p className="mt-2 text-sm font-medium text-indigo-600">
                            Latest score: {Number(latest.score).toFixed(1)}% ({latest.correct_count}/{latest.total_questions})
                          </p>
                        )}
                      </div>
                      <div className="mt-4 flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => startQuiz(quiz)}
                          className="rounded-lg bg-indigo-600 px-3.5 py-1.5 text-sm font-medium text-white hover:bg-indigo-700"
                        >
                          Take Quiz
                        </button>
                        <button
                          type="button"
                          onClick={() => deleteQuiz(quiz.id)}
                          className="rounded-lg border border-slate-200 px-3 py-1.5 text-sm font-medium text-slate-600 hover:bg-red-50 hover:text-red-600"
                        >
                          Delete
                        </button>
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
          </section>
        )}
      </main>
    </div>
  );
}
