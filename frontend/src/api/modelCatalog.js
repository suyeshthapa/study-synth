export const DEFAULT_MODEL_CATALOG = [
  { provider: "google-genai", label: "Google Gemini", configured: true, models: ["gemini-3.1-flash-lite", "gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.6-flash"].map((id) => ({ id, name: id })) },
  { provider: "google-groq", label: "Groq", configured: true, models: ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"].map((id) => ({ id, name: id })) },
  { provider: "openrouter", label: "OpenRouter", configured: true, models: [{ id: "deepseek/deepseek-r1:free", name: "DeepSeek R1 (free)" }, { id: "qwen/qwen3-235b-a22b:free", name: "Qwen3 235B A22B (free)" }] },
];

export function mergeModelCatalog(liveProviders = []) {
  return DEFAULT_MODEL_CATALOG.map((defaults) => {
    const live = liveProviders.find((item) => item.provider === defaults.provider);
    const liveModels = defaults.provider === "openrouter"
      ? (live?.models ?? []).filter((model) => /^(deepseek|qwen)\//i.test(model.id))
      : (live?.models ?? []);
    return liveModels.length
      ? { ...defaults, ...live, models: liveModels }
      : defaults;
  });
}
