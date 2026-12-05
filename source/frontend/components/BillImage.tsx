"use client";

import { useState } from "react";

export default function BillImage({ src, filename }: { src: string; filename: string }) {
  const [actual, setActual] = useState(false);

  return (
    <section className="flex h-full flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white">
      <header className="flex items-center justify-between gap-2 border-b border-slate-100 px-4 py-2.5">
        <p className="truncate text-sm font-medium text-slate-700" title={filename}>
          {filename}
        </p>
        <div className="flex shrink-0 gap-2 text-xs">
          <button
            type="button"
            onClick={() => setActual(!actual)}
            className="rounded-md border border-slate-200 px-2 py-1 text-slate-600 hover:bg-slate-50"
          >
            {actual ? "Fit to width" : "Actual size"}
          </button>
          <a href={src} target="_blank" rel="noreferrer" className="rounded-md border border-slate-200 px-2 py-1 text-slate-600 hover:bg-slate-50">
            Open original
          </a>
        </div>
      </header>
      <div className="max-h-[70vh] min-h-0 flex-1 overflow-auto bg-slate-50 p-2 sm:p-3 lg:max-h-none">
        <img src={src} alt="Uploaded electricity bill" className={actual ? "max-w-none" : "h-auto w-full"} />
      </div>
    </section>
  );
}
