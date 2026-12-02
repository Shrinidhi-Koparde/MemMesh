import { useEffect, useState } from "react";
import { FileCheck2, History } from "lucide-react";
import { api, ApiError } from "../api/client";
import type { Claim, MemoryEvent } from "../types/memory";
import { StatusBadge, formatUtc } from "./Badges";

export function ProvenanceExplorer({ token }: { token: string }) {
  const [claims, setClaims] = useState<Claim[]>([]);
  const [selectedClaim, setSelectedClaim] = useState<Claim | null>(null);
  const [events, setEvents] = useState<MemoryEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void (async () => {
      setLoading(true);
      try {
        const res = await api.listClaims(token, { include_historical: true, limit: 100 });
        setClaims(res.items);
        if (res.items.length > 0) {
          setSelectedClaim(res.items[0]);
        }
      } catch (err) {
        setError(err instanceof ApiError ? err.message : "Failed to load claims.");
      } finally {
        setLoading(false);
      }
    })();
  }, [token]);

  useEffect(() => {
    if (!selectedClaim) return;
    void (async () => {
      try {
        const evs = await api.getClaimHistory(token, selectedClaim.claim_id);
        setEvents(evs);
      } catch {
        setEvents([]);
      }
    })();
  }, [token, selectedClaim]);

  if (loading) {
    return <div className="text-sm text-slate-400">Loading provenance ledger...</div>;
  }

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-lg font-semibold text-slate-100">Provenance & Audit Trail Explorer</h2>
        <p className="text-xs text-slate-400">
          Inspect origin evidence, source reliability vs extraction confidence, and immutable state transitions.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      {claims.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-8 text-center text-sm text-slate-400">
          No claims stored yet.
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-3 space-y-2 max-h-[540px] overflow-y-auto">
            {claims.map((c) => (
              <button
                key={c.claim_id}
                type="button"
                onClick={() => setSelectedClaim(c)}
                className={`w-full text-left rounded-lg p-3 border transition ${
                  selectedClaim?.claim_id === c.claim_id
                    ? "border-indigo-500 bg-indigo-950/40"
                    : "border-slate-800 bg-slate-950/60 hover:border-slate-700"
                }`}
              >
                <div className="flex items-center justify-between mb-1">
                  <span className="text-xs font-semibold text-slate-200">{c.subject_name}</span>
                  <StatusBadge status={c.status} />
                </div>
                <div className="text-xs text-slate-400 truncate">
                  {c.predicate} → {c.object_value}
                </div>
              </button>
            ))}
          </div>

          {selectedClaim && (
            <div className="lg:col-span-2 space-y-4">
              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 space-y-3">
                <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                  <FileCheck2 className="w-4 h-4 text-emerald-400" />
                  Source Provenance & Confidence Decomposition
                </div>
                {selectedClaim.provenance ? (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                    <div className="rounded-lg bg-slate-950 p-3 border border-slate-800">
                      <div className="text-slate-500">Source Type / Reference</div>
                      <div className="text-slate-100 font-medium mt-1">
                        {selectedClaim.provenance.source_type}
                        {selectedClaim.provenance.source_reference
                          ? ` (${selectedClaim.provenance.source_reference})`
                          : ""}
                      </div>
                    </div>
                    <div className="rounded-lg bg-slate-950 p-3 border border-slate-800">
                      <div className="text-slate-500">Confidence Signals</div>
                      <div className="text-slate-100 font-medium mt-1">
                        Source: {(selectedClaim.provenance.source_reliability * 100).toFixed(0)}% · Extraction:{" "}
                        {(selectedClaim.provenance.extraction_confidence * 100).toFixed(0)}% · Verification:{" "}
                        {selectedClaim.verification_status}
                      </div>
                    </div>
                    <div className="md:col-span-2 rounded-lg bg-slate-950 p-3 border border-slate-800">
                      <div className="text-slate-500 mb-1">Original Raw Evidence</div>
                      <div className="text-slate-200">{selectedClaim.provenance.original_content}</div>
                    </div>
                  </div>
                ) : (
                  <div className="text-xs text-slate-400">No source record attached.</div>
                )}
                <div className="text-xs text-slate-400">
                  <span className="text-slate-500">Decision Explanation:</span> {selectedClaim.decision_reason}
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 space-y-3">
                <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                  <History className="w-4 h-4 text-indigo-400" />
                  Immutable Memory Event History ({events.length})
                </div>
                <div className="space-y-2">
                  {events.map((ev) => (
                    <div
                      key={ev.event_id}
                      className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs space-y-1"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-indigo-300">{ev.event_type}</span>
                        <span className="text-slate-500">{formatUtc(ev.timestamp)}</span>
                      </div>
                      <div className="text-slate-300">{ev.reason}</div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
