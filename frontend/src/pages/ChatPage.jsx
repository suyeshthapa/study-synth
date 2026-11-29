import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";
import api from "../api/apiClient";

const suggestions = [
  "Explain gradient descent with an intuitive example.",
  "Create concise study notes about cellular respiration.",
  "Make flashcards from the key ideas in linear algebra.",
];

const markdownComponents = {
  h1: ({ children }) => <h1 className="mb-3 mt-5 text-xl font-semibold text-slate-900">{children}</h1>,
  h2: ({ children }) => <h2 className="mb-3 mt-5 text-lg font-semibold text-slate-900">{children}</h2>,
  h3: ({ children }) => <h3 className="mb-2 mt-4 text-base font-semibold text-slate-900">{children}</h3>,
  p: ({ children }) => <p className="my-2 leading-7 text-slate-700">{children}</p>,
  ul: ({ children }) => <ul className="my-3 list-disc space-y-1 pl-6 text-slate-700">{children}</ul>,
  ol: ({ children }) => <ol className="my-3 list-decimal space-y-1 pl-6 text-slate-700">{children}</ol>,
  li: ({ children }) => <li className="pl-1 leading-7">{children}</li>,
  blockquote: ({ children }) => <blockquote className="my-3 border-l-4 border-indigo-200 pl-4 text-slate-600">{children}</blockquote>,
  a: ({ children, href }) => <a href={href} target="_blank" rel="noreferrer" className="font-medium text-indigo-700 underline decoration-indigo-300 underline-offset-2">{children}</a>,
  hr: () => <hr className="my-4 border-slate-200" />,
  pre: ({ children }) => <pre className="my-4 overflow-x-auto rounded-xl bg-slate-950 p-4 text-sm leading-6 text-slate-100">{children}</pre>,
  code: ({ children, className }) => {
    const isBlock = /language-/.test(className ?? "");
    return (
      <code className={isBlock ? `${className} font-mono text-slate-100` : "rounded bg-slate-200/80 px-1.5 py-0.5 font-mono text-[0.9em] text-indigo-800"}>
        {children}
      </code>
    );
  },
  table: ({ children }) => <div className="my-4 overflow-x-auto"><table className="w-full border-collapse text-left text-sm">{children}</table></div>,
  th: ({ children }) => <th className="border border-slate-200 bg-slate-100 px-3 py-2 font-semibold">{children}</th>,
  td: ({ children }) => <td className="border border-slate-200 px-3 py-2">{children}</td>,
};

function MarkdownContent({ children, className = "" }) {
  if (typeof children !== "string" || !children.trim()) return null;
  return (
    <div className={className}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[rehypeKatex]}
        components={markdownComponents}
      >
        {children}
      </ReactMarkdown>
    </div>
  );
}

function RichContent({ blocks, fallback }) {
  if (!Array.isArray(blocks) || blocks.length === 0) {
    return <MarkdownContent>{fallback}</MarkdownContent>;
  }

  return (
    <div className="space-y-3">
      {blocks.map((block, index) => {
        if (block.block_type === "math") {
          const math = block.display_mode === false
            ? `$${block.content}$`
            : `$$\n${block.content}\n$$`;
          return (
            <MarkdownContent key={`math-${index}`} className={block.display_mode === false ? "inline-block max-w-full overflow-x-auto" : "my-3 max-w-full overflow-x-auto rounded-xl bg-white px-3 py-4 text-center"}>
              {math}
            </MarkdownContent>
          );
        }

        if (block.block_type === "code") {
          return (
            <div key={`code-${index}`} className="overflow-hidden rounded-xl bg-slate-950">
              {block.language && <div className="border-b border-white/10 px-4 py-2 text-[11px] font-semibold uppercase tracking-wide text-slate-400">{block.language}</div>}
              <pre className="overflow-x-auto p-4 text-sm leading-6 text-slate-100"><code className="font-mono">{block.content}</code></pre>
            </div>
          );
        }

        return <MarkdownContent key={`text-${index}`}>{block.content}</MarkdownContent>;
      })}
    </div>
  );
}

function InteractiveFlashcards({ response, onSave }) {
  const [currentIndex, setCurrentIndex] = useState(0);
  const [revealed, setRevealed] = useState(false);
  const cards = response.cards ?? [];
  useEffect(() => {
    setCurrentIndex(0);
    setRevealed(false);
  }, [response]);
  if (cards.length === 0) return <p className="text-sm text-slate-500">No cards generated.</p>;
  const card = cards[currentIndex];
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">{response.title}</h2>
          <p className="mt-1 text-sm text-slate-500">{cards.length} cards · Card {currentIndex + 1} of {cards.length}</p>
        </div>
        {onSave && (
          <button type="button" onClick={() => onSave(response)} className="rounded-lg bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-700 hover:bg-indigo-100 transition">
            Save deck
          </button>
        )}
      </div>
      <div className="[perspective:1200px]">
        <button type="button" aria-label={revealed ? "Show flashcard question" : "Flip flashcard to reveal answer"} aria-pressed={revealed} onClick={() => setRevealed((value) => !value)} className="group relative min-h-[230px] w-full rounded-2xl text-left focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-indigo-300">
          <div className={`relative min-h-[230px] rounded-2xl border-2 border-indigo-100 bg-gradient-to-br from-white to-indigo-50/50 p-7 shadow-sm transition-transform duration-500 [transform-style:preserve-3d] motion-reduce:transition-none ${revealed ? "[transform:rotateY(180deg)]" : ""}`}>
            <div className="absolute inset-0 flex min-h-[230px] flex-col items-center justify-center p-7 text-center [backface-visibility:hidden]">
              <span className="absolute right-4 top-4 rounded-full bg-indigo-50 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider text-indigo-600">Question</span>
              <MarkdownContent className="text-lg font-medium leading-8 text-slate-900">{card.question}</MarkdownContent>
              <span className="mt-5 text-xs font-medium text-indigo-500">Click or press Enter to reveal</span>
            </div>
            <div className="absolute inset-0 flex min-h-[230px] flex-col items-center justify-center overflow-y-auto rounded-2xl bg-indigo-950 p-7 text-center text-white [backface-visibility:hidden] [transform:rotateY(180deg)]">
              <span className="absolute right-4 top-4 rounded-full bg-white/10 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider text-indigo-100">Answer</span>
              <MarkdownContent className="text-sm leading-7 text-indigo-50">{card.answer}</MarkdownContent>
              {card.source_excerpt && <p className="mt-4 border-l-2 border-indigo-300/60 pl-3 text-left text-xs italic leading-5 text-indigo-200">{card.source_excerpt}</p>}
              <span className="mt-5 text-xs font-medium text-indigo-200">Click to see the question</span>
            </div>
          </div>
        </button>
      </div>
      <div className="flex items-center justify-center gap-3">
        <button type="button" disabled={currentIndex === 0} onClick={() => { setCurrentIndex((i) => i - 1); setRevealed(false); }} className="rounded-xl border border-slate-200 px-4 py-2 text-sm font-medium text-slate-700 transition hover:bg-slate-50 disabled:opacity-40">
          ← Previous
        </button>
        <span className="text-xs text-slate-400">{currentIndex + 1} / {cards.length}</span>
        <button type="button" disabled={currentIndex === cards.length - 1} onClick={() => { setCurrentIndex((i) => i + 1); setRevealed(false); }} className="rounded-xl border border-slate-200 px-4 py-2 text-sm font-medium text-slate-700 transition hover:bg-slate-50 disabled:opacity-40">
          Next →
        </button>
      </div>
    </div>
  );
}

function NotesContent({ response, onSave }) {
  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-semibold text-slate-900">{response.title}</h2>
        {onSave && (
          <button type="button" onClick={() => onSave(response)} className="rounded-lg bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-700 hover:bg-emerald-100 transition">
            Save notes
          </button>
        )}
      </div>
      {(response.sections ?? []).map((section, index) => (
        <section key={`${section.headings}-${index}`} className="space-y-2">
          <h3 className="font-semibold text-slate-800">{section.headings}</h3>
          <RichContent blocks={section.content_blocks} fallback={section.content} />
          {section.key_terms?.length > 0 && (
            <div className="flex flex-wrap gap-2 pt-1">
              {section.key_terms.map((term) => (
                <span key={term} className="rounded-full bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700">
                  {term}
                </span>
              ))}
            </div>
          )}
        </section>
      ))}
    </div>
  );
}

function AssessmentContent({ response, onSave }) {
  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">Practice assessment</h2>
          <p className="mt-1 text-sm text-slate-500">{response.questions?.length ?? 0} questions</p>
        </div>
        {onSave && (
          <button type="button" onClick={() => onSave(response)} className="rounded-lg bg-violet-50 px-3 py-1.5 text-xs font-semibold text-violet-700 hover:bg-violet-100 transition">
            Save quiz
          </button>
        )}
      </div>
      {(response.questions ?? []).map((question, index) => {
        const multiSelect = Array.isArray(question.correct_answer);
        const options = multiSelect
          ? question.options.map((option, optionIndex) => ({ label: String.fromCharCode(65 + optionIndex), text: option }))
          : Object.entries(question.options ?? {}).map(([label, text]) => ({ label, text }));
        return (
          <section key={`question-${index}`} className="rounded-xl border border-slate-200 bg-white p-4">
            <p className="text-xs font-semibold uppercase tracking-wide text-indigo-600">Question {index + 1} · {multiSelect ? "Select all that apply" : "Multiple choice"}</p>
            <div className="mt-2 font-medium text-slate-900"><MarkdownContent>{question.question}</MarkdownContent></div>
            <div className="mt-3 space-y-2">
              {options.map((option) => (
                <div key={option.label} className="flex gap-3 rounded-lg bg-slate-50 px-3 py-2 text-sm">
                  <span className="font-semibold text-indigo-700">{option.label}.</span>
                  <div className="min-w-0"><MarkdownContent>{option.text}</MarkdownContent></div>
                </div>
              ))}
            </div>
            <details className="mt-3 text-sm">
              <summary className="cursor-pointer font-medium text-indigo-700">Show answer</summary>
              <p className="mt-2 text-slate-600">{multiSelect ? question.correct_answer.join(" · ") : question.correct_answer}</p>
            </details>
          </section>
        );
      })}
    </div>
  );
}

function MultiStepContent({ response, onSaveNotes, onSaveQuiz, onSaveFlashcards }) {
  const [activeTab, setActiveTab] = useState("");
  const tabs = [
    ...(response.generic_response?.length ? [{ key: "explanation", label: "Explanation" }] : []),
    ...(response.notes?.sections?.length ? [{ key: "notes", label: "Notes" }] : []),
    ...(response.flashcards?.cards?.length ? [{ key: "flashcards", label: "Flashcards" }] : []),
    ...(response.quiz?.questions?.length ? [{ key: "quiz", label: "Quiz" }] : []),
  ];
  const availableTabKeys = tabs.map((tab) => tab.key).join("|");
  useEffect(() => {
    if (!tabs.some((tab) => tab.key === activeTab)) {
      setActiveTab(tabs[0]?.key ?? "");
    }
  }, [availableTabKeys, activeTab]);

  if (tabs.length === 0) {
    return <p className="text-sm text-slate-500">No requested study materials were generated.</p>;
  }

  return (
    <div className="space-y-4">
      <div className="flex gap-1 rounded-xl bg-slate-100 p-1">
        {tabs.map((tab) => (
          <button
            key={tab.key}
            type="button"
            onClick={() => setActiveTab(tab.key)}
            className={`flex-1 rounded-lg px-3 py-2 text-xs font-semibold transition ${
              activeTab === tab.key
                ? "bg-white text-indigo-700 shadow-sm"
                : "text-slate-500 hover:text-slate-700"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>
      {activeTab === "explanation" && (
        <RichContent blocks={response.generic_response} />
      )}
      {activeTab === "notes" && response.notes && (
        <NotesContent response={response.notes} onSave={onSaveNotes} />
      )}
      {activeTab === "flashcards" && response.flashcards && (
        <InteractiveFlashcards response={response.flashcards} onSave={onSaveFlashcards} />
      )}
      {activeTab === "quiz" && response.quiz && (
        <AssessmentContent response={response.quiz} onSave={onSaveQuiz} />
      )}
    </div>
  );
}

function ResponseContent({ message, onSaveNotes, onSaveQuiz, onSaveFlashcards }) {
  const response = message.response ?? {};

  if (message.schemaType === "GeneratedNotes") {
    return <NotesContent response={response} onSave={onSaveNotes} />;
  }

  if (message.schemaType === "FlashcardDeck") {
    return <InteractiveFlashcards response={response} onSave={onSaveFlashcards} />;
  }

  if (message.schemaType === "Assessment") {
    return <AssessmentContent response={response} onSave={onSaveQuiz} />;
  }

  if (message.schemaType === "MultiStepResponse") {
    return (
      <MultiStepContent
        response={response}
        onSaveNotes={onSaveNotes}
        onSaveQuiz={onSaveQuiz}
        onSaveFlashcards={onSaveFlashcards}
      />
    );
  }

  return <RichContent blocks={response.content_blocks} fallback={response.txt ?? "The model returned an empty response."} />;
}

function getErrorMessage(error) {
  const data = error.response?.data;
  if (typeof data?.detail === "string") return data.detail;
  if (error.response?.status === 429) return "You've reached the hourly chat limit. Please try again later.";
  if (error.response?.status === 400) {
    const value = Object.values(data ?? {}).flat().find((item) => typeof item === "string");
    if (value) return value;
  }
  return "I couldn't generate a response. Check your connection and try again.";
}

export default function ChatPage() {
  const [catalog, setCatalog] = useState([]);
  const [catalogLoading, setCatalogLoading] = useState(true);
  const [catalogError, setCatalogError] = useState("");
  const [provider, setProvider] = useState("google-groq");
  const [model, setModel] = useState("");
  const [documents, setDocuments] = useState([]);
  const [useDocuments, setUseDocuments] = useState(false);
  const [uploading, setUploading] = useState(false);
  const fileInputRef = useRef(null);
  const [messages, setMessages] = useState([]);
  const [conversations, setConversations] = useState([]);
  const [activeConversationId, setActiveConversationId] = useState(null);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [savedNotice, setSavedNotice] = useState("");
  const [prompt, setPrompt] = useState("");
  const [busy, setBusy] = useState(false);
  const [statusText, setStatusText] = useState("");
  const [error, setError] = useState("");
  const transcriptRef = useRef(null);
  const inputRef = useRef(null);

  const availableProviders = useMemo(
    () => catalog.filter((item) => item.configured && item.models?.length),
    [catalog]
  );
  const selectedProvider = availableProviders.find((item) => item.provider === provider);
  const availableModels = selectedProvider?.models ?? [];

  useEffect(() => {
    let active = true;
    const loadInitialData = async () => {
      setCatalogLoading(true);
      const [catalogResult, documentsResult, conversationsResult] = await Promise.allSettled([
        api.get("/model-catalog/"),
        api.get("/documents/"),
        api.get("/conversations/"),
      ]);

      if (!active) return;
      if (catalogResult.status === "fulfilled") {
        const providers = catalogResult.value.data?.providers ?? [];
        setCatalog(providers);
        const first =
          providers.find((item) => item.provider === "google-groq" && item.configured && item.models?.length) ??
          providers.find((item) => item.configured && item.models?.length);
        if (first) {
          setProvider(first.provider);
          setModel(first.models[0].id);
        } else {
          setCatalogError("No supported AI models are available. Configure a Gemini or Groq API key on the backend.");
        }
      } else {
        setCatalogError("Couldn't load available AI models. Please refresh the page.");
      }

      if (documentsResult.status === "fulfilled") {
        const data = documentsResult.value.data;
        setDocuments(Array.isArray(data) ? data : data?.results ?? []);
      }
      if (conversationsResult.status === "fulfilled") {
        const convData = conversationsResult.value.data;
        setConversations(Array.isArray(convData) ? convData : convData?.results ?? []);
      }
      setCatalogLoading(false);
    };

    loadInitialData();
    return () => { active = false; };
  }, []);

  useEffect(() => {
    transcriptRef.current?.scrollTo({
      top: transcriptRef.current.scrollHeight,
      behavior: "smooth",
    });
  }, [messages, busy, statusText]);

  const handleProviderChange = (event) => {
    const nextProvider = availableProviders.find((item) => item.provider === event.target.value);
    setProvider(nextProvider?.provider ?? "");
    setModel(nextProvider?.models?.[0]?.id ?? "");
  };

  const loadConversation = async (convId) => {
    setError("");
    try {
      const res = await api.get(`/conversations/${convId}/`);
      setActiveConversationId(convId);
      const loaded = (res.data?.messages ?? []).map((m) =>
        m.role === "user"
          ? { role: "user", content: m.content }
          : { role: "assistant", schemaType: m.schema_type, response: m.response }
      );
      setMessages(loaded);
    } catch {
      setError("Failed to load conversation.");
    }
  };

  const startNewChat = () => {
    setActiveConversationId(null);
    setMessages([]);
    setError("");
    setSavedNotice("");
    inputRef.current?.focus();
  };

  const deleteConversation = async (convId, e) => {
    e.stopPropagation();
    try {
      await api.delete(`/conversations/${convId}/`);
      setConversations((prev) => prev.filter((c) => c.id !== convId));
      if (activeConversationId === convId) {
        startNewChat();
      }
    } catch {
      setError("Failed to delete conversation.");
    }
  };

  const saveGeneratedNote = async (resp) => {
    try {
      await api.post("/notes/", {
        title: resp.title || "Generated Study Notes",
        content: resp,
      });
      setSavedNotice("Saved to Notes!");
      window.setTimeout(() => setSavedNotice(""), 3000);
    } catch {
      setError("Failed to save note.");
    }
  };

  const saveGeneratedQuiz = async (resp) => {
    try {
      await api.post("/quizzes/", {
        title: resp.title || "Practice Quiz",
        questions: resp.questions ?? [],
      });
      setSavedNotice("Saved to Quizzes!");
      window.setTimeout(() => setSavedNotice(""), 3000);
    } catch {
      setError("Failed to save quiz.");
    }
  };

  const saveGeneratedFlashcards = async (resp) => {
    setError("");
    const cards = resp.cards ?? [];
    if (cards.length === 0) {
      setError("There are no flashcards to save.");
      return;
    }

    let deckResponse;
    try {
      deckResponse = await api.post("/decks/", {
        title: resp.title || "Generated Flashcards",
        description: `${cards.length} AI-generated flashcards`,
      });
    } catch {
      setError("Failed to create the flashcard deck.");
      return;
    }

    const deckId = deckResponse.data?.id;
    if (!deckId) {
      setError("The deck was created, but its ID was missing, so the cards could not be saved.");
      return;
    }

    const results = await Promise.allSettled(
      cards.map((card) =>
        api.post("/cards/", {
          deck: deckId,
          front: card.question,
          back: card.answer,
        })
      )
    );
    const savedCount = results.filter((result) => result.status === "fulfilled").length;
    const failedCount = cards.length - savedCount;
    if (failedCount === 0) {
      setSavedNotice(`Saved deck and all ${savedCount} cards! Open My Decks to study.`);
      window.setTimeout(() => setSavedNotice(""), 3000);
    } else {
      setError(`Deck created. Saved ${savedCount} of ${cards.length} cards; ${failedCount} failed.`);
    }
  };

  const handleFileUpload = async (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setError("");
    try {
      const formData = new FormData();
      formData.append("file", file);
      await api.post("/documents/", formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      const docsRes = await api.get("/documents/");
      setDocuments(Array.isArray(docsRes.data) ? docsRes.data : []);
      setUseDocuments(true);
    } catch (uploadError) {
      setError(getErrorMessage(uploadError));
    } finally {
      setUploading(false);
      event.target.value = "";
    }
  };

  const streamResponse = async (schemaType, fullResponse) => {
    const msgId = `stream-${Date.now()}`;
    const initial =
      schemaType === "GenericResponse"
        ? { ...fullResponse, txt: "", content_blocks: [] }
        : schemaType === "GeneratedNotes"
          ? { ...fullResponse, sections: [] }
          : schemaType === "Assessment"
            ? { ...fullResponse, questions: [] }
            : schemaType === "FlashcardDeck"
              ? { ...fullResponse, cards: [] }
              : fullResponse;

    setMessages((current) => [
      ...current,
      { id: msgId, role: "assistant", schemaType, response: initial },
    ]);

    const updateMsg = (nextResponse) => {
      setMessages((current) =>
        current.map((m) => (m.id === msgId ? { ...m, response: nextResponse } : m))
      );
    };

    const sleep = (ms) => new Promise((r) => window.setTimeout(r, ms));

    if (schemaType === "GenericResponse" && typeof fullResponse?.txt === "string") {
      const text = fullResponse.txt;
      const step = Math.max(6, Math.ceil(text.length / 60));
      for (let i = step; i < text.length; i += step) {
        updateMsg({ ...fullResponse, txt: text.slice(0, i), content_blocks: [] });
        await sleep(16);
      }
    } else if (schemaType === "GeneratedNotes" && Array.isArray(fullResponse?.sections)) {
      for (let i = 1; i <= fullResponse.sections.length; i += 1) {
        updateMsg({ ...fullResponse, sections: fullResponse.sections.slice(0, i) });
        await sleep(140);
      }
    } else if (schemaType === "Assessment" && Array.isArray(fullResponse?.questions)) {
      for (let i = 1; i <= fullResponse.questions.length; i += 1) {
        updateMsg({ ...fullResponse, questions: fullResponse.questions.slice(0, i) });
        await sleep(120);
      }
    } else if (schemaType === "FlashcardDeck" && Array.isArray(fullResponse?.cards)) {
      for (let i = 1; i <= fullResponse.cards.length; i += 1) {
        updateMsg({ ...fullResponse, cards: fullResponse.cards.slice(0, i) });
        await sleep(100);
      }
    }

    updateMsg(fullResponse);
  };

  const sendMessage = async (event) => {
    event?.preventDefault();
    const cleanPrompt = prompt.trim();
    if (!cleanPrompt || busy || !provider || !model) return;

    setError("");
    setMessages((current) => [...current, { role: "user", content: cleanPrompt }]);
    setPrompt("");
    setBusy(true);
    setStatusText("Thinking through your request…");
    const statusTimer = window.setTimeout(() => setStatusText("Generating your response…"), 1100);

    try {
      const response = await api.post(
        "/chat/",
        {
          prompt: cleanPrompt,
          provider,
          model,
          use_documents: useDocuments,
          conversation_id: activeConversationId,
        },
        { timeout: 120000 }
      );
      const convId = response.data.conversation_id;
      if (convId && convId !== activeConversationId) {
        setActiveConversationId(convId);
        const convRes = await api.get("/conversations/");
        setConversations(Array.isArray(convRes.data) ? convRes.data : convRes.data?.results ?? []);
      }
      await streamResponse(response.data.schema_type, response.data.response);
    } catch (requestError) {
      setError(getErrorMessage(requestError));
    } finally {
      window.clearTimeout(statusTimer);
      setBusy(false);
      setStatusText("");
      inputRef.current?.focus();
    }
  };

  return (
    <div className="flex min-h-screen flex-col bg-[#f7f8fc] text-slate-900">
      <header className="sticky top-0 z-10 border-b border-slate-200/80 bg-white/90 backdrop-blur">
        <div className="mx-auto flex w-full max-w-7xl items-center justify-between gap-4 px-5 py-3.5">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setSidebarOpen((v) => !v)}
              className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-100"
              title="Toggle chat history"
            >
              {sidebarOpen ? "Hide History" : "History"}
            </button>
            <Link to="/" className="flex items-center gap-3">
              <span className="grid h-9 w-9 place-items-center rounded-xl bg-indigo-600 text-sm font-bold text-white shadow-sm shadow-indigo-200">S</span>
              <span className="text-lg font-semibold tracking-tight">Study Synth</span>
            </Link>
          </div>
          <nav className="flex items-center gap-2 text-sm">
            {savedNotice && (
              <span className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-700">
                {savedNotice}
              </span>
            )}
            <Link to="/quizzes" className="rounded-lg px-3 py-2 font-medium text-slate-600 transition hover:bg-slate-100 hover:text-slate-900">
              Quizzes
            </Link>
            <Link to="/notes" className="rounded-lg px-3 py-2 font-medium text-slate-600 transition hover:bg-slate-100 hover:text-slate-900">
              Notes
            </Link>
            <Link to="/" className="rounded-lg px-3 py-2 font-medium text-slate-600 transition hover:bg-slate-100 hover:text-slate-900">
              My decks <span aria-hidden="true">→</span>
            </Link>
          </nav>
        </div>
      </header>

      <div className="mx-auto flex w-full max-w-7xl flex-1 gap-4 px-4 pb-5 pt-4 sm:px-6">
        {sidebarOpen && (
          <aside className="hidden w-64 shrink-0 flex-col rounded-2xl border border-slate-200 bg-white p-3 shadow-sm md:flex">
            <button
              type="button"
              onClick={startNewChat}
              className="mb-3 w-full rounded-xl bg-slate-900 px-3 py-2.5 text-sm font-medium text-white transition hover:bg-slate-800"
            >
              + New Chat
            </button>
            <p className="mb-2 px-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              Recent Chats
            </p>
            <div className="flex-1 space-y-1 overflow-y-auto">
              {conversations.length === 0 ? (
                <p className="px-2 py-2 text-xs text-slate-400">No past chats yet.</p>
              ) : (
                conversations.map((conv) => (
                  <div
                    key={conv.id}
                    onClick={() => loadConversation(conv.id)}
                    className={`group flex cursor-pointer items-center justify-between rounded-xl px-3 py-2 text-sm transition ${
                      activeConversationId === conv.id
                        ? "bg-indigo-50 font-medium text-indigo-900"
                        : "text-slate-700 hover:bg-slate-100"
                    }`}
                  >
                    <span className="truncate">{conv.title || "New chat"}</span>
                    <button
                      type="button"
                      onClick={(e) => deleteConversation(conv.id, e)}
                      className="ml-2 text-xs text-slate-400 opacity-0 hover:text-red-600 group-hover:opacity-100"
                      title="Delete chat"
                    >
                      ×
                    </button>
                  </div>
                ))
              )}
            </div>
          </aside>
        )}

      <main className="flex min-w-0 flex-1 flex-col">
        <section className="mb-5 flex flex-col gap-4 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-indigo-600">Study assistant</p>
            <h1 className="mt-1 text-xl font-semibold tracking-tight">What are we learning today?</h1>
          </div>
          <div className="grid grid-cols-1 gap-2 sm:min-w-[330px] sm:grid-cols-2">
            <label className="text-xs font-medium text-slate-500">
              Provider
              <select value={provider} onChange={handleProviderChange} disabled={catalogLoading || !availableProviders.length || busy} className="mt-1 block w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 outline-none transition focus:border-indigo-400 focus:ring-2 focus:ring-indigo-100 disabled:bg-slate-50">
                {availableProviders.map((item) => <option key={item.provider} value={item.provider}>{item.label}</option>)}
              </select>
            </label>
            <label className="text-xs font-medium text-slate-500">
              Model
              <select value={model} onChange={(event) => setModel(event.target.value)} disabled={catalogLoading || !availableModels.length || busy} className="mt-1 block w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 outline-none transition focus:border-indigo-400 focus:ring-2 focus:ring-indigo-100 disabled:bg-slate-50">
                {availableModels.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
              </select>
            </label>
          </div>
        </section>

        {catalogError && (
          <div role="alert" className="mb-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">{catalogError}</div>
        )}
        {availableProviders.length > 0 && selectedProvider?.error && (
          <div className="mb-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">{selectedProvider.error}</div>
        )}

        <section ref={transcriptRef} aria-live="polite" className="min-h-[420px] space-y-6 rounded-2xl border border-slate-200 bg-white px-4 py-6 shadow-sm sm:px-7">
          {messages.length === 0 ? (
            <div className="mx-auto flex min-h-[420px] max-w-2xl flex-col items-center justify-center text-center">
              <div className="grid h-14 w-14 place-items-center rounded-2xl bg-indigo-50 text-2xl text-indigo-600">✦</div>
              <h2 className="mt-5 text-2xl font-semibold tracking-tight">A clearer way to study.</h2>
              <p className="mt-2 max-w-lg text-sm leading-6 text-slate-500">Ask a question, create structured notes, or generate flashcards. Your request is routed through the same study pipeline used by your decks.</p>
              <div className="mt-7 grid w-full gap-2 text-left sm:grid-cols-3">
                {suggestions.map((suggestion) => (
                  <button key={suggestion} type="button" onClick={() => { setPrompt(suggestion); inputRef.current?.focus(); }} className="rounded-xl border border-slate-200 p-3 text-sm leading-5 text-slate-600 transition hover:border-indigo-200 hover:bg-indigo-50/60 hover:text-slate-900">
                    {suggestion}<span className="mt-2 block text-indigo-500">↗</span>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((message, index) => (
              <article key={`${message.role}-${index}`} className={`flex gap-3 ${message.role === "user" ? "justify-end" : "justify-start"}`}>
                {message.role === "assistant" && <div className="mt-1 grid h-8 w-8 shrink-0 place-items-center rounded-xl bg-indigo-600 text-xs font-bold text-white">S</div>}
                <div className={message.role === "user" ? "max-w-[85%] rounded-2xl rounded-br-md bg-indigo-600 px-4 py-3 text-sm leading-6 text-white sm:max-w-[75%]" : "min-w-0 max-w-[92%] flex-1 rounded-2xl rounded-tl-md bg-slate-50 px-4 py-4 sm:max-w-[88%] sm:px-5"}>
                  {message.role === "user" ? <p className="whitespace-pre-wrap">{message.content}</p> : <ResponseContent message={message} onSaveNotes={saveGeneratedNote} onSaveQuiz={saveGeneratedQuiz} onSaveFlashcards={saveGeneratedFlashcards} />}
                </div>
                {message.role === "user" && <div className="mt-1 grid h-8 w-8 shrink-0 place-items-center rounded-full bg-slate-200 text-xs font-semibold text-slate-600">You</div>}
              </article>
            ))
          )}
          {busy && (
            <div className="flex items-center gap-3 text-sm text-slate-500">
              <div className="grid h-8 w-8 place-items-center rounded-xl bg-indigo-600 text-xs font-bold text-white">S</div>
              <div className="flex items-center gap-2 rounded-xl bg-slate-50 px-4 py-3">
                <span className="h-2 w-2 animate-pulse rounded-full bg-indigo-500" />
                {statusText}
              </div>
            </div>
          )}
          {error && <p role="alert" className="ml-11 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>}
        </section>

        <form onSubmit={sendMessage} className="mt-4 rounded-2xl border border-slate-200 bg-white p-3 shadow-lg shadow-slate-200/40">
          <textarea
            ref={inputRef}
            value={prompt}
            onChange={(event) => setPrompt(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                sendMessage(event);
              }
            }}
            maxLength={5000}
            rows={2}
            placeholder="Message Study Synth…"
            disabled={busy || !provider || !model}
            className="max-h-40 min-h-[56px] w-full resize-y border-0 bg-transparent px-2 py-2 text-sm leading-6 text-slate-800 outline-none placeholder:text-slate-400 focus:ring-0 disabled:opacity-60"
          />
          <div className="flex flex-col gap-3 border-t border-slate-100 px-2 pt-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex flex-wrap items-center gap-3">
              <label className="flex items-center gap-2 text-xs text-slate-500">
                <input type="checkbox" checked={useDocuments} onChange={(event) => setUseDocuments(event.target.checked)} disabled={busy || documents.length === 0} className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500" />
                Use my source documents ({documents.length})
              </label>
              <input
                ref={fileInputRef}
                type="file"
                onChange={handleFileUpload}
                className="hidden"
                accept=".pdf,.txt,.md,.docx"
              />
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                disabled={busy || uploading}
                className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700 transition hover:bg-slate-100 disabled:opacity-50"
              >
                {uploading ? "Uploading…" : "+ Upload file"}
              </button>
            </div>
            <div className="flex items-center justify-between gap-3 sm:justify-end">
              <span className="text-xs text-slate-400">Enter to send · Shift + Enter for a new line</span>
              <button type="submit" disabled={busy || !prompt.trim() || !provider || !model || catalogLoading} className="rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-40">
                {busy ? "Working…" : "Send ↑"}
              </button>
            </div>
          </div>
        </form>
        <p className="pb-1 pt-3 text-center text-xs text-slate-400">AI responses can contain mistakes. Review important information.</p>
      </main>
      </div>
    </div>
  );
}
