export const DEFAULT_MODEL_CATALOG = [
  { provider: "google-genai", label: "Google Gemini", configured: true, models: ["gemini-3.1-flash-lite", "gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.6-flash"].map((id) => ({ id, name: id })) },
  { provider: "google-groq", label: "Groq", configured: true, models: ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"].map((id) => ({ id, name: id })) },
  { provider: "openrouter", label: "OpenRouter", configured: true, models: [{ id: "deepseek/deepseek-r1", name: "DeepSeek R1" }, { id: "openrouter/auto", name: "OpenRouter Auto" }] },
  { provider: "nvidia", label: "NVIDIA NIM", configured: true, models: [{ id: "google/gemma-3-4b-it", name: "Gemma 3 4B" }, { id: "nvidia/nemotron-3.5-lightning-30b-a3b", name: "Nemotron 3.5 Lightning 30B" }] },
  { provider: "modelscope", label: "ModelScope", configured: true, models: [{ id: "Qwen/Qwen3.5-27B", name: "Qwen 3.5 27B" }, { id: "deepseek-ai/DeepSeek-V4.1-Flash", name: "DeepSeek V4.1 Flash" }] },
  { provider: "ollama", label: "Ollama (local)", configured: true, models: [{ id: "qwen3:4b", name: "qwen3:4b" }] },
];

export function mergeModelCatalog(liveProviders = []) {
  const merged = DEFAULT_MODEL_CATALOG.map((defaults) => {
    const live = liveProviders.find((item) => item.provider === defaults.provider);
    const liveModels = live?.models ?? [];
    return live
      ? { ...defaults, ...live, models: liveModels }
      : defaults;
  });
  for (const live of liveProviders) {
    if (!DEFAULT_MODEL_CATALOG.some((item) => item.provider === live.provider)) {
      merged.push(live);
    }
  }
  return merged;
}
