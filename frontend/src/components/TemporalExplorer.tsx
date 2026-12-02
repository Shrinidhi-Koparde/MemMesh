import { useEffect, useState } from "react";
import { Clock, Search } from "lucide-react";
import { api, ApiError } from "../api/client";
import type { Claim } from "../types/memory";
import { DecisionBadge, StatusBadge, formatUtc } from "./Badges";

export function TemporalExplorer({ token }: { token: string }) {
  const [claims, setClaims] = useState<Claim[]>([]);
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [asOfValid, setAsOfValid] = useState<string>("");
  const [asOfTx, setAsOfTx] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function loadClaims() {
    setLoading(true);
    setError(null);
    try {
      const res = await api.listClaims(token, {
        status: statusFilter || undefined,
        as_of_valid: asOfValid.trim() || undefined,
        as_of_transaction: asOfTx.trim() || undefined,
        include_historical: true,
        limit: 100,
      });
      setClaims(res.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load temporal timeline.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadClaims();
  }, [token]);

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-lg font-semibold text-slate-100">Bitemporal Memory Explorer</h2>
        <p className="text-xs text-slate-400">
          Query across Valid Time (real-world truth) and Transaction Time (when MemoryMesh learned it).
        </p>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 grid grid-cols-1 md:grid-cols-4 gap-3 items-end">
        <div>
          <label className="block text-xs text-slate-400 mb-1">Status Filter</label>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
          >
            <option value="">All States</option>
            <option value="active">Active (Current)</option>
            <option value="superseded">Superseded (Historical)</option>
            <option value="flagged">Flagged</option>
            <option value="rejected">Rejected</option>
          </select>
        </div>
        <div>
          <label className="block text-xs text-slate-400 mb-1">As of Valid Time (ISO)</label>
          <input
            type="text"
            value={asOfValid}
            onChange={(e) => setAsOfValid(e.target.value)}
            placeholder="2026-02-20T00:00:00Z"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
          />
        </div>
        <div>
          <label className="block text-xs text-slate-400 mb-1">As of Transaction Time (ISO)</label>
          <input
            type="text"
            value={asOfTx}
            onChange={(e) => setAsOfTx(e.target.value)}
            placeholder="2026-02-20T00:00:00Z"
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
          />
        </div>
        <button
          type="button"
          onClick={() => void loadClaims()}
          className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 px-4 py-2 text-xs font-semibold text-white"
        >
          <Search className="w-3.5 h-3.5" /> Apply Temporal Slice
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      {loading ? (
        <div className="text-sm text-slate-400">Loading timeline...</div>
      ) : claims.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-8 text-center text-sm text-slate-400">
          <Clock className="w-8 h-8 text-slate-600 mx-auto mb-2" />
          No claims match the selected temporal slice.
        </div>
      ) : (
        <div className="space-y-3">
          {claims.map((c) => (
            <div
              key={c.claim_id}
              className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 flex flex-col gap-2"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <StatusBadge status={c.status} />
                  <DecisionBadge decision={c.decision} />
                  <span className="text-sm font-semibold text-slate-100">
                    {c.subject_name} <span className="font-mono text-indigo-300">{c.predicate}</span>{" "}
                    <span className="text-emerald-300">{c.object_value}</span>
                  </span>
                </div>
                <span className="text-xs text-slate-400">
                  Context: {Object.keys(c.context).length ? JSON.stringify(c.context) : "global"}
                </span>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-4 gap-2 text-xs text-slate-400">
                <div>Valid From: {formatUtc(c.valid_from)}</div>
                <div>Valid To: {formatUtc(c.valid_to)}</div>
                <div>Recorded At: {formatUtc(c.recorded_at)}</div>
                <div>Invalidated At: {formatUtc(c.invalidated_at)}</div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
