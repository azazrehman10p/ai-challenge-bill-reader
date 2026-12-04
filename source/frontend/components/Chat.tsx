"use client";

import { useEffect, useRef, useState } from "react";
import { api, ApiError, type Answer } from "@/lib/api";

const SUGGESTIONS = [
  "How much of my bill is taxes?",
  "Which month in the last 12 months had the highest units consumed?",
  "If I don't pay on time, what late payment surcharges will be added?",
  "Have my units consumed gone up or down over the last 3 months?",
  "Based on the 12 months trend, how many units should I expect to consume next month?",
];

type Message = { role: "user"; text: string } | { role: "bot"; answer: Answer } | { role: "error"; text: string };

function AnswerBubble({ answer }: { answer: Answer }) {
  const estimate = /\bestimat/i.test(answer.answer);
  return (
    <div className="max-w-[90%] rounded-2xl rounded-tl-sm bg-slate-100 px-4 py-3 text-sm text-slate-800">
      <p className="whitespace-pre-line">{answer.answer}</p>
      <div className="mt-2 flex flex-wrap gap-1.5 text-[11px]">
        {!answer.related && <span className="rounded-full bg-slate-200 px-2 py-0.5 text-slate-600">Not sent to AI</span>}
        {answer.related && answer.verified && (
          <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-emerald-800">Numbers checked against the bill</span>
        )}
        {answer.related && !answer.verified && (
          <span className="rounded-full bg-amber-100 px-2 py-0.5 text-amber-800">
            {answer.unverified.length ? `Unverified numbers: ${answer.unverified.join(", ")}` : "Unverified numbers"}
          </span>
        )}
        {estimate && <span className="rounded-full bg-sky-100 px-2 py-0.5 text-sky-800">Estimate</span>}
        {answer.model && <span className="rounded-full bg-white px-2 py-0.5 text-slate-500">{answer.model}</span>}
      </div>
      {answer.calculations.length > 0 && (
        <details className="mt-2 text-xs text-slate-600">
          <summary className="cursor-pointer">Calculations</summary>
          <ul className="mt-1 space-y-0.5 font-mono">
            {answer.calculations.map((c, i) => (
              <li key={i}>
                {c.expression} = {c.error ?? JSON.stringify(c.result)}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

export default function Chat({ billId }: { billId: string }) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api
      .questions(billId)
      .then((past) => setMessages(past.flatMap((a): Message[] => [{ role: "user", text: a.question }, { role: "bot", answer: a }])))
      .catch(() => setMessages([]));
  }, [billId]);

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [messages, busy]);

  async function ask(text: string) {
    const q = text.trim();
    if (!q || busy) return;
    setQuestion("");
    setMessages((m) => [...m, { role: "user", text: q }]);
    setBusy(true);
    try {
      const answer = await api.ask(billId, q);
      setMessages((m) => [...m, { role: "bot", answer }]);
    } catch (e) {
      setMessages((m) => [...m, { role: "error", text: e instanceof ApiError ? e.message : "Something went wrong." }]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="flex flex-col rounded-2xl border border-slate-200 bg-white">
      <header className="border-b border-slate-100 px-4 py-3">
        <h3 className="text-sm font-semibold text-slate-800">Ask about this bill</h3>
        <p className="text-xs text-slate-500">Questions unrelated to the bill are declined without calling the AI. Numbers come from calculations on the extracted values.</p>
      </header>
      <div className="max-h-[28rem] min-h-40 space-y-3 overflow-y-auto px-4 py-4">
        {messages.length === 0 && (
          <div className="flex flex-wrap gap-2">
            {SUGGESTIONS.map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => ask(s)}
                className="rounded-full border border-slate-200 px-3 py-1.5 text-left text-xs text-slate-600 hover:border-emerald-300 hover:bg-emerald-50"
              >
                {s}
              </button>
            ))}
          </div>
        )}
        {messages.map((m, i) =>
          m.role === "user" ? (
            <div key={i} className="flex justify-end">
              <p className="max-w-[85%] rounded-2xl rounded-tr-sm bg-emerald-600 px-4 py-2 text-sm text-white">{m.text}</p>
            </div>
          ) : m.role === "bot" ? (
            <AnswerBubble key={i} answer={m.answer} />
          ) : (
            <p key={i} className="max-w-[90%] rounded-2xl bg-rose-50 px-4 py-2 text-sm text-rose-700">
              {m.text}
            </p>
          ),
        )}
        {busy && <p className="text-sm text-slate-500">Thinking…</p>}
        <div ref={end} />
      </div>
      <form
        className="flex gap-2 border-t border-slate-100 p-3"
        onSubmit={(e) => {
          e.preventDefault();
          ask(question);
        }}
      >
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          maxLength={500}
          placeholder="e.g. Am I consuming more units than in the same month last year?"
          className="min-w-0 flex-1 rounded-lg border border-slate-200 px-3 py-2 text-sm outline-none focus:border-emerald-400 focus:ring-2 focus:ring-emerald-100"
        />
        <button
          type="submit"
          disabled={busy || !question.trim()}
          className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
        >
          Ask
        </button>
      </form>
    </section>
  );
}
