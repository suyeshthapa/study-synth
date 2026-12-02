export const DEFAULT_MODEL_CATALOG = [
  { provider: "google-groq", label: "Groq", configured: true, models: ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"].map((id) => ({ id, name: id })) },
  { provider: "google-genai", label: "Google Gemini", configured: true, models: ["gemini-3.1-flash-lite", "gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.6-flash"].map((id) => ({ id, name: id })) },
  { provider: "cohere", label: "Cohere", configured: true, models: ["command-a-03-2025", "command-a-plus-05-2026"].map((id) => ({ id, name: id })) },
  { provider: "mistral", label: "Mistral", configured: true, models: ["mistral-large-latest", "mistral-small-latest", "ministral-8b-latest"].map((id) => ({ id, name: id })) },
  { provider: "openrouter", label: "OpenRouter", configured: true, models: [{ id: "openai/gpt-oss-120b:free", name: "OpenAI GPT OSS 120B (free)" }] },
];

export function mergeModelCatalog(liveProviders = []) {
  return DEFAULT_MODEL_CATALOG.map((defaults) => {
    const live = liveProviders.find((item) => item.provider === defaults.provider);
    return live?.models?.length
      ? { ...defaults, ...live, models: live.models }
      : defaults;
  });
}
