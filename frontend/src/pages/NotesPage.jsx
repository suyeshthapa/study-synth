import { isValidElement, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";
import api from "../api/apiClient";
import MiniPrompt from "../components/MiniPrompt";
import MermaidDiagram from "../components/MermaidDiagram";

const emptySection = () => ({ headings: "New Section", content: "", key_terms: [], context: "" });

function NoteMarkdown({ children, filename }) {
  if (!children?.trim()) return <p className="text-sm italic text-slate-400">No content in this section yet.</p>;
  const components = {
    pre: ({ children: codeChildren }) => {
      const content = Array.isArray(codeChildren) ? codeChildren.find((child) => isValidElement(child)) : codeChildren;
      if (isValidElement(content) && content.type === MermaidDiagram) return content;
      return <pre>{codeChildren}</pre>;
    },
    code: ({ children: code, className }) => {
      if (/language-mermaid/i.test(className ?? "")) {
        return <MermaidDiagram source={String(code).replace(/\n$/, "")} filename={filename} />;
      }
      return <code className={className}>{code}</code>;
    },
  };

  return <div className="prose prose-slate max-w-none prose-headings:font-semibold prose-a:text-indigo-700 prose-pre:overflow-x-auto prose-pre:rounded-xl prose-pre:bg-slate-900 prose-pre:text-slate-100">
    <ReactMarkdown remarkPlugins={[remarkGfm, remarkMath]} rehypePlugins={[rehypeKatex]} components={components}>{children}</ReactMarkdown>
  </div>;
}

function NoteContent({ blocks, fallback, filename }) {
  if (!Array.isArray(blocks) || blocks.length === 0) {
    return <NoteMarkdown filename={filename}>{fallback || ""}</NoteMarkdown>;
  }

  return <div className="space-y-3">
    {blocks.map((block, index) => {
      if (block.block_type === "math") {
        const math = block.display_mode === false ? `$${block.content}$` : `$$\n${block.content}\n$$`;
        return <NoteMarkdown key={`math-${index}`} filename={`${filename}-math-${index}`}>{math}</NoteMarkdown>;
      }

      if (block.block_type === "code") {
        return <div key={`code-${index}`} className="overflow-hidden rounded-xl bg-slate-950">
          {block.language && <div className="border-b border-white/10 px-4 py-2 text-[11px] font-semibold uppercase tracking-wide text-slate-400">{block.language}</div>}
          <pre className="overflow-x-auto p-4 text-sm leading-6 text-slate-100"><code className="font-mono">{block.content}</code></pre>
        </div>;
      }

      if (block.block_type === "diagram") {
        return <MermaidDiagram key={`diagram-${index}`} source={block.content} filename={`${filename}-diagram-${index + 1}`} />;
      }

      return <NoteMarkdown key={`text-${index}`} filename={`${filename}-text-${index}`}>{block.content || ""}</NoteMarkdown>;
    })}
  </div>;
}

export default function NotesPage() {
  const [notes, setNotes] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [title, setTitle] = useState("");
  const [sections, setSections] = useState([]);
  const [preview, setPreview] = useState(false);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [deletingId, setDeletingId] = useState(null);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");

  const selectNote = (note) => {
    setSelectedId(note.id);
    setTitle(note.title || "");
    const rawSections = note.content?.sections;
    setSections(Array.isArray(rawSections) ? rawSections : [emptySection()]);
    setPreview(true);
    setStatus("");
    setError("");
  };

  const loadNotes = async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.get("/notes/");
      const list = Array.isArray(res.data) ? res.data : [];
      setNotes(list);
      if (selectedId && list.some((note) => note.id === selectedId)) {
        const current = list.find((note) => note.id === selectedId);
        setTitle(current.title || "");
        setSections(Array.isArray(current.content?.sections) ? current.content.sections : [emptySection()]);
      } else if (list.length) selectNote(list[0]);
      else if (!selectedId) { setTitle(""); setSections([]); }
    } catch {
      setError("We couldn’t load your notes. Check your connection and try again.");
    } finally { setLoading(false); }
  };

  useEffect(() => {
    let ignore = false;
    const fetchNotes = async () => {
      setLoading(true);
      setError("");
      try {
        const res = await api.get("/notes/");
        if (ignore) return;
        const list = Array.isArray(res.data) ? res.data : [];
        setNotes(list);
        if (selectedId && list.some((note) => note.id === selectedId)) {
          const current = list.find((note) => note.id === selectedId);
          setTitle(current.title || "");
          setSections(Array.isArray(current.content?.sections) ? current.content.sections : [emptySection()]);
        } else if (list.length) {
          const first = list[0];
          setSelectedId(first.id);
          setTitle(first.title || "");
          setSections(Array.isArray(first.content?.sections) ? first.content.sections : [emptySection()]);
          setPreview(true);
        } else if (!selectedId) {
          setTitle("");
          setSections([]);
        }
      } catch {
        if (!ignore) setError("We couldn’t load your notes. Check your connection and try again.");
      } finally {
        if (!ignore) setLoading(false);
      }
    };
    fetchNotes();
    return () => { ignore = true; };
    // Initial load intentionally uses the current selection only.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const filteredNotes = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return notes;
    return notes.filter((note) => `${note.title || ""} ${(note.content?.sections || []).map((section) => `${section.headings || ""} ${section.content || ""} ${(section.key_terms || []).join(" ")}`).join(" ")}`.toLowerCase().includes(needle));
  }, [notes, query]);

  const createNewNote = () => {
    setSelectedId(null); setTitle("Untitled Study Note"); setSections([emptySection()]);
    setPreview(false); setStatus(""); setError("");
  };
  const updateSection = (idx, field, value) => setSections((prev) => prev.map((section, i) => {
    if (i !== idx) return section;
    const updated = { ...section, [field]: value };
    if (field === "content") delete updated.content_blocks;
    return updated;
  }));
  const saveNote = async () => {
    if (!title.trim()) { setError("Add a title before saving your note."); return; }
    setSaving(true); setError(""); setStatus("");
    const payload = { title: title.trim(), content: { title: title.trim(), sections } };
    try {
      if (selectedId) {
        const res = await api.patch(`/notes/${selectedId}/`, payload);
        setNotes((prev) => prev.map((note) => note.id === selectedId ? res.data : note));
      } else {
        const res = await api.post("/notes/", payload);
        setNotes((prev) => [res.data, ...prev]); setSelectedId(res.data.id);
      }
      setStatus("All changes saved");
    } catch { setError("Your note couldn’t be saved. Please try again."); }
    finally { setSaving(false); }
  };
  const deleteNote = async (id) => {
    if (!window.confirm("Delete this note? This can’t be undone.")) return;
    setDeletingId(id); setError("");
    try {
      await api.delete(`/notes/${id}/`);
      const remaining = notes.filter((note) => note.id !== id); setNotes(remaining);
      if (selectedId === id) {
        if (remaining.length) selectNote(remaining[0]);
        else { setSelectedId(null); setTitle(""); setSections([]); setPreview(false); }
      }
    } catch { setError("This note couldn’t be deleted. Please try again."); }
    finally { setDeletingId(null); }
  };

  const hasDocument = Boolean(selectedId) || title.length > 0;
  return (
    <div className="min-h-screen bg-[#f6f7fb] text-slate-900">
      <header className="border-b border-slate-200/80 bg-white">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-4 px-4 py-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-3"><Link to="/" className="rounded-lg px-2 py-1 text-sm text-slate-500 hover:bg-slate-100 hover:text-slate-900 focus-visible:outline-2 focus-visible:outline-indigo-600">← Home</Link><span className="text-slate-300">/</span><div><p className="text-xs font-semibold uppercase tracking-[.16em] text-indigo-600">Your library</p><h1 className="text-lg font-bold tracking-tight">Study notes</h1></div></div>
          <nav aria-label="Study navigation" className="flex items-center gap-2 text-sm"><Link to="/chat" className="rounded-xl bg-indigo-600 px-3.5 py-2 font-semibold text-white shadow-sm hover:bg-indigo-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600">Create with AI</Link><Link to="/quizzes" className="rounded-xl border border-slate-200 px-3.5 py-2 font-semibold text-slate-700 hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-indigo-600">Quizzes</Link></nav>
        </div>
      </header>

      <div className="mx-auto grid max-w-[1440px] grid-cols-1 gap-5 px-4 py-5 sm:px-6 md:py-7 lg:grid-cols-[300px_minmax(0,1fr)] lg:px-8">
        <aside aria-label="Notes library" className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm lg:sticky lg:top-6 lg:h-[calc(100vh-7rem)] lg:overflow-y-auto">
          <button type="button" onClick={createNewNote} className="flex w-full items-center justify-center gap-2 rounded-xl bg-slate-900 px-4 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600"><span aria-hidden="true" className="text-lg leading-none">+</span> New note</button>
          <label htmlFor="note-search" className="sr-only">Search notes</label>
          <div className="relative mt-4"><span aria-hidden="true" className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400">⌕</span><input id="note-search" type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search your notes" className="w-full rounded-xl border border-slate-200 bg-slate-50 py-2.5 pl-9 pr-3 text-sm outline-none transition placeholder:text-slate-400 focus:border-indigo-400 focus:bg-white focus:ring-2 focus:ring-indigo-100" /></div>
          <div className="mb-2 mt-5 flex items-center justify-between"><h2 className="text-xs font-bold uppercase tracking-[.14em] text-slate-500">All notes</h2><span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-500">{notes.length}</span></div>
          {loading ? <div className="space-y-2 py-2" aria-label="Loading notes" aria-busy="true">{[1, 2, 3].map((item) => <div key={item} className="h-[68px] animate-pulse rounded-xl bg-slate-100" />)}<p className="sr-only">Loading your notes…</p></div> : filteredNotes.length ? <ul className="space-y-1.5">{filteredNotes.map((note) => {
            const active = selectedId === note.id;
            const snippet = (note.content?.sections || []).find((section) => section.content?.trim())?.content?.replace(/[#*_`>[]()]/g, "") || "No preview available";
            return <li key={note.id} className={`group flex items-start gap-1 rounded-xl border p-2 transition ${active ? "border-indigo-100 bg-indigo-50/80" : "border-transparent hover:border-slate-200 hover:bg-slate-50"}`}><button type="button" aria-current={active ? "page" : undefined} onClick={() => selectNote(note)} className="min-w-0 flex-1 rounded-lg px-2 py-1 text-left focus-visible:outline-2 focus-visible:outline-indigo-600"><span className={`block truncate text-sm font-semibold ${active ? "text-indigo-950" : "text-slate-800"}`}>{note.title || "Untitled note"}</span><span className="mt-1 block line-clamp-2 text-xs leading-5 text-slate-500">{snippet}</span></button><button type="button" aria-label={`Delete ${note.title || "untitled note"}`} title="Delete note" disabled={deletingId === note.id} onClick={() => deleteNote(note.id)} className="rounded-lg p-2 text-slate-400 opacity-100 hover:bg-white hover:text-rose-600 focus-visible:outline-2 focus-visible:outline-rose-500 disabled:opacity-40 sm:opacity-0 sm:group-hover:opacity-100 sm:focus:opacity-100">{deletingId === note.id ? "…" : "×"}</button></li>;
          })}</ul> : <div className="rounded-xl border border-dashed border-slate-200 px-4 py-7 text-center"><span aria-hidden="true" className="text-2xl">⌕</span><p className="mt-2 text-sm font-semibold text-slate-700">{query ? "No matching notes" : "A fresh page awaits"}</p><p className="mt-1 text-xs leading-5 text-slate-500">{query ? "Try another title, topic, or keyword." : "Create a note to collect your ideas and study material."}</p></div>}
          {!loading && error && !notes.length && <button type="button" onClick={loadNotes} className="mt-3 w-full rounded-lg border border-rose-200 px-3 py-2 text-sm font-semibold text-rose-700 hover:bg-rose-50">Try loading again</button>}
        </aside>

        <main className="min-h-[65vh] overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
          <div className="mx-5 mt-5 sm:mx-8">
            <MiniPrompt kind="notes" onSaved={(savedNote) => {
              setNotes((current) => current.map((note) => note.id === savedNote.id ? savedNote : note));
              if (selectedId === savedNote.id) {
                setTitle(savedNote.title || "");
                setSections(Array.isArray(savedNote.content?.sections) ? savedNote.content.sections : []);
              }
            }} />
          </div>
          {error && <div role="alert" className="mx-5 mt-5 flex items-start justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800 sm:mx-8"><span>{error}</span><button type="button" aria-label="Dismiss error" onClick={() => setError("")} className="font-bold text-rose-600">×</button></div>}
          {loading && !hasDocument ? <div className="space-y-5 p-6 sm:p-10" aria-busy="true"><div className="h-8 w-2/3 animate-pulse rounded bg-slate-100"/><div className="h-4 w-1/3 animate-pulse rounded bg-slate-100"/><div className="h-48 animate-pulse rounded-2xl bg-slate-50"/><p className="sr-only">Preparing your notes…</p></div> : !hasDocument ? <div className="flex min-h-[65vh] flex-col items-center justify-center px-6 py-16 text-center"><div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-indigo-50 text-3xl text-indigo-600" aria-hidden="true">✎</div><h2 className="mt-5 text-xl font-bold tracking-tight">Your study space, ready</h2><p className="mt-2 max-w-sm text-sm leading-6 text-slate-500">Start a note from scratch, or create structured study material with AI in Chat.</p><div className="mt-6 flex flex-wrap justify-center gap-3"><button type="button" onClick={createNewNote} className="rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600">Create a note</button><Link to="/chat" className="rounded-xl border border-slate-200 px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50">Generate in Chat</Link></div></div> : <>
            <div className="border-b border-slate-100 px-5 py-5 sm:px-8 sm:py-6"><div className="flex flex-wrap items-start justify-between gap-4"><div className="min-w-0 flex-1"><p className="text-xs font-semibold uppercase tracking-[.14em] text-indigo-600">{selectedId ? "Study note" : "New note"}</p><label htmlFor="note-title" className="sr-only">Note title</label><input id="note-title" type="text" value={title} onChange={(event) => { setTitle(event.target.value); setStatus(""); }} placeholder="Give your note a title" className="mt-1 w-full min-w-0 border-0 bg-transparent p-0 text-2xl font-bold tracking-tight text-slate-950 outline-none placeholder:text-slate-300 focus:ring-0 sm:text-3xl" />{status && <p role="status" className="mt-2 text-xs font-medium text-emerald-700">✓ {status}</p>}</div><div className="flex w-full items-center gap-2 sm:w-auto"><div role="group" aria-label="Note view" className="flex rounded-xl border border-slate-200 bg-slate-50 p-1"><button type="button" aria-pressed={!preview} onClick={() => setPreview(false)} className={`rounded-lg px-3 py-1.5 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-indigo-600 ${!preview ? "bg-white text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-800"}`}>Edit</button><button type="button" aria-pressed={preview} onClick={() => setPreview(true)} className={`rounded-lg px-3 py-1.5 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-indigo-600 ${preview ? "bg-white text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-800"}`}>Read</button></div><button type="button" onClick={saveNote} disabled={saving} className="ml-auto rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-indigo-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 disabled:cursor-wait disabled:opacity-60">{saving ? "Saving…" : "Save note"}</button></div></div></div>
            <div className="mx-auto max-w-4xl px-5 py-6 sm:px-8 sm:py-8">
              {preview ? sections.length ? <div className="space-y-9">{sections.map((section, idx) => <section key={idx} className="border-b border-slate-100 pb-8 last:border-0"><div className="mb-4 flex items-center gap-3"><span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-indigo-50 text-xs font-bold text-indigo-700">{String(idx + 1).padStart(2, "0")}</span><h2 className="text-lg font-bold tracking-tight text-slate-900">{section.headings || `Section ${idx + 1}`}</h2></div><NoteContent blocks={section.content_blocks} fallback={section.content} filename={`note-section-${idx + 1}`} />{Array.isArray(section.key_terms) && section.key_terms.length > 0 && <div className="mt-5 border-t border-slate-100 pt-4"><p className="mb-2 text-xs font-bold uppercase tracking-[.12em] text-slate-400">Key terms</p><div className="flex flex-wrap gap-2">{section.key_terms.map((term, termIdx) => <span key={`${term}-${termIdx}`} className="rounded-lg border border-indigo-100 bg-indigo-50/60 px-2.5 py-1 text-xs font-medium text-indigo-800">{term}</span>)}</div></div>}</section>)}</div> : <div className="rounded-2xl border border-dashed border-slate-200 py-14 text-center"><p className="font-semibold text-slate-700">This note has no sections yet</p><button type="button" onClick={() => { setSections([emptySection()]); setPreview(false); }} className="mt-3 text-sm font-semibold text-indigo-700 hover:text-indigo-900">Add your first section</button></div> : <div className="space-y-5">{sections.map((section, idx) => <section key={idx} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,.03)] sm:p-5"><div className="mb-4 flex items-center justify-between gap-3"><div className="flex min-w-0 items-center gap-3"><span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-xs font-bold text-slate-600">{String(idx + 1).padStart(2, "0")}</span><label htmlFor={`section-title-${idx}`} className="sr-only">Section {idx + 1} heading</label><input id={`section-title-${idx}`} type="text" value={section.headings || ""} onChange={(event) => updateSection(idx, "headings", event.target.value)} placeholder="Section heading" className="min-w-0 flex-1 rounded-lg border border-transparent px-2 py-1.5 text-base font-semibold outline-none placeholder:text-slate-400 focus:border-indigo-300 focus:bg-indigo-50/30 focus:ring-2 focus:ring-indigo-100" /></div>{sections.length > 1 && <button type="button" onClick={() => setSections((prev) => prev.filter((_, i) => i !== idx))} aria-label={`Remove section ${idx + 1}`} className="rounded-lg px-2.5 py-1.5 text-xs font-semibold text-slate-400 hover:bg-rose-50 hover:text-rose-700 focus-visible:outline-2 focus-visible:outline-rose-500">Remove</button>}</div><label htmlFor={`section-content-${idx}`} className="mb-2 block text-xs font-semibold text-slate-500">Notes content <span className="font-normal">· Markdown and LaTeX supported</span></label><textarea id={`section-content-${idx}`} rows={7} value={section.content || ""} onChange={(event) => updateSection(idx, "content", event.target.value)} placeholder="Capture the main ideas, explanations, examples, and questions…" className="w-full resize-y rounded-xl border border-slate-200 bg-slate-50/60 p-3.5 text-sm leading-6 text-slate-800 outline-none transition placeholder:text-slate-400 focus:border-indigo-300 focus:bg-white focus:ring-2 focus:ring-indigo-100"/><label htmlFor={`section-terms-${idx}`} className="mb-2 mt-4 block text-xs font-semibold text-slate-500">Key terms <span className="font-normal">· Separate with commas</span></label><input id={`section-terms-${idx}`} type="text" value={Array.isArray(section.key_terms) ? section.key_terms.join(", ") : ""} onChange={(event) => updateSection(idx, "key_terms", event.target.value.split(",").map((term) => term.trim()).filter(Boolean))} placeholder="e.g. photosynthesis, chlorophyll" className="w-full rounded-xl border border-slate-200 bg-slate-50/60 px-3.5 py-2.5 text-sm outline-none transition placeholder:text-slate-400 focus:border-indigo-300 focus:bg-white focus:ring-2 focus:ring-indigo-100"/></section>)}<button type="button" onClick={() => setSections((prev) => [...prev, emptySection()])} className="flex w-full items-center justify-center gap-2 rounded-xl border border-dashed border-slate-300 px-4 py-3 text-sm font-semibold text-slate-600 transition hover:border-indigo-300 hover:bg-indigo-50/40 hover:text-indigo-700 focus-visible:outline-2 focus-visible:outline-indigo-600"><span aria-hidden="true" className="text-lg">+</span> Add a section</button></div>}
            </div>
          </>}
        </main>
      </div>
    </div>
  );
}
