"use client";

import { useEffect, useState } from "react";
import BillImage from "@/components/BillImage";
import Chat from "@/components/Chat";
import Details from "@/components/Details";
import History from "@/components/History";
import SettingsPanel from "@/components/SettingsPanel";
import Upload from "@/components/Upload";
import { api, ApiError, type Bill, type BillSummary, type Mode, type SettingsView } from "@/lib/api";

export default function Home() {
  const [settings, setSettings] = useState<SettingsView | null>(null);
  const [mode, setMode] = useState<Mode>("hybrid");
  const [bill, setBill] = useState<Bill | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showSettings, setShowSettings] = useState(false);
  const [history, setHistory] = useState<BillSummary[]>([]);

  const fail = (e: unknown, fallback: string) => setError(e instanceof ApiError ? e.message : fallback);

  function refreshHistory() {
    api.history().then(setHistory).catch((e) => fail(e, "Could not load saved bills."));
  }

  useEffect(() => {
    const onError = (fallback: string) => (e: unknown) => setError(e instanceof ApiError ? e.message : fallback);
    api.history().then(setHistory).catch(onError("Could not load saved bills."));
    api
      .settings()
      .then((s) => {
        setSettings(s);
        setMode(s.extraction_mode);
      })
      .catch(onError("Could not load settings."));
  }, []);

  async function upload(file: File) {
    setError(null);
    setBusy(true);
    try {
      setBill(await api.upload(file, mode));
      refreshHistory();
    } catch (e) {
      fail(e, "The upload failed.");
    } finally {
      setBusy(false);
    }
  }

  async function open(billId: string) {
    setError(null);
    try {
      setBill(await api.bill(billId));
    } catch (e) {
      fail(e, "Could not open the bill.");
    }
  }

  async function remove(summary: BillSummary) {
    if (!window.confirm(`Delete ${summary.filename} and its questions? This cannot be undone.`)) return;
    try {
      await api.remove(summary.bill_id);
      setHistory((h) => h.filter((b) => b.bill_id !== summary.bill_id));
    } catch (e) {
      fail(e, "Could not delete the bill.");
    }
  }

  const active = settings?.providers.find((p) => p.id === settings.provider);

  return (
    <div className="flex min-h-full flex-col">
      <header className="sticky top-0 z-40 border-b border-slate-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-[1600px] items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <div>
            <h1 className="font-semibold text-slate-900">Electricity Bill Reader - Azaz-2879</h1>
            <p className="text-xs text-slate-500">Pakistani electricity bills: KE, LESCO, IESCO and other DISCOs</p>
          </div>
          <div className="flex items-center gap-2">
            {settings && (
              <span className="hidden items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-600 sm:flex">
                <span className={`h-2 w-2 rounded-full ${active?.configured ? "bg-emerald-500" : "bg-amber-400"}`} />
                {active?.label ?? settings.provider} · {settings.model}
              </span>
            )}
            {bill && (
              <button
                type="button"
                onClick={() => {
                  setBill(null);
                  refreshHistory();
                }}
                className="rounded-lg border border-slate-200 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50"
              >
                New bill
              </button>
            )}
            <button
              type="button"
              onClick={() => setShowSettings(true)}
              disabled={!settings}
              className="rounded-lg border border-slate-200 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              Settings
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-[1600px] flex-1 px-4 py-6 sm:px-6">
        {error && (
          <div role="alert" className="mb-4 flex items-start justify-between gap-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
            <span>{error}</span>
            <button type="button" onClick={() => setError(null)} className="text-rose-400 hover:text-rose-700" aria-label="Dismiss">
              ✕
            </button>
          </div>
        )}

        {bill ? (
          <div className="grid gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
            <div className="lg:sticky lg:top-20 lg:h-[calc(100vh-7rem)]">
              <BillImage src={api.imageUrl(bill.bill_id)} filename={bill.filename} />
            </div>
            <div className="space-y-6">
              <Details bill={bill} />
              <Chat key={bill.bill_id} billId={bill.bill_id} />
            </div>
          </div>
        ) : (
          <div className="pt-10">
            <Upload mode={mode} busy={busy} onModeChange={setMode} onFile={upload} onError={setError} />
            {!busy && <History bills={history} onOpen={open} onDelete={remove} />}
          </div>
        )}
      </main>

      {showSettings && settings && (
        <SettingsPanel
          view={settings}
          onClose={() => setShowSettings(false)}
          onSaved={(s) => {
            setSettings(s);
            setMode(s.extraction_mode);
          }}
        />
      )}
    </div>
  );
}
