import { useEffect, useRef, useState } from "react";
import api from "../api/apiClient";
import { mergeModelCatalog } from "../api/modelCatalog";

const inputClass =
  "w-full border border-gray-300 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-blue-500";
const supportedExtensions = [".pdf", ".txt", ".docx", ".md", ".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"];

const getApiErrorMessage = (err, fallback) => {
  const data = err.response?.data;
  if (typeof data?.detail === "string") return data.detail;

  const messages = Object.values(data ?? {}).flatMap((value) =>
    Array.isArray(value) ? value : [value]
  );
  const message = messages.find((value) => typeof value === "string");
  return message || fallback;
};

const formatCreatedAt = (value) => {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "" : date.toLocaleDateString();
};

export default function GenerateCards({ deckId, onSaved }) {
  const [prompt, setPrompt] = useState("");
  const [count, setCount] = useState(10);
  const [generated, setGenerated] = useState([]); // [{ front, back, selected }]
  const [generating, setGenerating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [documents, setDocuments] = useState([]);
  const [documentsLoading, setDocumentsLoading] = useState(true);
  const [documentsError, setDocumentsError] = useState("");
  const [selectedFile, setSelectedFile] = useState(null);
  const fileInputRef = useRef(null);
  const [uploading, setUploading] = useState(false);
  const [replacingDocumentId, setReplacingDocumentId] = useState(null);
  const [deletingDocumentId, setDeletingDocumentId] = useState(null);
  const [useDocuments, setUseDocuments] = useState(false);
  const [catalog, setCatalog] = useState([]);
  const [catalogLoading, setCatalogLoading] = useState(true);
  const [catalogError, setCatalogError] = useState("");
  const [provider, setProvider] = useState("");
  const [model, setModel] = useState("");

  const availableProviders = catalog.filter(
    (item) => item.configured && item.models?.length
  );
  const selectedProvider = availableProviders.find(
    (item) => item.provider === provider
  );
  const availableModels = selectedProvider?.models ?? [];

  useEffect(() => {
    let active = true;

    const loadCatalog = async () => {
      setCatalogLoading(true);
      setCatalogError("");
      try {
        const response = await api.get("/model-catalog/");
        if (!active) return;
        const providers = mergeModelCatalog(response.data?.providers ?? []);
        setCatalog(providers);
        const first = providers.find((item) => item.configured && item.models?.length);
        if (first) {
          setProvider(first.provider);
          setModel(first.models[0].id);
        } else {
          setCatalogError(
            "No AI models are available. Configure a supported provider API key."
          );
        }
      } catch {
        if (active) {
          const providers = mergeModelCatalog();
          setCatalog(providers);
          setProvider(providers[0].provider);
          setModel(providers[0].models[0].id);
          setCatalogError("Live model list unavailable; showing built-in provider choices.");
        }
      } finally {
        if (active) setCatalogLoading(false);
      }
    };

    loadCatalog();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;

    const loadDocuments = async () => {
      setDocumentsLoading(true);
      setDocumentsError("");
      try {
        const res = await api.get("/documents/");
        if (active) setDocuments(Array.isArray(res.data) ? res.data : []);
      } catch (err) {
        if (active) {
          setDocumentsError(
            getApiErrorMessage(err, "Couldn't load your source documents. Please try again.")
          );
        }
      } finally {
        if (active) setDocumentsLoading(false);
      }
    };

    loadDocuments();
    return () => {
      active = false;
    };
  }, []);

  const selectedCount = generated.filter((c) => c.selected).length;

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!selectedFile) return;

    const extension = selectedFile.name.slice(selectedFile.name.lastIndexOf(".")).toLowerCase();
    if (!supportedExtensions.includes(extension)) {
      setDocumentsError("Choose a PDF, TXT, DOCX, MD, PNG, JPG, WEBP, or TIFF file.");
      return;
    }

    setDocumentsError("");
    setUploading(true);
    try {
      const formData = new FormData();
      formData.append("file", selectedFile);
      const res = await api.post("/documents/", formData);

      setSelectedFile(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
      if (res.data?.id != null) {
        setDocuments((current) => [res.data, ...current]);
      }

      try {
        const refreshed = await api.get("/documents/");
        setDocuments(Array.isArray(refreshed.data) ? refreshed.data : []);
      } catch (refreshError) {
        const message = getApiErrorMessage(refreshError, "Please reload the page to refresh it.");
        setDocumentsError(
          `Your file was uploaded, but the document list couldn't be refreshed. ${message}`
        );
      }
    } catch (err) {
      setDocumentsError(
        getApiErrorMessage(err, "Couldn't upload that file. Please try again.")
      );
    } finally {
      setUploading(false);
    }
  };

  const handleDeleteDocument = async (documentId) => {
    setDocumentsError("");
    setDeletingDocumentId(documentId);
    try {
      await api.delete(`/documents/${documentId}/`);
      const remaining = documents.filter((document) => document.id !== documentId);
      setDocuments(remaining);
      if (remaining.length === 0) setUseDocuments(false);
    } catch (err) {
      setDocumentsError(
        getApiErrorMessage(err, "Couldn't remove that document. Please try again.")
      );
    } finally {
      setDeletingDocumentId(null);
    }
  };

  const handleReplaceDocument = async (documentId, file) => {
    if (!file) return;
    const extension = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
    if (!supportedExtensions.includes(extension)) {
      setDocumentsError("Choose a PDF, TXT, DOCX, MD, PNG, JPG, WEBP, or TIFF file.");
      return;
    }

    setDocumentsError("");
    setReplacingDocumentId(documentId);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const res = await api.patch(`/documents/${documentId}/`, formData);
      setDocuments((current) =>
        current.map((document) =>
          document.id === documentId ? res.data : document
        )
      );
    } catch (err) {
      setDocumentsError(
        getApiErrorMessage(err, "Couldn't replace that document. Please try again.")
      );
    } finally {
      setReplacingDocumentId(null);
    }
  };

  const handleGenerate = async (e) => {
    e.preventDefault();
    setError("");
    setGenerating(true);
    try {
      const res = await api.post(
        `/decks/${deckId}/generate/`,
        {
          prompt,
          count: Number(count),
          use_documents: useDocuments,
          provider,
          model,
        },
        { timeout: 60000 } // give the AI up to 60 seconds
      );
      const cards = res.data.cards.map((c) => ({ ...c, selected: true }));
      setGenerated(cards);
      if (cards.length === 0) {
        setError("The AI didn't return any usable cards. Try rewording your prompt.");
      }
    } catch (err) {
      const status = err.response?.status;
      const data = err.response?.data;
      if (status === 429) {
        setError("You've reached the hourly limit for AI generation. Please try again later.");
      } else if (status === 400) {
        setError(
          data?.prompt?.join(" ") || data?.count?.join(" ") || "Please check your prompt."
        );
      } else {
        setError(data?.detail || "Couldn't generate cards right now. Please try again.");
      }
    } finally {
      setGenerating(false);
    }
  };

  const toggle = (index) => {
    setGenerated(
      generated.map((c, i) => (i === index ? { ...c, selected: !c.selected } : c))
    );
  };

  const setAll = (value) => {
    setGenerated(generated.map((c) => ({ ...c, selected: value })));
  };

  const handleSave = async () => {
    const toSave = generated.filter((c) => c.selected);
    if (toSave.length === 0) return;

    setError("");
    setSaving(true);

    const saved = [];
    const failed = [];
    for (const card of toSave) {
      try {
        const res = await api.post("/cards/", {
          deck: Number(deckId),
          front: card.front,
          back: card.back,
        });
        saved.push(res.data);
      } catch {
        failed.push(card);
      }
    }

    if (saved.length > 0) onSaved(saved); // tell the deck page about the new cards

    // keep the cards you didn't pick, plus any that failed to save
    const remaining = generated.filter((c) => !c.selected).concat(failed);
    setGenerated(remaining);

    if (failed.length > 0) {
      setError(
        `${failed.length} card(s) couldn't be saved. They're still in the list, so you can try again.`
      );
    } else if (remaining.length === 0) {
      setPrompt("");
    }
    setSaving(false);
  };

  return (
    <div className="bg-white p-6 rounded-xl shadow-md space-y-3 my-8">
      <h2 className="text-lg font-semibold text-gray-900">Generate cards with AI</h2>

      <section className="space-y-3 rounded-lg border border-gray-200 p-4">
        <div>
          <h3 className="font-medium text-gray-900">Your source documents</h3>
          <p className="mt-1 text-sm text-gray-600">
            Upload files to use as reference material when generating cards. Supported formats:
            PDF, TXT, DOCX, and MD.
          </p>
        </div>

        <form onSubmit={handleUpload} className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.txt,.docx,.md,.png,.jpg,.jpeg,.webp,.tif,.tiff"
            onChange={(e) => {
              setSelectedFile(e.target.files?.[0] ?? null);
              setDocumentsError("");
            }}
            disabled={documentsLoading || uploading || deletingDocumentId !== null}
            className="min-w-0 flex-1 text-sm text-gray-700 file:mr-3 file:rounded-lg file:border-0 file:bg-gray-100 file:px-3 file:py-2 file:text-sm file:font-medium file:text-gray-700 hover:file:bg-gray-200 disabled:opacity-50"
          />
          <button
            type="submit"
            disabled={documentsLoading || uploading || deletingDocumentId !== null || !selectedFile}
            className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {uploading ? "Uploading..." : "Upload file"}
          </button>
        </form>

        {documentsLoading ? (
          <p className="text-sm text-gray-600">Loading your documents...</p>
        ) : documents.length === 0 ? (
          <p className="text-sm text-gray-500">You haven't uploaded any source documents yet.</p>
        ) : (
          <ul className="divide-y divide-gray-100 rounded-lg border border-gray-100">
            {documents.map((document) => (
              <li
                key={document.id}
                className="relative flex items-center justify-between gap-3 px-3 py-2 pr-10"
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-gray-900">{document.name}</p>
                  {formatCreatedAt(document.created_at) && (
                    <p className="text-xs text-gray-500">
                      Uploaded {formatCreatedAt(document.created_at)}
                    </p>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => handleDeleteDocument(document.id)}
                  disabled={uploading || replacingDocumentId !== null || deletingDocumentId !== null}
                  aria-label={`Delete ${document.name}`}
                  title="Delete file"
                  className="absolute right-2 top-2 grid h-6 w-6 place-items-center rounded-full text-lg leading-none text-slate-500 hover:bg-rose-100 hover:text-rose-700 focus-visible:outline-2 focus-visible:outline-rose-600 disabled:opacity-50"
                >
                  {deletingDocumentId === document.id ? "…" : "×"}
                </button>
                <label className="shrink-0 cursor-pointer text-sm text-blue-600 hover:underline">
                  {replacingDocumentId === document.id ? "Replacing..." : "Replace"}
                  <input
                    type="file"
                    accept=".pdf,.txt,.docx,.md,.png,.jpg,.jpeg,.webp,.tif,.tiff"
                    className="hidden"
                    disabled={uploading || replacingDocumentId !== null || deletingDocumentId !== null}
                    onChange={(event) => {
                      handleReplaceDocument(document.id, event.target.files?.[0]);
                      event.target.value = "";
                    }}
                  />
                </label>
              </li>
            ))}
          </ul>
        )}

        <label className="flex items-start gap-2 text-sm text-gray-700">
          <input
            type="checkbox"
            checked={useDocuments}
            onChange={(e) => setUseDocuments(e.target.checked)}
            disabled={documentsLoading || documents.length === 0 || generating}
            className="mt-0.5"
          />
          <span>
            Use my source documents for this generation
            {documents.length === 0 && !documentsLoading && (
              <span className="block text-xs text-gray-500">
                Upload at least one document to enable this option.
              </span>
            )}
          </span>
        </label>

        {documentsError && (
          <p role="alert" className="rounded bg-red-50 p-2 text-sm text-red-600">
            {documentsError}
          </p>
        )}
      </section>

      <form onSubmit={handleGenerate} className="space-y-3">
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="text-sm font-medium text-gray-700">
            Provider
            <select
              value={provider}
              onChange={(event) => {
                const next = availableProviders.find(
                  (item) => item.provider === event.target.value
                );
                setProvider(next?.provider ?? "");
                setModel(next?.models?.[0]?.id ?? "");
              }}
              disabled={catalogLoading || !availableProviders.length || generating}
              className={`${inputClass} mt-1 disabled:bg-gray-100`}
            >
              {availableProviders.map((item) => (
                <option key={item.provider} value={item.provider}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm font-medium text-gray-700">
            Model
            <select
              value={model}
              onChange={(event) => setModel(event.target.value)}
              disabled={catalogLoading || !availableModels.length || generating}
              className={`${inputClass} mt-1 disabled:bg-gray-100`}
            >
              {availableModels.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </label>
        </div>
        {catalogLoading && (
          <p className="text-sm text-gray-500">Loading available AI models...</p>
        )}
        {catalogError && (
          <p role="alert" className="rounded bg-amber-50 p-2 text-sm text-amber-800">
            {catalogError}
          </p>
        )}
        {selectedProvider?.error && (
          <p role="alert" className="rounded bg-amber-50 p-2 text-sm text-amber-800">
            {selectedProvider.error}
          </p>
        )}
        <textarea
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          placeholder="Describe a topic, e.g. 'Photosynthesis basics for high school biology'"
          maxLength={500}
          rows={2}
          required
          className={inputClass}
        />

        <div className="flex items-center gap-3">
          <label className="text-sm text-gray-700" htmlFor="count">
            Cards:
          </label>
          <select
            id="count"
            value={count}
            onChange={(e) => setCount(e.target.value)}
            className="border border-gray-300 rounded-lg px-2 py-1"
          >
            {[5, 10, 15, 20].map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>

          <button
            type="submit"
            disabled={generating || saving || catalogLoading || !provider || !model || !prompt.trim()}
            className="bg-blue-600 text-white font-medium px-4 py-2 rounded-lg hover:bg-blue-700 disabled:opacity-50"
          >
            {generating ? "Generating..." : "Generate"}
          </button>
        </div>
      </form>

      {error && (
        <p className="text-sm text-red-600 bg-red-50 p-2 rounded">{error}</p>
      )}

      {generating && (
        <p className="text-sm text-gray-600">This can take a few seconds...</p>
      )}

      {generated.length > 0 && (
        <div className="space-y-3 pt-2">
          <p className="text-xs text-gray-500">
            AI-generated cards can contain mistakes. Review them before saving.
          </p>

          <div className="flex gap-4 text-sm">
            <button
              type="button"
              onClick={() => setAll(true)}
              className="text-blue-600 hover:underline"
            >
              Select all
            </button>
            <button
              type="button"
              onClick={() => setAll(false)}
              className="text-blue-600 hover:underline"
            >
              Select none
            </button>
          </div>

          <ul className="space-y-2">
            {generated.map((card, index) => (
              <li key={index} className="border border-gray-200 rounded-lg p-3">
                <label className="flex gap-3 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={card.selected}
                    onChange={() => toggle(index)}
                    className="mt-1"
                  />
                  <span>
                    <span className="block font-medium text-gray-900 whitespace-pre-wrap">
                      {card.front}
                    </span>
                    <span className="block text-gray-600 whitespace-pre-wrap">
                      {card.back}
                    </span>
                  </span>
                </label>
              </li>
            ))}
          </ul>

          <div className="flex gap-2">
            <button
              type="button"
              onClick={handleSave}
              disabled={saving || selectedCount === 0}
              className="bg-blue-600 text-white font-medium px-4 py-2 rounded-lg hover:bg-blue-700 disabled:opacity-50"
            >
              {saving ? "Saving..." : `Save selected (${selectedCount})`}
            </button>
            <button
              type="button"
              onClick={() => setGenerated([])}
              disabled={saving}
              className="bg-gray-200 text-gray-800 px-4 py-2 rounded-lg hover:bg-gray-300 disabled:opacity-50"
            >
              Discard
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
