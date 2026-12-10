import { isValidElement, useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";
import api from "../api/apiClient";
import { schemaGenerators } from "../api/schemaGeneration";
import { mergeModelCatalog } from "../api/modelCatalog";
import MermaidDiagram from "./MermaidDiagram";

const outputTypes = {
  flashcards: {
    schemaType: "FlashcardDeck",
    label: "Flashcards",
    placeholder: "What should these flashcards cover?",
    instruction: (prompt) => `Create a flashcard deck for this request: ${prompt}`,
    collectionPath: "/decks/",
    collectionLabel: "deck",
  },
  notes: {
    schemaType: "GeneratedNotes",
    label: "Notes",
    placeholder: "What topic should these notes explain?",
    instruction: (prompt) => `Create structured study notes about: ${prompt}`,
    collectionPath: "/notes/",
    collectionLabel: "note",
  },
  quiz: {
    schemaType: "Assessment",
    label: "Quiz",
    placeholder: "What topic should the quiz cover?",
    instruction: (prompt) => `Create a 10-question multiple-choice practice quiz about: ${prompt}`,
    collectionPath: "/quizzes/",
    collectionLabel: "quiz",
  },
};

function PreviewMarkdown({ children, filename }) {
  if (typeof children !== "string" || !children.trim()) return null;

  const components = {
    pre: ({ children: codeChildren }) => {
      const content = Array.isArray(codeChildren)
        ? codeChildren.find((child) => isValidElement(child))
        : codeChildren;
      if (isValidElement(content) && content.type === MermaidDiagram) return content;
      return <pre className="overflow-x-auto rounded-xl bg-slate-950 p-3 text-sm leading-6 text-slate-100">{codeChildren}</pre>;
    },
    code: ({ children: code, className }) => {
      if (/language-mermaid/i.test(className ?? "")) {
        return <MermaidDiagram source={String(code).replace(/\n$/, "")} filename={filename} />;
      }
      return <code className={className}>{code}</code>;
    },
  };

  return (
    <div className="prose prose-slate max-w-none text-sm leading-6 prose-a:text-indigo-700 prose-pre:my-3">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[rehypeKatex]}
        components={components}
      >
        {children}
      </ReactMarkdown>
    </div>
  );
}

function PreviewContent({ blocks, fallback, filename }) {
  if (!Array.isArray(blocks) || blocks.length === 0) {
    return <PreviewMarkdown filename={filename}>{fallback || ""}</PreviewMarkdown>;
  }

  return (
    <div className="space-y-3">
      {blocks.map((block, index) => {
        if (block.block_type === "math") {
          const math = block.display_mode === false ? `$${block.content}$` : `$$\n${block.content}\n$$`;
          return <PreviewMarkdown key={`math-${index}`} filename={`${filename}-math-${index}`}>{math}</PreviewMarkdown>;
        }

        if (block.block_type === "code") {
          return (
            <div key={`code-${index}`} className="overflow-hidden rounded-xl bg-slate-950">
              {block.language && <div className="border-b border-white/10 px-3 py-2 text-[11px] font-semibold uppercase tracking-wide text-slate-400">{block.language}</div>}
              <pre className="overflow-x-auto p-3 text-sm leading-6 text-slate-100"><code className="font-mono">{block.content}</code></pre>
            </div>
          );
        }

        if (block.block_type === "diagram") {
          return <MermaidDiagram key={`diagram-${index}`} source={block.content} filename={`${filename}-diagram-${index + 1}`} />;
        }

        return <PreviewMarkdown key={`text-${index}`} filename={`${filename}-text-${index}`}>{block.content || ""}</PreviewMarkdown>;
      })}
    </div>
  );
}

function GeneratedPreview({ result }) {
  const [flipped, setFlipped] = useState({});
  const [answers, setAnswers] = useState({});
  const [checked, setChecked] = useState(false);
  if (!result) return null;
  const { schema_type: schema, response } = result;

  if (schema === "GeneratedNotes") {
    return (
      <div className="space-y-3">
        <h3 className="font-semibold text-slate-900">{response.title}</h3>
        {(response.sections ?? []).map((section, index) => (
          <details key={`${section.headings}-${index}`} open className="rounded-lg bg-white p-3">
            <summary className="cursor-pointer text-sm font-semibold text-slate-800">{section.headings || `Section ${index + 1}`}</summary>
            <div className="mt-2 text-slate-600">
              <PreviewContent
                blocks={section.content_blocks}
                fallback={section.content}
                filename={`generated-section-${index + 1}`}
              />
            </div>
            {!!section.key_terms?.length && <p className="mt-2 text-xs text-indigo-700">Key terms: {section.key_terms.join(", ")}</p>}
          </details>
        ))}
      </div>
    );
  }

  if (schema === "FlashcardDeck") {
    return (
      <div>
        <h3 className="font-semibold text-slate-900">{response.title} · click a card to flip</h3>
        <ul className="mt-2 grid gap-2 sm:grid-cols-2">
          {(response.cards ?? []).map((card, index) => (
            <li key={`${card.question}-${index}`}>
              <button type="button" onClick={() => setFlipped((current) => ({ ...current, [index]: !current[index] }))} className="min-h-24 w-full rounded-lg bg-white p-3 text-left text-sm hover:ring-2 hover:ring-indigo-200">
                <span className="mb-1 block text-xs font-semibold uppercase text-indigo-600">{flipped[index] ? "Answer" : "Question"} · {index + 1}</span>
                <span className="font-medium text-slate-800">{flipped[index] ? card.answer : card.question}</span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    );
  }

  if (schema === "Assessment") {
    const questions = response.questions ?? [];
    return (
      <div>
        <h3 className="font-semibold text-slate-900">Practice quiz · {questions.length} questions</h3>
        <ol className="mt-2 space-y-3">
          {questions.map((question, index) => (
            <li key={`${question.question}-${index}`} className="rounded-lg bg-white p-3 text-sm">
              {(() => {
                const expected = [question.correct_answer, ...(question.multiple_correct_answers ?? [])];
                const multi = expected.length > 1;
                const chosen = answers[index] ?? (multi ? [] : "");
                const isCorrect = multi
                  ? Array.isArray(chosen) && chosen.length === expected.length && expected.every((label) => chosen.includes(label))
                  : chosen === question.correct_answer;
                return <>
              <p className="font-medium text-slate-800">{index + 1}. {question.question}{multi ? " (select all that apply)" : ""}</p>
              <div className="mt-2 space-y-1">
                {Object.entries(question.options ?? {}).map(([label, text]) => {
                  const selected = multi ? chosen.includes(label) : chosen === label;
                  const correct = expected.includes(label);
                  return <label key={label} className={`flex cursor-pointer items-start gap-2 rounded p-1.5 ${checked && correct ? "bg-emerald-50 text-emerald-800" : "text-slate-700"}`}>
                    <input type={multi ? "checkbox" : "radio"} name={`generated-quiz-${index}`} checked={selected} onChange={() => setAnswers((current) => ({ ...current, [index]: multi ? (selected ? chosen.filter((item) => item !== label) : [...chosen, label]) : label }))} />
                    <span>{label}. {text}</span>
                  </label>;
                })}
              </div>
              {checked && <p className="mt-1 text-xs text-slate-600">{isCorrect ? "Correct" : `Answer: ${expected.join(", ")}`}{question.explanation ? ` · ${question.explanation}` : ""}</p>}
                </>;
              })()}
            </li>
          ))}
        </ol>
        <button type="button" onClick={() => setChecked(true)} className="mt-3 rounded-lg border border-indigo-200 bg-white px-3 py-1.5 text-sm font-semibold text-indigo-700 hover:bg-indigo-50">Check answers</button>
      </div>
    );
  }

  if (schema === "MultiStepResponse") return <p className="whitespace-pre-wrap text-sm text-slate-700">{response.generic_response?.map((block) => block.content).filter(Boolean).join("\n") || "Generated successfully."}</p>;
  if (schema === "GenericResponse") return <p className="whitespace-pre-wrap text-sm leading-6 text-slate-700">{response.txt}</p>;
  return <p className="text-sm text-slate-700">Generated successfully.</p>;
}

export default function MiniPrompt({ kind, onSaved }) {
  const config = outputTypes[kind];
  const [prompt, setPrompt] = useState("");
  const [modelChoice, setModelChoice] = useState(null);
  const [catalog, setCatalog] = useState([]);
  const [loadingCatalog, setLoadingCatalog] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [collections, setCollections] = useState([]);
  const [collectionId, setCollectionId] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveStatus, setSaveStatus] = useState("");
  const [added, setAdded] = useState(false);
  const [documents, setDocuments] = useState([]);
  const [useDocuments, setUseDocuments] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [deletingDocumentId, setDeletingDocumentId] = useState(null);
  const fileInputRef = useRef(null);

  useEffect(() => {
    let active = true;
    api.get("/model-catalog/").then(({ data }) => {
      const providers = mergeModelCatalog(data?.providers ?? []);
      const provider = providers.find((item) => item.configured && item.models?.length);
      if (active) setCatalog(providers);
      if (active && provider) setModelChoice({ provider: provider.provider, model: provider.models[0].id });
      else if (active) setError("No configured model is available right now.");
    }).catch(() => { if (active) { const providers = mergeModelCatalog(); setCatalog(providers); setModelChoice({ provider: providers[0].provider, model: providers[0].models[0].id }); setError("Live model list unavailable; showing built-in provider choices."); } }).finally(() => { if (active) setLoadingCatalog(false); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    let active = true;
    api.get("/documents/").then(({ data }) => {
      if (active) setDocuments(Array.isArray(data) ? data : data?.results ?? []);
    }).catch(() => { if (active) setError("Couldn't load your source files."); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    let active = true;
    if (!result) return;
    api.get(config.collectionPath).then(({ data }) => {
      if (!active) return;
      const items = Array.isArray(data) ? data : [];
      setCollections(items);
      setCollectionId(items.length ? String(items[0].id) : "");
    }).catch(() => { if (active) setSaveStatus(`Couldn't load your ${config.collectionLabel}s.`); });
    return () => { active = false; };
  }, [config, result]);

  const uploadFiles = async (event) => {
    const files = Array.from(event.target.files ?? []);
    if (!files.length) return;
    const allowed = [".pdf", ".txt", ".docx", ".md", ".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"];
    if (files.some((file) => !allowed.some((ext) => file.name.toLowerCase().endsWith(ext)))) {
      setError("Choose PDF, TXT, DOCX, MD, PNG, JPG, WEBP, or TIFF files.");
      event.target.value = "";
      return;
    }
    if (files.length > 8 || documents.length + files.length > 20) {
      setError(files.length > 8 ? "Select up to 8 files per upload." : "You can store up to 20 source files.");
      event.target.value = "";
      return;
    }
    setUploading(true); setError("");
    try {
      for (const file of files) {
        const formData = new FormData();
        formData.append("file", file);
        await api.post("/documents/", formData, { headers: { "Content-Type": "multipart/form-data" } });
      }
      const { data } = await api.get("/documents/");
      setDocuments(Array.isArray(data) ? data : data?.results ?? []);
      setUseDocuments(true);
    } catch (uploadError) {
      setError(uploadError.response?.data?.detail || "Couldn't upload those files. Please try again.");
    } finally {
      setUploading(false);
      event.target.value = "";
    }
  };

  const deleteDocument = async (documentId) => {
    setDeletingDocumentId(documentId);
    setError("");
    try {
      await api.delete(`/documents/${documentId}/`);
      setDocuments((current) => {
        const remaining = current.filter((document) => document.id !== documentId);
        if (!remaining.length) setUseDocuments(false);
        return remaining;
      });
    } catch (deleteError) {
      setError(deleteError.response?.data?.detail || "Couldn't delete that file. Please try again.");
    } finally {
      setDeletingDocumentId(null);
    }
  };

  const submit = async (event) => {
    event.preventDefault();
    const cleanPrompt = prompt.trim();
    if (!cleanPrompt || !modelChoice || generating) return;
    setGenerating(true); setError(""); setResult(null); setSaveStatus(""); setAdded(false);
    try {
      const { data } = await schemaGenerators[config.schemaType]({ prompt: config.instruction(cleanPrompt), provider: modelChoice.provider, model: modelChoice.model, use_documents: useDocuments });
      setResult({ schema_type: data.schema_type, response: data.response });
      setPrompt("");
    } catch (requestError) {
      setError(requestError.response?.data?.detail || "Couldn't generate that right now. Please try again.");
    } finally { setGenerating(false); }
  };

  const saveFlashcardsAsDeck = async () => {
    if (kind !== "flashcards" || !result || saving || added) return;
    const cards = result.response.cards ?? [];
    if (!cards.length) { setSaveStatus("There are no flashcards to save."); return; }
    setSaving(true); setSaveStatus("");
    try {
      const { data: deck } = await api.post("/decks/", {
        title: result.response.title || "Generated Flashcards",
        description: `${cards.length} AI-generated flashcards`,
      });
      const saved = await Promise.allSettled(cards.map((card) => api.post("/cards/", {
        deck: deck.id, front: card.question, back: card.answer,
      })));
      const savedCount = saved.filter((item) => item.status === "fulfilled").length;
      if (savedCount === cards.length) {
        setSaveStatus(`Saved ${savedCount} flashcards to ${deck.title}.`);
        setAdded(true);
      } else {
        setSaveStatus(`Created ${deck.title}; saved ${savedCount} of ${cards.length} flashcards.`);
        setAdded(savedCount === cards.length);
      }
    } catch (saveError) {
      setSaveStatus(saveError.response?.data?.detail || "Couldn't save this flashcard deck.");
    } finally { setSaving(false); }
  };

  const addToCollection = async () => {
    const target = collections.find((item) => String(item.id) === collectionId);
    if (!result || !target) return;
    setSaving(true); setSaveStatus("");
    try {
      if (kind === "flashcards") {
        const cards = result.response.cards ?? [];
        const saved = await Promise.allSettled(cards.map((card) => api.post("/cards/", { deck: Number(target.id), front: card.question, back: card.answer })));
        const failedCards = cards.filter((_, index) => saved[index].status === "rejected");
        const count = cards.length - failedCards.length;
        setSaveStatus(count === cards.length ? `Added ${count} card${count === 1 ? "" : "s"} to ${target.title}.` : `Added ${count} of ${cards.length} cards; the remaining cards are still available below.`);
        if (failedCards.length) setResult((current) => ({ ...current, response: { ...current.response, cards: failedCards } }));
        else setAdded(true);
      } else if (kind === "notes") {
        const sections = [...(target.content?.sections ?? []), ...(result.response.sections ?? [])];
        const { data } = await api.patch(`/notes/${target.id}/`, { title: target.title, content: { ...(target.content ?? {}), title: target.content?.title ?? target.title, sections } });
        onSaved?.(data);
        setSaveStatus(`Added the generated sections to ${target.title}.`);
        setAdded(true);
      } else {
        const questions = [...(target.questions ?? []), ...(result.response.questions ?? [])];
        const { data } = await api.patch(`/quizzes/${target.id}/`, { questions });
        onSaved?.(data);
        setSaveStatus(`Added the generated questions to ${target.title}.`);
        setAdded(true);
      }
    } catch (requestError) {
      setSaveStatus(requestError.response?.data?.detail || `Couldn't add this to the selected ${config.collectionLabel}.`);
    } finally { setSaving(false); }
  };

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm" aria-label={`Generate ${config.label.toLowerCase()}`}>
      <div className="mb-3 flex items-center justify-between gap-3"><div><h2 className="text-sm font-semibold text-slate-900">Make {config.label.toLowerCase()} with AI</h2><p className="text-xs text-slate-500">One prompt, no chat history.</p></div>{modelChoice && <span className="max-w-[45%] truncate text-xs text-slate-400">{modelChoice.model}</span>}</div>
      <div className="mb-2 grid gap-2 sm:grid-cols-2">
        <label className="text-xs font-medium text-slate-600">Provider<select value={modelChoice?.provider ?? ""} onChange={(event) => { const next = catalog.find((item) => item.provider === event.target.value); setModelChoice(next ? { provider: next.provider, model: next.models[0]?.id ?? "" } : null); }} className="mt-1 block w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm">{catalog.filter((item) => item.configured && item.models?.length).map((item) => <option key={item.provider} value={item.provider}>{item.label}</option>)}</select></label>
        <label className="text-xs font-medium text-slate-600">Model<select value={modelChoice?.model ?? ""} onChange={(event) => setModelChoice((current) => current ? { ...current, model: event.target.value } : current)} className="mt-1 block w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm">{(catalog.find((item) => item.provider === modelChoice?.provider)?.models ?? []).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      </div>
      <div className="mb-3 flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 p-3">
        <input ref={fileInputRef} type="file" multiple accept=".pdf,.txt,.docx,.md,.png,.jpg,.jpeg,.webp,.tif,.tiff" onChange={uploadFiles} className="sr-only" />
        <button type="button" onClick={() => fileInputRef.current?.click()} disabled={uploading} className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-50">{uploading ? "Uploading?" : "Upload files"}</button>
        <label className="flex items-center gap-2 text-xs text-slate-600"><input type="checkbox" checked={useDocuments} onChange={(event) => setUseDocuments(event.target.checked)} disabled={!documents.length || uploading} />Use my source files ({documents.length})</label>
        {documents.map((file) => { const name = file.original_name || file.filename || file.name; return <span key={file.id} className="relative max-w-48 rounded-lg border border-slate-200 bg-white py-2 pl-3 pr-8 text-xs text-slate-600"><span className="block truncate" title={name}>{name}</span><button type="button" onClick={() => deleteDocument(file.id)} disabled={uploading || deletingDocumentId !== null} aria-label={`Delete ${name}`} title="Delete file" className="absolute right-1 top-1 grid h-5 w-5 place-items-center rounded-full text-base leading-none text-slate-500 hover:bg-rose-100 hover:text-rose-700 disabled:opacity-50">{deletingDocumentId === file.id ? "…" : "×"}</button></span>; })}
      </div>
      <form onSubmit={submit} className="flex flex-col gap-2 sm:flex-row sm:items-end">
        <label className="sr-only" htmlFor={`mini-prompt-${kind}`}>{config.placeholder}</label>
        <textarea id={`mini-prompt-${kind}`} value={prompt} onChange={(event) => setPrompt(event.target.value)} maxLength={5000} rows={2} placeholder={config.placeholder} className="min-h-11 w-full resize-y rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm text-slate-800 outline-none placeholder:text-slate-400 focus:border-indigo-400 focus:bg-white focus:ring-2 focus:ring-indigo-100" />
        <button type="submit" disabled={loadingCatalog || generating || !modelChoice || !prompt.trim()} className="shrink-0 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50">{loadingCatalog ? "Loading…" : generating ? "Generating…" : "Generate"}</button>
      </form>
      {error && <p role="alert" className="mt-2 text-sm text-rose-700">{error}</p>}
      {result && <div className="mt-4 rounded-xl border border-indigo-100 bg-indigo-50/60 p-3" aria-live="polite">
        <div className="max-h-80 overflow-y-auto"><GeneratedPreview key={`${result.schema_type}-${result.response?.title ?? "result"}`} result={result} /></div>
        {kind === "flashcards" && <button type="button" onClick={saveFlashcardsAsDeck} disabled={saving || added} className="mt-3 rounded-lg bg-indigo-600 px-3 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50">{saving ? "Saving?" : added ? "Saved as deck" : "Save flashcards as a new deck"}</button>}
        {!["MultiStepResponse", "GenericResponse"].includes(result.schema_type) && <div className="mt-3 flex flex-col gap-2 border-t border-indigo-100 pt-3 sm:flex-row sm:items-center">
          {collections.length ? <><label className="sr-only" htmlFor={`collection-${kind}`}>Choose an existing {config.collectionLabel}</label><select id={`collection-${kind}`} value={collectionId} onChange={(event) => setCollectionId(event.target.value)} className="min-w-0 flex-1 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm">{collections.map((item) => <option key={item.id} value={item.id}>{item.title || `Untitled ${config.collectionLabel}`}</option>)}</select><button type="button" disabled={saving || added || !collectionId} onClick={addToCollection} className="rounded-lg bg-indigo-600 px-3 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50">{saving ? "Adding…" : added ? "Added" : `Add to existing ${config.collectionLabel}`}</button></> : <p className="text-sm text-slate-600">Create a {config.collectionLabel} first to save this output.</p>}
        </div>}
        {saveStatus && <p role="status" className="mt-2 text-sm text-slate-700">{saveStatus}</p>}
      </div>}
    </section>
  );
}
