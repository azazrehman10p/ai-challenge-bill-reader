"use client";

import { useEffect, useState } from "react";
import { api, ApiError, type Bill, type Level1 } from "@/lib/api";
import { label, month, num, pkr } from "@/lib/format";

type Row = { name: string; a: number | string | null; b: number | string | null; money?: boolean };

const rate = (l: Level1) => (l.current_bill !== null && l.units_consumed ? l.current_bill / l.units_consumed : null);
const sumByType = (lines: { type: string; amount: number }[]) =>
  lines.reduce<Record<string, number>>((acc, l) => ({ ...acc, [l.type]: (acc[l.type] ?? 0) + l.amount }), {});

function rows(a: Bill, b: Bill): Row[] {
  const [x, y] = [a.level1, b.level1];
  const base: Row[] = [
    { name: "Provider", a: x.provider, b: y.provider },
    { name: "Tariff", a: x.tariff, b: y.tariff },
    { name: "Units consumed", a: x.units_consumed, b: y.units_consumed },
    { name: "Current bill", a: x.current_bill, b: y.current_bill, money: true },
    { name: "Total charges", a: x.total_charges, b: y.total_charges, money: true },
    { name: "Total taxes", a: x.total_taxes, b: y.total_taxes, money: true },
    { name: "Arrears", a: x.arrears, b: y.arrears, money: true },
    { name: "Payable by due date", a: x.payable_within_due_date, b: y.payable_within_due_date, money: true },
    { name: "Payable after due date", a: x.payable_after_due_date, b: y.payable_after_due_date, money: true },
    { name: "Fuel adjustment (FPA)", a: a.extended.total_fpa, b: b.extended.total_fpa, money: true },
    { name: "Effective rate per unit", a: rate(x), b: rate(y), money: true },
  ];
  const [ca, cb] = [sumByType(x.charges), sumByType(y.charges)];
  const charges = [...new Set([...Object.keys(ca), ...Object.keys(cb)])].map((t) => ({
    name: `Charge: ${label(t)}`,
    a: ca[t] ?? null,
    b: cb[t] ?? null,
    money: true,
  }));
  return [...base, ...charges];
}

function show(value: number | string | null, money?: boolean) {
  if (typeof value === "number") return money ? pkr(Math.round(value * 100) / 100) : num(value);
  return value ?? "—";
}

function change(row: Row) {
  if (typeof row.a !== "number" || typeof row.b !== "number") return null;
  const diff = Math.round((row.b - row.a) * 100) / 100;
  const pct = row.a !== 0 ? ` (${diff > 0 ? "+" : ""}${((diff / Math.abs(row.a)) * 100).toFixed(1)}%)` : "";
  const sign = diff > 0 ? "+" : diff < 0 ? "−" : "";
  const text = `${sign}${row.money ? pkr(Math.abs(diff)) : num(Math.abs(diff))}${pct}`;
  return <span className={diff > 0 ? "text-rose-700" : diff < 0 ? "text-emerald-700" : "text-slate-500"}>{text}</span>;
}

export default function Compare({ ids }: { ids: [string, string] }) {
  const [bills, setBills] = useState<[Bill, Bill] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all(ids.map((id) => api.bill(id)))
      .then(([a, b]) => setBills((a.level1.bill_month ?? "") <= (b.level1.bill_month ?? "") ? [a, b] : [b, a]))
      .catch((e) => setError(e instanceof ApiError ? e.message : "Could not load the bills."));
  }, [ids]);

  if (error) return <p className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</p>;
  if (!bills) return <p className="text-sm text-slate-500">Loading bills…</p>;
  const [a, b] = bills;
  const title = (bill: Bill) => `${bill.level1.provider ?? "Bill"} · ${month(bill.level1.bill_month)}`;

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2">
        {[a, b].map((bill, i) => (
          <a
            key={bill.bill_id}
            href={api.imageUrl(bill.bill_id)}
            target="_blank"
            rel="noreferrer"
            className="block overflow-hidden rounded-2xl border border-slate-200 bg-white"
          >
            <p className="border-b border-slate-100 px-4 py-2 text-sm font-medium text-slate-800">
              {i === 0 ? "A" : "B"}: {title(bill)} <span className="font-normal text-slate-500">({bill.filename})</span>
            </p>
            <img src={api.imageUrl(bill.bill_id)} alt={title(bill)} className="max-h-[28rem] w-full bg-slate-50 object-contain" />
          </a>
        ))}
      </div>

      <section className="overflow-x-auto rounded-2xl border border-slate-200 bg-white">
        <table className="w-full min-w-[36rem] text-sm">
          <thead>
            <tr className="border-b border-slate-100 text-left text-xs text-slate-500">
              <th className="px-4 py-2 font-medium">Field</th>
              <th className="px-4 py-2 text-right font-medium">A: {title(a)}</th>
              <th className="px-4 py-2 text-right font-medium">B: {title(b)}</th>
              <th className="px-4 py-2 text-right font-medium">Change (B − A)</th>
            </tr>
          </thead>
          <tbody>
            {rows(a, b).map((row) => (
              <tr key={row.name} className="border-b border-slate-50 last:border-0">
                <td className="px-4 py-1.5 text-slate-600">{row.name}</td>
                <td className="px-4 py-1.5 text-right tabular-nums text-slate-900">{show(row.a, row.money)}</td>
                <td className="px-4 py-1.5 text-right tabular-nums text-slate-900">{show(row.b, row.money)}</td>
                <td className="px-4 py-1.5 text-right tabular-nums">{change(row)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <p className="text-xs text-slate-500">A is the earlier bill. Differences are calculated from the extracted values; red means B is higher.</p>
    </div>
  );
}
