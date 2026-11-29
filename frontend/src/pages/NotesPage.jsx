import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";
import api from "../api/apiClient";

const emptySection = () => ({
  headings: "New Section",
  content: "",
  key_terms: [],
  context: "",
});

export default function NotesPage() {
  const [notes, setNotes] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [title, setTitle] = useState("");
  const [sections, setSections] = useState([]);
  const [preview, setPreview] = useState(false);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");

  const loadNotes = async (selectFirst = true) => {
    setLoading(true);
    setError("");
    try {
      const res = await api.get("/notes/");
      const list = res.data ?? [];
      setNotes(list);
      if (selectFirst && list.length > 0 && !selectedId) {
        selectNote(list[0]);
      }
    } catch {
      setError("Failed to load notes.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadNotes(true);
  }, []);

  const selectNote = (note) => {
    setSelectedId(note.id);
    setTitle(note.title || "");
    const rawSections = note.content?.sections;
    setSections(Array.isArray(rawSections) ? rawSections : [emptySection()]);
    setStatus("");
    setError("");
  };

  const createNewNote = () => {
    setSelectedId(null);
    setTitle("Untitled Study Note");
    setSections([emptySection()]);
    setPreview(false);
    setStatus("");
  };

  const updateSection = (idx, field, value) => {
    setSections((prev) =>
      prev.map((sec, i) => (i === idx ? { ...sec, [field]: value } : sec))
    );
  };

  const addSection = () => {
    setSections((prev) => [...prev, emptySection()]);
  };

  const removeSection = (idx) => {
    setSections((prev) => prev.filter((_, i) => i !== idx));
  };

  const saveNote = async () => {
    if (!title.trim()) {
      setError("Title is required.");
      return;
    }
    setSaving(true);
    setError("");
    setStatus("");
    const payload = {
      title: title.trim(),
      content: { title: title.trim(), sections },
    };
    try {
      if (selectedId) {
        const res = await api.patch(`/notes/${selectedId}/`, payload);
        setNotes((prev) => prev.map((n) => (n.id === selectedId ? res.data : n)));
      } else {
        const res = await api.post("/notes/", payload);
        setNotes((prev) => [res.data, ...prev]);
        setSelectedId(res.data.id);
      }
      setStatus("Saved");
    } catch {
      setError("Failed to save note.");
    } finally {
      setSaving(false);
    }
  };

  const deleteNote = async (id) => {
    try {
      await api.delete(`/notes/${id}/`);
      const remaining = notes.filter((n) => n.id !== id);
      setNotes(remaining);
      if (selectedId === id) {
        if (remaining.length > 0) selectNote(remaining[0]);
        else createNewNote();
      }
    } catch {
      setError("Failed to delete note.");
    }
  };

  return (
    <div className="flex min-h-screen flex-col bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-3">
            <Link to="/" className="text-sm font-medium text-slate-500 hover:text-slate-900">
              ← Home
            </Link>
            <span className="text-slate-300">/</span>
            <h1 className="text-lg font-semibold text-slate-900">Study Notes</h1>
          </div>
          <nav className="flex items-center gap-3 text-sm">
            <Link to="/chat" className="rounded-lg bg-indigo-600 px-3.5 py-1.5 font-medium text-white hover:bg-indigo-700">
              Generate in Chat
            </Link>
            <Link to="/quizzes" className="rounded-lg border border-slate-200 bg-white px-3.5 py-1.5 font-medium text-slate-700 hover:bg-slate-50">
              Quizzes
            </Link>
          </nav>
        </div>
      </header>

      <div className="mx-auto flex w-full max-w-7xl flex-1 gap-6 px-6 py-6">
        {/* Sidebar */}
        <aside className="w-64 shrink-0 space-y-3">
          <button
            type="button"
            onClick={createNewNote}
            className="w-full rounded-xl bg-slate-900 px-4 py-2.5 text-sm font-medium text-white hover:bg-slate-800"
          >
            + New Note
          </button>

          {loading ? (
            <p className="text-xs text-slate-500">Loading notes...</p>
          ) : notes.length === 0 ? (
            <p className="text-xs text-slate-500">No saved notes yet.</p>
          ) : (
            <ul className="space-y-1.5">
              {notes.map((note) => (
                <li
                  key={note.id}
                  className={`group flex items-center justify-between rounded-xl px-3 py-2 text-sm transition ${
                    selectedId === note.id
                      ? "bg-indigo-50 font-medium text-indigo-900"
                      : "text-slate-700 hover:bg-white"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => selectNote(note)}
                    className="flex-1 truncate text-left"
                  >
                    {note.title}
                  </button>
                  <button
                    type="button"
                    onClick={() => deleteNote(note.id)}
                    className="ml-2 text-xs text-slate-400 opacity-0 hover:text-red-600 group-hover:opacity-100"
                    title="Delete note"
                  >
                    ×
                  </button>
                </li>
              ))}
            </ul>
          )}
        </aside>

        {/* Editor / Preview */}
        <main className="flex-1 rounded-2xl border border-slate-200 bg-white p-6">
          {error && (
            <div className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-sm text-red-700">
              {error}
            </div>
          )}

          <div className="mb-6 flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Note title..."
              className="flex-1 text-xl font-semibold text-slate-900 outline-none placeholder:text-slate-400"
            />
            <div className="flex items-center gap-2">
              {status && <span className="text-xs font-medium text-emerald-600">{status}</span>}
              <button
                type="button"
                onClick={() => setPreview((p) => !p)}
                className="rounded-lg border border-slate-200 px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                {preview ? "Edit" : "Preview"}
              </button>
              <button
                type="button"
                onClick={saveNote}
                disabled={saving}
                className="rounded-lg bg-indigo-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
              >
                {saving ? "Saving..." : "Save"}
              </button>
            </div>
          </div>

          {preview ? (
            <div className="space-y-6">
              {sections.map((sec, idx) => (
                <section key={idx} className="space-y-2 border-b border-slate-100 pb-5 last:border-0">
                  <h2 className="text-lg font-semibold text-slate-900">{sec.headings}</h2>
                  <div className="prose prose-slate max-w-none text-sm leading-7 text-slate-700">
                    <ReactMarkdown remarkPlugins={[remarkGfm, remarkMath]} rehypePlugins={[rehypeKatex]}>
                      {sec.content || ""}
                    </ReactMarkdown>
                  </div>
                  {sec.key_terms?.length > 0 && (
                    <div className="flex flex-wrap gap-2 pt-2">
                      {sec.key_terms.map((term, tIdx) => (
                        <span key={tIdx} className="rounded-full bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700">
                          {term}
                        </span>
                      ))}
                    </div>
                  )}
                </section>
              ))}
            </div>
          ) : (
            <div className="space-y-6">
              {sections.map((sec, idx) => (
                <div key={idx} className="rounded-xl border border-slate-200 bg-slate-50/50 p-4 space-y-3">
                  <div className="flex items-center justify-between gap-3">
                    <input
                      type="text"
                      value={sec.headings || ""}
                      onChange={(e) => updateSection(idx, "headings", e.target.value)}
                      placeholder="Section heading"
                      className="flex-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm font-semibold text-slate-900 outline-none focus:border-indigo-400"
                    />
                    {sections.length > 1 && (
                      <button
                        type="button"
                        onClick={() => removeSection(idx)}
                        className="text-xs font-medium text-slate-400 hover:text-red-600"
                      >
                        Remove
                      </button>
                    )}
                  </div>
                  <textarea
                    rows={5}
                    value={sec.content || ""}
                    onChange={(e) => updateSection(idx, "content", e.target.value)}
                    placeholder="Section content (Markdown & LaTeX supported)..."
                    className="w-full rounded-lg border border-slate-200 bg-white p-3 text-sm text-slate-800 outline-none focus:border-indigo-400"
                  />
                  <input
                    type="text"
                    value={Array.isArray(sec.key_terms) ? sec.key_terms.join(", ") : ""}
                    onChange={(e) =>
                      updateSection(
                        idx,
                        "key_terms",
                        e.target.value.split(",").map((s) => s.trim()).filter(Boolean)
                      )
                    }
                    placeholder="Key terms (comma-separated)"
                    className="w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-700 outline-none focus:border-indigo-400"
                  />
                </div>
              ))}
              <button
                type="button"
                onClick={addSection}
                className="rounded-lg border border-dashed border-slate-300 px-4 py-2 text-sm font-medium text-slate-600 hover:border-indigo-400 hover:text-indigo-700"
              >
                + Add Section
              </button>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
