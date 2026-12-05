import type { Bill, Check, Line } from "@/lib/api";
import { date, label, month, num, pkr } from "@/lib/format";

function Card({ title, value, hint }: { title: string; value: string; hint?: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{title}</p>
      <p className="mt-1 text-xl font-semibold text-slate-900">{value}</p>
      {hint && <p className="mt-0.5 text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

function Section({ title, children, aside }: { title: string; children: React.ReactNode; aside?: React.ReactNode }) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-4">
      <div className="mb-3 flex items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-slate-800">{title}</h3>
        {aside}
      </div>
      {children}
    </section>
  );
}

function Lines({ lines, total, totalLabel }: { lines: Line[]; total: number | null; totalLabel: string }) {
  return (
    <table className="w-full text-sm">
      <tbody>
        {lines.map((line, i) => (
          <tr key={i} className="border-b border-slate-100">
            <td className="py-1.5 text-slate-600">{label(line.type)}</td>
            <td className="py-1.5 text-right tabular-nums text-slate-900">{pkr(line.amount)}</td>
          </tr>
        ))}
        {lines.length === 0 && (
          <tr className="border-b border-slate-100">
            <td colSpan={2} className="py-1.5 text-slate-500">
              No itemised lines printed
            </td>
          </tr>
        )}
        <tr>
          <td className="pt-2 font-medium text-slate-800">{totalLabel}</td>
          <td className="pt-2 text-right font-semibold tabular-nums text-slate-900">{pkr(total)}</td>
        </tr>
      </tbody>
    </table>
  );
}

function CheckBadge({ check }: { check: Check }) {
  const style =
    check.ok === true
      ? "bg-emerald-50 text-emerald-700 ring-emerald-200"
      : check.ok === false
        ? "bg-amber-50 text-amber-800 ring-amber-200"
        : "bg-slate-50 text-slate-500 ring-slate-200";
  const mark = check.ok === true ? "✓" : check.ok === false ? "!" : "–";
  return (
    <li className={`flex items-start gap-2 rounded-lg px-2.5 py-1.5 text-xs ring-1 ${style}`} title={check.name}>
      <span className="font-bold">{mark}</span>
      <span>{check.detail}</span>
    </li>
  );
}

export default function Details({ bill }: { bill: Bill }) {
  const { level1: l1, extended: ext } = bill;
  const maxUnits = Math.max(1, ...ext.history.map((h) => Math.abs(h.units ?? 0)));
  const failed = bill.checks.filter((c) => c.ok === false).length;
  const fallbackError = bill.raw["_llm_fallback_error"];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="rounded-full bg-slate-900 px-3 py-1 font-semibold text-white">{l1.provider ?? "Unknown provider"}</span>
        {l1.tariff && <span className="rounded-full bg-slate-100 px-3 py-1 text-slate-700">Tariff {l1.tariff}</span>}
        <span className="rounded-full bg-slate-100 px-3 py-1 text-slate-700">{month(l1.bill_month)}</span>
        <span className="rounded-full bg-slate-100 px-3 py-1 capitalize text-slate-700">{bill.mode} extraction</span>
        {ext.net_metering && <span className="rounded-full bg-amber-100 px-3 py-1 text-amber-800">Net metered</span>}
      </div>
      {bill.llm_fields.length > 0 && (
        <p className="rounded-lg bg-sky-50 px-3 py-2 text-xs text-sky-800">
          Filled by AI from the recognised text (checked against it): {bill.llm_fields.map(label).join(", ")}
        </p>
      )}
      {fallbackError && <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">AI fallback skipped: {fallbackError}</p>}
      {bill.raw["_ocr_repair"] && (
        <p className="rounded-lg bg-sky-50 px-3 py-2 text-xs text-sky-800">OCR digit corrected: {bill.raw["_ocr_repair"]}</p>
      )}

      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        <Card title="Units" value={num(l1.units_consumed)} hint="kWh this month" />
        <Card title="Current bill" value={pkr(l1.current_bill)} />
        <Card title="Payable by due date" value={pkr(l1.payable_within_due_date)} hint={date(l1.due_date)} />
        <Card title="After due date" value={pkr(l1.payable_after_due_date)} />
      </div>

      <Section title="Bill details">
        <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm sm:grid-cols-3">
          {[
            ["Reading date", date(l1.reading_date)],
            ["Issue date", date(l1.issue_date)],
            ["Due date", date(l1.due_date)],
            ["Previous reading", num(l1.previous_reading)],
            ["Current reading", num(l1.current_reading)],
            ["Sanctioned load", num(l1.sanctioned_load_kw, " kW")],
            ["Arrears", pkr(l1.arrears)],
            ["FPA", ext.total_fpa !== null ? `${pkr(ext.total_fpa)}${ext.fpa_month ? ` (${month(ext.fpa_month)})` : ""}` : "—"],
          ].map(([k, v]) => (
            <div key={k}>
              <dt className="text-xs text-slate-500">{k}</dt>
              <dd className="font-medium tabular-nums text-slate-900">{v}</dd>
            </div>
          ))}
        </dl>
      </Section>

      <div className="grid gap-4 md:grid-cols-2">
        <Section title="Charges">
          <Lines lines={l1.charges} total={l1.total_charges} totalLabel="Total charges" />
        </Section>
        <Section title="Taxes">
          <Lines lines={l1.taxes} total={l1.total_taxes} totalLabel="Total taxes" />
        </Section>
      </div>

      {ext.late_payment.length > 0 && (
        <Section title="Late payment">
          <ul className="space-y-1 text-sm">
            {ext.late_payment.map((lp) => (
              <li key={lp.label} className="flex justify-between gap-4">
                <span className="text-slate-600">{lp.label}</span>
                <span className="tabular-nums text-slate-900">
                  {pkr(lp.payable)}
                  {lp.surcharge !== null && <span className="text-slate-500"> (+{pkr(lp.surcharge)})</span>}
                </span>
              </li>
            ))}
          </ul>
        </Section>
      )}

      {ext.history.length > 0 && (
        <Section title="Usage history">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[26rem] text-sm">
              <thead>
                <tr className="text-left text-xs text-slate-500">
                  <th className="pb-1 font-medium">Month</th>
                  <th className="pb-1 font-medium">Units</th>
                  <th className="pb-1 text-right font-medium">Bill</th>
                  <th className="pb-1 text-right font-medium">Paid</th>
                </tr>
              </thead>
              <tbody>
                {ext.history.map((h) => (
                  <tr key={h.month} className="border-t border-slate-100">
                    <td className="w-20 py-1 text-slate-600">{month(h.month)}</td>
                    <td className="py-1">
                      <div className="flex items-center gap-2">
                        <div
                          className={`h-2.5 rounded-full ${(h.units ?? 0) < 0 ? "bg-amber-400" : "bg-emerald-500"}`}
                          style={{ width: `${(Math.abs(h.units ?? 0) / maxUnits) * 100}%`, minWidth: h.units ? 4 : 0 }}
                        />
                        <span className="tabular-nums text-slate-700">{num(h.units)}</span>
                      </div>
                    </td>
                    <td className="py-1 text-right tabular-nums text-slate-700">{pkr(h.bill)}</td>
                    <td className="py-1 text-right tabular-nums text-slate-700">{pkr(h.payment)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      )}

      <Section
        title="Consistency checks"
        aside={<span className="text-xs text-slate-500">{failed ? `${failed} need attention` : "All available checks pass"}</span>}
      >
        <ul className="grid gap-1.5 sm:grid-cols-2">
          {bill.checks.map((c) => (
            <CheckBadge key={c.name} check={c} />
          ))}
        </ul>
        {ext.net_metering && ext.net_metering_evidence.length > 0 && (
          <p className="mt-3 text-xs text-slate-500">Net metering evidence: {ext.net_metering_evidence.join("; ")}</p>
        )}
      </Section>

      <details className="rounded-2xl border border-slate-200 bg-white p-4 text-sm">
        <summary className="cursor-pointer font-semibold text-slate-800">Level 1 JSON</summary>
        <pre className="mt-3 overflow-auto rounded-lg bg-slate-950 p-3 text-xs text-slate-100">{JSON.stringify(l1, null, 2)}</pre>
      </details>
    </div>
  );
}
