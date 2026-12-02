import React, { useState } from "react";
import { PlusCircle, Sparkles, AlertCircle, CheckCircle2 } from "lucide-react";
import { api, ApiError } from "../api/client";
import type { MemoryAddResponse } from "../types/memory";
import { DecisionBadge, formatUtc } from "./Badges";

export function MemoryStudio({
  token,
  onMutated,
}: {
  token: string;
  onMutated?: () => void;
}) {
  const [content, setContent] = useState("");
  const [sourceType, setSourceType] = useState("user");
  const [sourceRef, setSourceRef] = useState("");
  const [envCtx, setEnvCtx] = useState("");
  const [validFrom, setValidFrom] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<MemoryAddResponse | null>(null);

  const presets = [
    "Server A uses Python 3.10 in production.",
    "Server A migrated to Python 3.12 in production on February 15, 2026.",
    "Server A uses Python 3.10 in staging.",
    "Server A uses Python 3.11 in production during the same period.",
    "Alice works at Acme.",
    "Acme is headquartered in Tallinn.",
  ];

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!content.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const ctx: Record<string, string> = {};
      if (envCtx.trim()) ctx.environment = envCtx.trim().toLowerCase();
      const res = await api.addMemory(token, {
        content: content.trim(),
        source_type: sourceType,
        source_reference: sourceRef.trim() || null,
        context: ctx,
        valid_from: validFrom.trim() || null,
      });
      setResult(res);
      onMutated?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to ingest memory.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-6">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">Memory Ingestion Studio</h2>
            <p className="text-xs text-slate-400">
              Extract structured claims, resolve entities, classify conflicts, and record bitemporal provenance.
            </p>
          </div>
          <Sparkles className="w-5 h-5 text-indigo-400" />
        </div>

        <div className="flex flex-wrap gap-2 mb-4">
          {presets.map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => setContent(p)}
              className="text-xs rounded-full border border-slate-700 bg-slate-950 px-3 py-1 text-slate-300 hover:border-indigo-500 hover:text-indigo-300 transition"
            >
              {p}
            </button>
          ))}
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="memory-input" className="block text-xs font-medium text-slate-300 mb-1">
              Natural-Language Memory Statement
            </label>
            <textarea
              id="memory-input"
              rows={3}
              required
              value={content}
              onChange={(e) => setContent(e.target.value)}
              placeholder="e.g., Server A migrated to Python 3.12 in production on February 15, 2026."
              className="w-full rounded-lg border border-slate-700 bg-slate-950 p-3 text-sm text-slate-100 focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1">Source Type</label>
              <select
                value={sourceType}
                onChange={(e) => setSourceType(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              >
                <option value="user">user (0.78)</option>
                <option value="system">system (0.95)</option>
                <option value="api">api (0.90)</option>
                <option value="document">document (0.85)</option>
                <option value="agent">agent (0.72)</option>
                <option value="chat">chat (0.70)</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1">Source Reference</label>
              <input
                type="text"
                value={sourceRef}
                onChange={(e) => setSourceRef(e.target.value)}
                placeholder="runbook-v4.md"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1">Environment Context</label>
              <input
                type="text"
                value={envCtx}
                onChange={(e) => setEnvCtx(e.target.value)}
                placeholder="production / staging"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1">Valid From (ISO Date)</label>
              <input
                type="text"
                value={validFrom}
                onChange={(e) => setValidFrom(e.target.value)}
                placeholder="2026-02-15"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100"
              />
            </div>
          </div>

          {error && (
            <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-sm text-rose-300">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 px-4 py-2 text-sm font-semibold text-white transition"
          >
            <PlusCircle className="w-4 h-4" />
            {loading ? "Processing Pipeline..." : "Ingest & Evaluate Conflict"}
          </button>
        </form>
      </div>

      {result && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              {result.needs_clarification ? (
                <AlertCircle className="w-5 h-5 text-amber-400" />
              ) : (
                <CheckCircle2 className="w-5 h-5 text-emerald-400" />
              )}
              <h3 className="text-sm font-semibold text-slate-100">
                Pipeline Result ({result.results.length} claim{result.results.length === 1 ? "" : "s"})
              </h3>
            </div>
            <div className="text-xs text-slate-400">
              Latency: <span className="text-slate-200 font-mono">{result.processing_ms} ms</span> · LLM calls:{" "}
              <span className="text-slate-200 font-mono">{result.llm_calls}</span>
            </div>
          </div>

          {result.needs_clarification && result.clarification_reason && (
            <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-200">
              Clarification Needed: {result.clarification_reason}
            </div>
          )}

          {result.results.map((item, idx) => (
            <div key={idx} className="rounded-lg border border-slate-800 bg-slate-950/70 p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <DecisionBadge decision={item.decision} />
                  {item.claim && (
                    <span className="text-sm font-medium text-slate-100">
                      {item.claim.subject_name} →{" "}
                      <span className="text-indigo-300 font-mono">{item.claim.predicate}</span> →{" "}
                      <span className="text-emerald-300">{item.claim.object_value}</span>
                    </span>
                  )}
                </div>
                {item.claim && (
                  <span className="text-xs text-slate-400">
                    Combined Conf: {(item.claim.confidence * 100).toFixed(0)}%
                  </span>
                )}
              </div>

              <p className="text-xs text-slate-300">{item.reason}</p>

              {item.claim && (
                <div className="grid grid-cols-1 md:grid-cols-3 gap-2 text-xs text-slate-400 pt-2 border-t border-slate-800/80">
                  <div>
                    <span className="text-slate-500">Context:</span>{" "}
                    {Object.keys(item.claim.context).length > 0
                      ? JSON.stringify(item.claim.context)
                      : "global"}
                  </div>
                  <div>
                    <span className="text-slate-500">Valid From:</span> {formatUtc(item.claim.valid_from)}
                  </div>
                  <div>
                    <span className="text-slate-500">Source Reliability:</span>{" "}
                    {item.claim.provenance ? `${(item.claim.provenance.source_reliability * 100).toFixed(0)}%` : "N/A"}
                    {" · "}
                    <span className="text-slate-500">Extraction:</span>{" "}
                    {(item.claim.extraction_confidence * 100).toFixed(0)}%
                  </div>
                </div>
              )}

              {item.entity_resolution && (
                <div className="text-xs text-slate-500">
                  Entity Resolution: {item.entity_resolution.reason} ({item.entity_resolution.method})
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
