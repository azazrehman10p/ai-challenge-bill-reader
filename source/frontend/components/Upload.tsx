"use client";

import { useRef, useState } from "react";
import type { Mode } from "@/lib/api";

const MAX_MB = 10;
const ACCEPT = /\.(png|jpe?g)$/i;

interface Props {
  mode: Mode;
  busy: boolean;
  onModeChange: (mode: Mode) => void;
  onFile: (file: File) => void;
  onError: (message: string) => void;
}

export default function Upload({ mode, busy, onModeChange, onFile, onError }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);

  function pick(file: File | undefined) {
    if (!file) return;
    if (!ACCEPT.test(file.name)) return onError("Only PNG and JPG/JPEG images are supported.");
    if (file.size > MAX_MB * 1024 * 1024) return onError(`The image is larger than ${MAX_MB} MB.`);
    onFile(file);
  }

  return (
    <div className="mx-auto w-full max-w-2xl">
      <div
        role="button"
        tabIndex={0}
        onClick={() => !busy && input.current?.click()}
        onKeyDown={(e) => e.key === "Enter" && !busy && input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          if (!busy) pick(e.dataTransfer.files[0]);
        }}
        className={`flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed bg-white px-4 py-10 text-center transition sm:px-8 sm:py-16 ${
          over ? "border-emerald-500 bg-emerald-50" : "border-slate-300 hover:border-slate-400"
        } ${busy ? "cursor-wait opacity-80" : ""}`}
      >
        {busy ? (
          <>
            <div className="h-10 w-10 animate-spin rounded-full border-4 border-slate-200 border-t-emerald-600" />
            <p className="mt-4 font-medium text-slate-800">Reading your bill…</p>
            <p className="mt-1 text-sm text-slate-500">Text recognition runs on this server and can take up to a minute.</p>
          </>
        ) : (
          <>
            <svg viewBox="0 0 24 24" className="h-10 w-10 text-slate-400" fill="none" stroke="currentColor" strokeWidth={1.5}>
              <path d="M12 16V4m0 0-4 4m4-4 4 4M4 16v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2" />
            </svg>
            <p className="mt-4 font-medium text-slate-800">Drop an electricity bill here, or click to choose</p>
            <p className="mt-1 text-sm text-slate-500">PNG or JPG, up to {MAX_MB} MB. KE, LESCO, IESCO and other DISCO bills.</p>
          </>
        )}
        <input
          ref={input}
          type="file"
          accept=".png,.jpg,.jpeg,image/png,image/jpeg"
          className="hidden"
          onChange={(e) => {
            pick(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
      </div>
      <div className="mt-4 flex items-center justify-center gap-3 text-sm">
        <span className="text-slate-500">Extraction</span>
        <ModeToggle mode={mode} onChange={onModeChange} disabled={busy} />
      </div>
      <p className="mt-2 text-center text-xs text-slate-500">
        {mode === "local"
          ? "Local: OCR and rules only. Nothing is sent to an AI service."
          : "Hybrid: local first; an AI fills missing fields from the recognised text only (never the image), with names and IDs removed."}
      </p>
    </div>
  );
}

export function ModeToggle({ mode, onChange, disabled }: { mode: Mode; onChange: (m: Mode) => void; disabled?: boolean }) {
  return (
    <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5">
      {(["local", "hybrid"] as const).map((m) => (
        <button
          key={m}
          type="button"
          disabled={disabled}
          onClick={() => onChange(m)}
          className={`rounded-md px-3 py-1 text-sm capitalize transition ${
            mode === m ? "bg-white font-medium text-slate-900 shadow-sm" : "text-slate-600 hover:text-slate-900"
          }`}
        >
          {m}
        </button>
      ))}
    </div>
  );
}
