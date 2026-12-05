"use client";

import { useEffect, useRef, useState } from "react";
import { api, ApiError, type LlmSettings, type SettingsView } from "@/lib/api";
import { ModeToggle } from "./Upload";
import UsagePanel from "./UsagePanel";

interface Props {
  view: SettingsView;
  onClose: () => void;
  onSaved: (view: SettingsView) => void;
}

export default function SettingsPanel({ view, onClose, onSaved }: Props) {
  const [draft, setDraft] = useState<LlmSettings>({
    provider: view.provider,
    model: view.model,
    effort: view.effort,
    extraction_mode: view.extraction_mode,
  });
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const provider = view.providers.find((p) => p.id === draft.provider);
  const [models, setModels] = useState<{ provider: string; list: string[]; live: boolean } | null>(null);
  const [custom, setCustom] = useState(false);
  const switched = useRef(false);

  useEffect(() => {
    let active = true;
    api
      .models(draft.provider)
      .then((r) => {
        if (!active) return;
        setModels({ provider: r.provider, list: r.models, live: r.live });
        if (switched.current && r.models.length) {
          setDraft((d) => (d.provider === r.provider && !r.models.includes(d.model) ? { ...d, model: r.models[0] } : d));
        }
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [draft.provider]);

  const list = models?.provider === draft.provider ? models.list : (provider?.models ?? []);
  const isCustom = custom || !list.includes(draft.model);

  async function save() {
    setSaving(true);
    setMessage(null);
    try {
      const saved = await api.saveSettings(draft);
      onSaved(saved);
      if (saved.warning) setMessage(saved.warning);
      else onClose();
    } catch (e) {
      setMessage(e instanceof ApiError ? e.message : "Could not save settings.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/30" onClick={onClose}>
      <aside className="flex h-full w-full max-w-lg flex-col bg-white shadow-xl" onClick={(e) => e.stopPropagation()}>
        <header className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <h2 className="font-semibold text-slate-900">AI settings</h2>
          <button type="button" onClick={onClose} className="text-slate-400 hover:text-slate-700" aria-label="Close">
            ✕
          </button>
        </header>
        <div className="flex-1 space-y-6 overflow-y-auto px-5 py-5 text-sm">
          <div>
            <p className="mb-2 font-medium text-slate-800">Provider</p>
            <div className="space-y-2">
              {view.providers.map((p) => (
                <label
                  key={p.id}
                  className={`flex cursor-pointer items-start gap-3 rounded-xl border p-3 ${
                    draft.provider === p.id ? "border-emerald-400 bg-emerald-50" : "border-slate-200 hover:bg-slate-50"
                  }`}
                >
                  <input
                    type="radio"
                    name="provider"
                    checked={draft.provider === p.id}
                    onChange={() => {
                      switched.current = true;
                      setCustom(false);
                      setDraft({ ...draft, provider: p.id, model: p.models[0] ?? draft.model });
                    }}
                    className="mt-1 accent-emerald-600"
                  />
                  <span className="flex-1">
                    <span className="flex items-center justify-between gap-2">
                      <span className="font-medium text-slate-900">{p.label}</span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] ${
                          p.configured ? "bg-emerald-100 text-emerald-800" : "bg-slate-100 text-slate-500"
                        }`}
                      >
                        {p.configured ? "Configured" : "Not configured"}
                      </span>
                    </span>
                    {!p.configured && <span className="mt-1 block text-xs text-slate-500">{p.requirement}</span>}
                  </span>
                </label>
              ))}
            </div>
          </div>

          <div>
            <label htmlFor="model" className="mb-2 block font-medium text-slate-800">
              Model
            </label>
            <select
              id="model"
              value={isCustom ? "__other" : draft.model}
              onChange={(e) => {
                const value = e.target.value;
                setCustom(value === "__other");
                if (value !== "__other") setDraft({ ...draft, model: value });
              }}
              className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 outline-none focus:border-emerald-400 focus:ring-2 focus:ring-emerald-100"
            >
              {list.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
              <option value="__other">Other model ID…</option>
            </select>
            {isCustom && (
              <input
                aria-label="Model ID"
                value={draft.model}
                placeholder="Type a model ID"
                onChange={(e) => setDraft({ ...draft, model: e.target.value })}
                className="mt-2 w-full rounded-lg border border-slate-200 px-3 py-2 outline-none focus:border-emerald-400 focus:ring-2 focus:ring-emerald-100"
              />
            )}
            <p className="mt-1 text-xs text-slate-500">
              {models?.provider === draft.provider && models.live
                ? "Models available to your API key, fetched from the provider."
                : "Suggested models. Choose “Other model ID…” to type any model the provider supports."}
            </p>
          </div>

          <div>
            <label htmlFor="effort" className="mb-2 block font-medium text-slate-800">
              Effort
            </label>
            <select
              id="effort"
              value={draft.effort}
              disabled={!provider?.supports_effort}
              onChange={(e) => setDraft({ ...draft, effort: e.target.value as LlmSettings["effort"] })}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 capitalize disabled:bg-slate-50 disabled:text-slate-400"
            >
              {view.efforts.map((e) => (
                <option key={e} value={e}>
                  {e}
                </option>
              ))}
            </select>
            {!provider?.supports_effort && <p className="mt-1 text-xs text-slate-500">This provider does not use an effort setting.</p>}
          </div>

          <div>
            <p className="mb-2 font-medium text-slate-800">Default extraction</p>
            <ModeToggle mode={draft.extraction_mode} onChange={(m) => setDraft({ ...draft, extraction_mode: m })} />
          </div>

          <p className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-500">
            API keys are read from the server&apos;s .env file and are never sent to the browser.
          </p>
          {message && <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">{message}</p>}

          <div className="border-t border-slate-100 pt-5">
            <p className="mb-1 font-medium text-slate-800">LLM usage</p>
            <p className="mb-3 text-xs text-slate-500">
              Every call to an AI provider, with its tokens. Cost is shown only when the provider reports it.
            </p>
            <UsagePanel />
          </div>
        </div>
        <footer className="flex justify-end gap-2 border-t border-slate-100 px-5 py-4">
          <button type="button" onClick={onClose} className="rounded-lg px-4 py-2 text-sm text-slate-600 hover:bg-slate-100">
            Cancel
          </button>
          <button
            type="button"
            onClick={save}
            disabled={saving || !draft.model.trim()}
            className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
          >
            {saving ? "Saving…" : "Save"}
          </button>
        </footer>
      </aside>
    </div>
  );
}
