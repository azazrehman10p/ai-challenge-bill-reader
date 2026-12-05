"use client";

import { useEffect, useState } from "react";
import { api, ApiError, type Usage, type UsageTotals } from "@/lib/api";

const n = (v: number) => v.toLocaleString("en-PK");
const tokens = (u: Pick<UsageTotals, "input_tokens" | "output_tokens" | "cache_read_tokens" | "cache_write_tokens">) =>
  u.input_tokens + u.output_tokens + u.cache_read_tokens + u.cache_write_tokens;
const cost = (v: number) => (v > 0 ? `$${v.toFixed(4)}` : "—");
const seconds = (ms: number) => `${(ms / 1000).toFixed(1)} s`;

export default function UsagePanel() {
  const [usage, setUsage] = useState<Usage | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .usage()
      .then(setUsage)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Could not load usage."));
  }, []);

  if (error) return <p className="rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700">{error}</p>;
  if (!usage) return <p className="text-xs text-slate-500">Loading usage…</p>;
  const t = usage.totals;

  return (
    <div className="space-y-4">
      <dl className="grid grid-cols-3 gap-2 text-xs">
        {[
          ["Calls", `${n(t.calls)}${t.failed ? ` (${n(t.failed)} failed)` : ""}`],
          ["Total tokens", n(tokens(t))],
          ["Reported cost", cost(t.cost_usd)],
          ["Input", n(t.input_tokens)],
          ["Output", n(t.output_tokens)],
          ["Cache read / write", `${n(t.cache_read_tokens)} / ${n(t.cache_write_tokens)}`],
        ].map(([k, v]) => (
          <div key={k} className="rounded-lg bg-slate-50 px-2.5 py-2">
            <dt className="text-slate-500">{k}</dt>
            <dd className="font-semibold tabular-nums text-slate-900">{v}</dd>
          </div>
        ))}
      </dl>

      {usage.by_model.length > 0 && (
        <table className="w-full text-xs">
          <thead>
            <tr className="text-left text-slate-500">
              <th className="pb-1 font-medium">Model</th>
              <th className="pb-1 text-right font-medium">Calls</th>
              <th className="pb-1 text-right font-medium">Tokens</th>
              <th className="pb-1 text-right font-medium">Cost</th>
            </tr>
          </thead>
          <tbody>
            {usage.by_model.map((m) => (
              <tr key={`${m.provider}/${m.model}`} className="border-t border-slate-100">
                <td className="py-1 text-slate-700">
                  {m.model} <span className="text-slate-400">({m.provider})</span>
                </td>
                <td className="py-1 text-right tabular-nums">{n(m.calls)}</td>
                <td className="py-1 text-right tabular-nums">{n(tokens(m))}</td>
                <td className="py-1 text-right tabular-nums">{cost(m.cost_usd)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <div>
        <p className="mb-1 text-xs font-medium text-slate-600">Recent calls</p>
        {usage.calls.length === 0 ? (
          <p className="text-xs text-slate-500">No LLM calls yet.</p>
        ) : (
          <ul className="max-h-64 space-y-1 overflow-y-auto pr-1 text-xs">
            {usage.calls.map((c) => (
              <li key={c.id} className="rounded-lg border border-slate-100 px-2.5 py-1.5">
                <div className="flex justify-between gap-2">
                  <span className="font-medium text-slate-800">
                    {c.purpose === "answer" ? "Answer" : "Extraction"} · {c.model}
                  </span>
                  <span className={c.ok ? "text-emerald-700" : "text-rose-700"}>{c.ok ? "OK" : "Failed"}</span>
                </div>
                <div className="flex justify-between gap-2 text-slate-500">
                  <span>{new Date(c.created_at).toLocaleString("en-PK", { dateStyle: "medium", timeStyle: "short" })}</span>
                  <span className="tabular-nums">
                    {n(tokens(c))} tokens ({n(c.input_tokens)} in, {n(c.output_tokens)} out
                    {c.cache_read_tokens ? `, ${n(c.cache_read_tokens)} cached` : ""}) · {seconds(c.duration_ms)}
                    {c.cost_usd > 0 ? ` · ${cost(c.cost_usd)}` : ""}
                  </span>
                </div>
                {c.error && <p className="text-rose-700">{c.error}</p>}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
