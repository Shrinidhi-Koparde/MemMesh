export function DecisionBadge({ decision }: { decision: string }) {
  const styles: Record<string, string> = {
    ADD: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
    UPDATE: "bg-sky-500/15 text-sky-300 border-sky-500/30",
    SUPERSEDE: "bg-indigo-500/15 text-indigo-300 border-indigo-500/30",
    COEXIST: "bg-teal-500/15 text-teal-300 border-teal-500/30",
    REJECT: "bg-slate-600/25 text-slate-300 border-slate-500/40",
    FLAG: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  };
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border ${
        styles[decision] || "bg-slate-700 text-slate-200 border-slate-600"
      }`}
    >
      {decision}
    </span>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const styles: Record<string, string> = {
    active: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
    superseded: "bg-indigo-500/15 text-indigo-300 border-indigo-500/30",
    historical: "bg-slate-600/25 text-slate-300 border-slate-500/30",
    flagged: "bg-amber-500/15 text-amber-300 border-amber-500/30",
    rejected: "bg-rose-500/15 text-rose-300 border-rose-500/30",
    unresolved: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  };
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium border ${
        styles[status] || "bg-slate-800 text-slate-300 border-slate-700"
      }`}
    >
      {status}
    </span>
  );
}

export function formatUtc(iso: string | null | undefined): string {
  if (!iso) return "Open / Unbounded";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toISOString().replace("T", " ").slice(0, 19) + " UTC";
}
