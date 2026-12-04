import type { BillSummary } from "@/lib/api";
import { month, num, pkr } from "@/lib/format";

interface Props {
  bills: BillSummary[];
  onOpen: (billId: string) => void;
  onDelete: (bill: BillSummary) => void;
}

export default function History({ bills, onOpen, onDelete }: Props) {
  if (bills.length === 0) return null;
  return (
    <section className="mx-auto mt-10 w-full max-w-4xl">
      <h2 className="mb-3 text-sm font-semibold text-slate-800">Saved bills ({bills.length})</h2>
      <ul className="divide-y divide-slate-100 overflow-hidden rounded-2xl border border-slate-200 bg-white">
        {bills.map((b) => (
          <li key={b.bill_id} className="flex flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3 text-sm hover:bg-slate-50">
            <button type="button" onClick={() => onOpen(b.bill_id)} className="flex min-w-0 flex-1 items-center gap-3 text-left">
              <span className="w-16 shrink-0 rounded-full bg-slate-900 px-2 py-0.5 text-center text-xs font-semibold text-white">
                {b.provider ?? "?"}
              </span>
              <span className="min-w-0">
                <span className="block font-medium text-slate-900">{month(b.bill_month)}</span>
                <span className="block truncate text-xs text-slate-500">{b.filename}</span>
              </span>
            </button>
            <span className="w-24 tabular-nums text-slate-600">{num(b.units_consumed, " units")}</span>
            <span className="w-28 text-right font-medium tabular-nums text-slate-900">{pkr(b.payable_within_due_date)}</span>
            <span className="w-28 text-xs text-slate-500">
              Uploaded{" "}
              {new Date(b.created_at).toLocaleString("en-PK", { day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" })}
              {b.questions > 0 && <span className="block">{b.questions} questions</span>}
            </span>
            <span className="flex gap-2">
              <button
                type="button"
                onClick={() => onOpen(b.bill_id)}
                className="rounded-md border border-slate-200 px-2.5 py-1 text-xs text-slate-700 hover:bg-white"
              >
                Open
              </button>
              <button
                type="button"
                onClick={() => onDelete(b)}
                className="rounded-md border border-rose-200 px-2.5 py-1 text-xs text-rose-700 hover:bg-rose-50"
              >
                Delete
              </button>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
