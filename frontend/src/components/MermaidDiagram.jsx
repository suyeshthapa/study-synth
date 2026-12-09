import { useEffect, useId, useState } from "react";

let mermaidPromise;
let renderSequence = 0;

function loadMermaid() {
  if (!mermaidPromise) {
    mermaidPromise = import("mermaid").then(({ default: mermaid }) => {
      mermaid.initialize({
        startOnLoad: false,
        securityLevel: "strict",
        theme: "neutral",
        fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif",
      });
      return mermaid;
    });
  }
  return mermaidPromise;
}

function normalizeSource(value) {
  const source = String(value ?? "").trim();
  const fenced = source.match(/^```(?:mermaid)?\s*([\s\S]*?)\s*```$/i);
  return (fenced?.[1] ?? source).trim();
}

function getSvgDimensions(svgElement) {
  const viewBox = svgElement.getAttribute("viewBox")
    ?.trim()
    .split(/[\s,]+/)
    .map(Number);
  const widthAttribute = Number.parseFloat(svgElement.getAttribute("width"));
  const heightAttribute = Number.parseFloat(svgElement.getAttribute("height"));
  const width = Number.isFinite(viewBox?.[2]) && viewBox[2] > 0
    ? viewBox[2]
    : Number.isFinite(widthAttribute) && widthAttribute > 0 ? widthAttribute : 1200;
  const height = Number.isFinite(viewBox?.[3]) && viewBox[3] > 0
    ? viewBox[3]
    : Number.isFinite(heightAttribute) && heightAttribute > 0 ? heightAttribute : 800;
  return { width, height };
}

function prepareSvg(svgMarkup) {
  const document = new DOMParser().parseFromString(svgMarkup, "image/svg+xml");
  const svgElement = document.documentElement;
  if (svgElement.localName !== "svg" || document.querySelector("parsererror")) {
    throw new Error("The rendered diagram could not be prepared for download.");
  }

  const { width, height } = getSvgDimensions(svgElement);
  svgElement.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  svgElement.setAttribute("width", String(Math.ceil(width)));
  svgElement.setAttribute("height", String(Math.ceil(height)));
  if (!svgElement.hasAttribute("viewBox")) {
    svgElement.setAttribute("viewBox", `0 0 ${width} ${height}`);
  }

  return {
    markup: new XMLSerializer().serializeToString(svgElement),
    width,
    height,
  };
}

function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function safeFilename(value) {
  const name = String(value || "diagram").trim().replace(/[^a-z0-9_-]+/gi, "-").replace(/^-+|-+$/g, "");
  return name || "diagram";
}

export default function MermaidDiagram({ source, filename = "diagram" }) {
  const generatedId = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const [renderState, setRenderState] = useState(null);
  const [exportIssue, setExportIssue] = useState(null);
  const [isExporting, setIsExporting] = useState(false);
  const diagramSource = normalizeSource(source);
  const downloadName = safeFilename(filename);
  const isCurrentRender = renderState?.source === diagramSource;
  const svg = isCurrentRender ? renderState.svg : "";
  const renderError = isCurrentRender ? renderState.error : "";
  const exportError = exportIssue?.source === diagramSource ? exportIssue.message : "";
  const isRendering = !isCurrentRender;

  useEffect(() => {
    let cancelled = false;

    const render = async () => {
      try {
        await Promise.resolve();
        if (!diagramSource) throw new Error("This diagram is empty.");
        const mermaid = await loadMermaid();
        const renderId = `mermaid-${generatedId}-${++renderSequence}`;
        const result = await mermaid.render(renderId, diagramSource);
        if (!cancelled) setRenderState({ source: diagramSource, svg: result.svg, error: "" });
      } catch (error) {
        if (!cancelled) {
          setRenderState({
            source: diagramSource,
            svg: "",
            error: error instanceof Error ? error.message : "Mermaid could not render this diagram.",
          });
        }
      }
    };

    render();
    return () => {
      cancelled = true;
    };
  }, [diagramSource, generatedId]);

  const handleDownloadSvg = () => {
    try {
      const { markup } = prepareSvg(svg);
      downloadBlob(new Blob([markup], { type: "image/svg+xml;charset=utf-8" }), `${downloadName}.svg`);
      setExportIssue(null);
    } catch (error) {
      setExportIssue({
        source: diagramSource,
        message: error instanceof Error ? error.message : "The SVG download failed.",
      });
    }
  };

  const handleDownloadPng = async () => {
    setIsExporting(true);
    setExportIssue(null);
    let imageUrl = "";
    try {
      const { markup, width, height } = prepareSvg(svg);
      const scale = Math.min(2, 4096 / width, 4096 / height, Math.sqrt(16_000_000 / (width * height)));
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.floor(width * scale));
      canvas.height = Math.max(1, Math.floor(height * scale));
      const context = canvas.getContext("2d");
      if (!context) throw new Error("Your browser could not create an image canvas.");

      const svgBlob = new Blob([markup], { type: "image/svg+xml;charset=utf-8" });
      imageUrl = URL.createObjectURL(svgBlob);
      const image = new Image();
      await new Promise((resolve, reject) => {
        image.onload = resolve;
        image.onerror = () => reject(new Error("The diagram could not be converted to PNG."));
        image.src = imageUrl;
      });

      context.fillStyle = "#ffffff";
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.drawImage(image, 0, 0, canvas.width, canvas.height);
      const pngBlob = await new Promise((resolve, reject) => {
        canvas.toBlob((blob) => {
          if (blob) resolve(blob);
          else reject(new Error("Your browser could not create the PNG file."));
        }, "image/png");
      });
      downloadBlob(pngBlob, `${downloadName}.png`);
    } catch (error) {
      setExportIssue({
        source: diagramSource,
        message: error instanceof Error ? error.message : "The PNG download failed.",
      });
    } finally {
      if (imageUrl) URL.revokeObjectURL(imageUrl);
      setIsExporting(false);
    }
  };

  return (
    <section className="my-4 overflow-hidden rounded-xl border border-slate-200 bg-white">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 bg-slate-50 px-3 py-2">
        <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">Mermaid diagram</span>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleDownloadSvg}
            disabled={!svg || isRendering || isExporting}
            className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-40"
          >
            Download SVG
          </button>
          <button
            type="button"
            onClick={handleDownloadPng}
            disabled={!svg || isRendering || isExporting}
            className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-40"
          >
            {isExporting ? "Exporting…" : "Download PNG"}
          </button>
        </div>
      </div>

      {isRendering ? (
        <p className="px-4 py-8 text-center text-sm text-slate-500">Rendering diagram…</p>
      ) : renderError ? (
        <div role="alert" className="px-4 py-5 text-sm text-rose-700">
          <p className="font-semibold">Could not render this Mermaid diagram.</p>
          <p className="mt-1 break-words">{renderError}</p>
        </div>
      ) : (
        <div className="max-h-[34rem] overflow-auto p-4" aria-label="Rendered Mermaid diagram">
          <div className="mx-auto min-w-max [&_svg]:h-auto [&_svg]:max-w-none" dangerouslySetInnerHTML={{ __html: svg }} />
        </div>
      )}

      {exportError && <p role="alert" className="border-t border-rose-100 bg-rose-50 px-3 py-2 text-xs text-rose-700">{exportError}</p>}
    </section>
  );
}
