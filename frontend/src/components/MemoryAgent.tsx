import React, { useState } from "react";
import { Bot, ShieldAlert, Send } from "lucide-react";
import { api, ApiError } from "../api/client";
import type { MemoryQueryResponse } from "../types/memory";
import { StatusBadge } from "./Badges";

export function MemoryAgent({ token }: { token: string }) {
  const [question, setQuestion] = useState("");
  const [asOfValid, setAsOfValid] = useState("");
  const [asOfTx, setAsOfTx] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [response, setResponse] = useState<MemoryQueryResponse | null>(null);

  const sampleQuestions = [
    "What Python version does Server A use in production?",
    "What Python version did Server A use in production on January 15, 2026?",
    "Where is Alice's employer headquartered?",
    "What is Bob's favorite programming language?",
  ];

  async function handleAsk(e: React.FormEvent) {
    e.preventDefault();
    if (!question.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.queryMemory(token, {
        question: question.trim(),
        as_of_valid: asOfValid.trim() || null,
        as_of_transaction: asOfTx.trim() || null,
      });
      setResponse(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Query failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-6 space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">AI Memory Agent</h2>
            <p className="text-xs text-slate-400">
              Evidence-backed retrieval with bitemporal reasoning, multi-hop graph paths, and explicit abstention.
            </p>
          </div>
          <Bot className="w-5 h-5 text-indigo-400" />
        </div>

        <div className="flex flex-wrap gap-2">
          {sampleQuestions.map((q) => (
            <button
              key={q}
              type="button"
              onClick={() => setQuestion(q)}
              className="text-xs rounded-full border border-slate-700 bg-slate-950 px-3 py-1 text-slate-300 hover:border-indigo-500 hover:text-indigo-300"
            >
              {q}
            </button>
          ))}
        </div>

        <form onSubmit={handleAsk} className="space-y-3">
          <textarea
            rows={2}
            required
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask a current, historical, or multi-hop question..."
            className="w-full rounded-lg border border-slate-700 bg-slate-950 p-3 text-sm text-slate-100 focus:border-indigo-500 focus:outline-none"
          />

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <input
              type="text"
              value={asOfValid}
              onChange={(e) => setAsOfValid(e.target.value)}
              placeholder="Optional Valid Time (e.g. 2026-02-20)"
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
            />
            <input
              type="text"
              value={asOfTx}
              onChange={(e) => setAsOfTx(e.target.value)}
              placeholder="Optional Transaction Time (e.g. 2026-02-20)"
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
            />
          </div>

          {error && (
            <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-300">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 px-4 py-2 text-sm font-semibold text-white"
          >
            <Send className="w-4 h-4" />
            {loading ? "Retrieving & Verifying..." : "Query MemoryMesh"}
          </button>
        </form>
      </div>

      {response && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-mono uppercase tracking-wider text-indigo-300">
              Intent: {response.intent}
            </span>
            <span className="text-xs text-slate-400">
              Latency: {response.latency_ms} ms · LLM Calls: {response.llm_calls}
            </span>
          </div>

          <div
            className={`rounded-lg p-4 border text-sm ${
              response.abstained
                ? "border-amber-500/40 bg-amber-500/10 text-amber-200"
                : "border-emerald-500/30 bg-emerald-500/10 text-slate-100"
            }`}
          >
            {response.abstained && (
              <div className="flex items-center gap-2 font-semibold mb-1 text-amber-300">
                <ShieldAlert className="w-4 h-4" /> Explicit Evidence-Backed Abstention
              </div>
            )}
            <p>{response.answer}</p>
            {response.abstention_reason && (
              <p className="text-xs text-amber-300/80 mt-1">{response.abstention_reason}</p>
            )}
          </div>

          {response.graph_paths.length > 0 && (
            <div className="space-y-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Multi-Hop Reasoning Paths
              </h3>
              {response.graph_paths.map((path, idx) => (
                <div
                  key={idx}
                  className="rounded-lg border border-slate-800 bg-slate-950 p-3 text-xs text-slate-200 font-mono"
                >
                  {path.map((s) => `${s.source_entity} -[${s.predicate}]-> ${s.target_entity}`).join("  |  ")}
                </div>
              ))}
            </div>
          )}

          {response.supporting_claims.length > 0 && (
            <div className="space-y-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Supporting Claims ({response.supporting_claims.length})
              </h3>
              <div className="space-y-2">
                {response.supporting_claims.map((c) => (
                  <div
                    key={c.claim_id}
                    className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 flex flex-wrap items-center justify-between gap-2 text-xs"
                  >
                    <div>
                      <span className="font-semibold text-slate-100">{c.subject_name}</span>{" "}
                      <span className="font-mono text-indigo-300">{c.predicate}</span>{" "}
                      <span className="text-emerald-300">{c.object_value}</span>{" "}
                      <span className="text-slate-500">
                        {Object.keys(c.context).length ? JSON.stringify(c.context) : ""}
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="text-slate-400">Conf: {(c.confidence * 100).toFixed(0)}%</span>
                      <StatusBadge status={c.status} />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
