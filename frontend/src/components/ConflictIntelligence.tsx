import { useEffect, useState } from "react";
import { AlertTriangle, Check, GitCompare, RefreshCw } from "lucide-react";
import { api, ApiError } from "../api/client";
import type { Conflict } from "../types/memory";
import { StatusBadge, formatUtc } from "./Badges";

export function ConflictIntelligence({
  token,
  onMutated,
}: {
  token: string;
  onMutated?: () => void;
}) {
  const [conflicts, setConflicts] = useState<Conflict[]>([]);
  const [filter, setFilter] = useState<string>("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [resolvingId, setResolvingId] = useState<string | null>(null);

  async function loadConflicts() {
    setLoading(true);
    setError(null);
    try {
      const res = await api.listConflicts(token, filter === "all" ? undefined : filter);
      setConflicts(res.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load conflicts.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadConflicts();
  }, [token, filter]);

  async function handleResolve(
    conflictId: string,
    resolution: "keep_a" | "keep_b" | "coexist" | "supersede_with_b" | "dismiss",
  ) {
    const reason = (reasons[conflictId] || "").trim() || `Authorized operator chose ${resolution}.`;
    setResolvingId(conflictId);
    setError(null);
    try {
      await api.resolveConflict(token, conflictId, { resolution, reason });
      await loadConflicts();
      onMutated?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to resolve conflict.");
    } finally {
      setResolvingId(null);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-100">Conflict Intelligence Center</h2>
          <p className="text-xs text-slate-400">
            Inspect competing claims side by side with full bitemporal context and review actions.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-200"
          >
            <option value="all">All Conflicts</option>
            <option value="unresolved">Unresolved Only</option>
            <option value="superseded">Superseded</option>
            <option value="resolved_keep_a">Resolved (Keep A)</option>
            <option value="resolved_coexist">Resolved (Coexist)</option>
          </select>
          <button
            type="button"
            onClick={() => void loadConflicts()}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      {loading ? (
        <div className="text-sm text-slate-400">Loading conflicts...</div>
      ) : conflicts.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-8 text-center text-sm text-slate-400">
          <GitCompare className="w-8 h-8 text-slate-600 mx-auto mb-2" />
          No conflicts match the current filter.
        </div>
      ) : (
        <div className="space-y-4">
          {conflicts.map((cf) => (
            <div
              key={cf.conflict_id}
              className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 space-y-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 text-amber-400" />
                  <span className="text-sm font-semibold text-slate-100">{cf.conflict_type}</span>
                  <StatusBadge status={cf.resolution_status} />
                </div>
                <span className="text-xs text-slate-500">Detected: {formatUtc(cf.created_at)}</span>
              </div>

              <p className="text-xs text-slate-300 bg-slate-950/70 rounded-lg p-3 border border-slate-800">
                {cf.resolution_reason}
              </p>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {[
                  { label: "Existing Claim A", claim: cf.claim_a },
                  { label: "Competing Claim B", claim: cf.claim_b },
                ].map(({ label, claim }) => (
                  <div
                    key={claim.claim_id}
                    className="rounded-lg border border-slate-800 bg-slate-950/80 p-4 space-y-2"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                        {label}
                      </span>
                      <StatusBadge status={claim.status} />
                    </div>
                    <div className="text-sm font-medium text-slate-100">
                      {claim.subject_name}{" "}
                      <span className="font-mono text-indigo-300">{claim.predicate}</span>{" "}
                      <span className="text-emerald-300">{claim.object_value}</span>
                    </div>
                    <div className="text-xs text-slate-400 space-y-1">
                      <div>Context: {JSON.stringify(claim.context)}</div>
                      <div>Valid From: {formatUtc(claim.valid_from)}</div>
                      <div>Recorded At: {formatUtc(claim.recorded_at)}</div>
                      <div>
                        Confidence: {(claim.confidence * 100).toFixed(0)}% · Verification:{" "}
                        {claim.verification_status}
                      </div>
                    </div>
                  </div>
                ))}
              </div>

              {cf.resolution_status === "unresolved" && (
                <div className="pt-3 border-t border-slate-800 space-y-3">
                  <input
                    type="text"
                    value={reasons[cf.conflict_id] || ""}
                    onChange={(e) => setReasons({ ...reasons, [cf.conflict_id]: e.target.value })}
                    placeholder="Enter verification / resolution audit reason..."
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
                  />
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={resolvingId === cf.conflict_id}
                      onClick={() => void handleResolve(cf.conflict_id, "keep_a")}
                      className="inline-flex items-center gap-1 rounded-lg bg-emerald-600/20 border border-emerald-500/40 px-3 py-1.5 text-xs font-medium text-emerald-300 hover:bg-emerald-600/30"
                    >
                      <Check className="w-3.5 h-3.5" /> Keep Claim A
                    </button>
                    <button
                      type="button"
                      disabled={resolvingId === cf.conflict_id}
                      onClick={() => void handleResolve(cf.conflict_id, "supersede_with_b")}
                      className="rounded-lg bg-indigo-600/20 border border-indigo-500/40 px-3 py-1.5 text-xs font-medium text-indigo-300 hover:bg-indigo-600/30"
                    >
                      Supersede A with B
                    </button>
                    <button
                      type="button"
                      disabled={resolvingId === cf.conflict_id}
                      onClick={() => void handleResolve(cf.conflict_id, "coexist")}
                      className="rounded-lg bg-teal-600/20 border border-teal-500/40 px-3 py-1.5 text-xs font-medium text-teal-300 hover:bg-teal-600/30"
                    >
                      Allow Coexistence
                    </button>
                    <button
                      type="button"
                      disabled={resolvingId === cf.conflict_id}
                      onClick={() => void handleResolve(cf.conflict_id, "dismiss")}
                      className="rounded-lg bg-rose-600/20 border border-rose-500/40 px-3 py-1.5 text-xs font-medium text-rose-300 hover:bg-rose-600/30"
                    >
                      Reject Claim B
                    </button>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
