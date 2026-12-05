"use client";

import { useEffect, useState } from "react";
import { api, ApiError, type GenerationStatus, type Mode } from "@/lib/api";
import { ModeToggle } from "./Upload";

const IMAGE = /\.(png|jpe?g)$/i;
const stem = (name: string) => name.replace(/\.[^.]+$/, "").replace(/\.(png|jpe?g)$/i, "");

interface Selection {
  level1?: File;
  level2?: File;
  billIds: string[];
  questions: number;
  images: Map<string, File>;
}

async function inspect(files: File[]): Promise<Selection> {
  const find = (name: string) => files.find((f) => f.name.toLowerCase() === name);
  const level1 = find("level1.csv");
  const level2 = find("level2.csv");
  const lines = async (f?: File) => (f ? (await f.text()).split(/\r?\n/).slice(1).filter((l) => l.trim()) : []);
  const billIds = (await lines(level1)).map((l) => l.split(",")[0].replace(/"/g, "").trim());
  const images = new Map<string, File>();
  for (const f of files.filter((f) => IMAGE.test(f.name))) if (!images.has(stem(f.name))) images.set(stem(f.name), f);
  return { level1, level2, billIds, questions: (await lines(level2)).length, images };
}

function Bar({ value, total }: { value: number; total: number }) {
  return (
    <div className="h-2 overflow-hidden rounded-full bg-slate-100">
      <div className="h-full bg-emerald-500 transition-all" style={{ width: `${total ? (value / total) * 100 : 0}%` }} />
    </div>
  );
}

export default function GeneratePanel({ defaultMode, onClose }: { defaultMode: Mode; onClose: () => void }) {
  const [selection, setSelection] = useState<Selection | null>(null);
  const [mode, setMode] = useState<Mode>(defaultMode);
  const [reading, setReading] = useState<{ done: number; total: number; current: string } | null>(null);
  const [readErrors, setReadErrors] = useState<string[]>([]);
  const [status, setStatus] = useState<GenerationStatus>({ state: "idle" });
  const [error, setError] = useState<string | null>(null);
  const running = reading !== null || status.state === "running";

  useEffect(() => {
    api.generationStatus().then(setStatus).catch(() => setStatus({ state: "idle" }));
  }, []);

  useEffect(() => {
    if (status.state !== "running") return;
    const timer = setInterval(() => {
      api.generationStatus().then(setStatus).catch(() => undefined);
    }, 1500);
    return () => clearInterval(timer);
  }, [status.state]);

  async function generate() {
    if (!selection?.level1 || !selection.level2) return;
    setError(null);
    setReadErrors([]);
    const bills: Record<string, string> = {};
    const errors: string[] = [];
    const targets = selection.billIds.filter((id) => selection.images.has(id));
    try {
      for (const [i, id] of targets.entries()) {
        setReading({ done: i, total: targets.length, current: id });
        try {
          bills[id] = (await api.upload(selection.images.get(id)!, mode)).bill_id;
        } catch (e) {
          errors.push(`${id}: ${e instanceof ApiError ? e.message : "could not be read"}`);
        }
      }
      setReading(null);
      setReadErrors(errors);
      setStatus(await api.generate(await selection.level1.text(), await selection.level2.text(), bills));
    } catch (e) {
      setReading(null);
      setError(e instanceof ApiError ? e.message : "The generation could not be started.");
    }
  }

  const missing = selection ? selection.billIds.filter((id) => !selection.images.has(id)) : [];

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/30" onClick={() => !running && onClose()}>
      <aside className="flex h-full w-full max-w-lg flex-col bg-white shadow-xl" onClick={(e) => e.stopPropagation()}>
        <header className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <h2 className="font-semibold text-slate-900">Generate level1.csv and level2.csv</h2>
          <button type="button" onClick={onClose} className="text-slate-400 hover:text-slate-700" aria-label="Close">
            ✕
          </button>
        </header>
        <div className="flex-1 space-y-5 overflow-y-auto px-5 py-5 text-sm">
          <p className="text-slate-600">
            Choose the folder that holds the bill images and the <code>level1.csv</code> / <code>level2.csv</code> templates, for
            example <code>challenge_detail/test</code>. Each bill is read like a normal upload, then every template question is
            answered.
          </p>

          <label
            className={`flex cursor-pointer items-center justify-center rounded-xl border-2 border-dashed px-4 py-6 text-slate-700 hover:border-slate-400 ${
              running ? "pointer-events-none opacity-50" : "border-slate-300"
            }`}
          >
            {selection ? "Choose a different folder" : "Choose folder"}
            <input
              type="file"
              multiple
              className="hidden"
              ref={(el) => el?.setAttribute("webkitdirectory", "")}
              onChange={async (e) => {
                const files = Array.from(e.target.files ?? []);
                e.target.value = "";
                if (files.length) setSelection(await inspect(files));
              }}
            />
          </label>

          {selection && (
            <ul className="space-y-1 rounded-xl bg-slate-50 px-4 py-3 text-xs">
              <li>
                {selection.level1 ? "✓" : "✗"} level1.csv{selection.level1 && ` · ${selection.billIds.length} bills`}
              </li>
              <li>
                {selection.level2 ? "✓" : "✗"} level2.csv{selection.level2 && ` · ${selection.questions} questions`}
              </li>
              <li>
                {missing.length ? "!" : "✓"} {selection.billIds.length - missing.length} of {selection.billIds.length} bill images found
                {missing.length > 0 && <span className="block text-amber-700">Missing: {missing.join(", ")}</span>}
              </li>
            </ul>
          )}

          <div className="flex items-center gap-3">
            <span className="text-slate-600">Extraction</span>
            <ModeToggle mode={mode} onChange={setMode} disabled={running} />
          </div>

          {reading && (
            <div className="space-y-1.5">
              <p className="text-slate-700">
                Reading bills {reading.done + 1} of {reading.total} ({reading.current})…
              </p>
              <Bar value={reading.done} total={reading.total} />
            </div>
          )}

          {status.state === "running" && (
            <div className="space-y-1.5">
              <p className="text-slate-700">
                Answering questions {status.done} of {status.total}…
              </p>
              <Bar value={status.done ?? 0} total={status.total ?? 0} />
            </div>
          )}

          {readErrors.length > 0 && (
            <ul className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">
              {readErrors.map((e) => (
                <li key={e}>{e}</li>
              ))}
            </ul>
          )}
          {(error || status.state === "failed") && (
            <p className="rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700">{error ?? status.error}</p>
          )}

          {status.state === "done" && (
            <div className="space-y-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3">
              <p className="text-emerald-900">
                Done: {status.bills_read} of {status.bills} bills read, {status.total} answers ({status.failed} failed,{" "}
                {status.unverified} with unverified numbers).
              </p>
              {status.saved_to && <p className="text-xs text-emerald-800">Saved on the server to {status.saved_to}</p>}
              <div className="flex gap-2">
                {(["level1.csv", "level2.csv"] as const).map((name) => (
                  <a
                    key={name}
                    href={api.csvUrl(name)}
                    download={name}
                    className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700"
                  >
                    Download {name}
                  </a>
                ))}
              </div>
            </div>
          )}
        </div>
        <footer className="flex justify-end gap-2 border-t border-slate-100 px-5 py-4">
          <button type="button" onClick={onClose} className="rounded-lg px-4 py-2 text-sm text-slate-600 hover:bg-slate-100">
            Close
          </button>
          <button
            type="button"
            onClick={generate}
            disabled={running || !selection?.level1 || !selection.level2}
            className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
          >
            {running ? "Generating…" : "Generate"}
          </button>
        </footer>
      </aside>
    </div>
  );
}
