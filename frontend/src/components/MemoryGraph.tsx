import { useEffect, useMemo, useState } from "react";
import { Background, Controls, MarkerType, ReactFlow, type Edge, type Node } from "@xyflow/react";
import { Network } from "lucide-react";
import { api, ApiError } from "../api/client";
import type { Entity, GraphResponse } from "../types/memory";
import { StatusBadge } from "./Badges";

export function MemoryGraph({ token }: { token: string }) {
  const [entities, setEntities] = useState<Entity[]>([]);
  const [selectedEntityId, setSelectedEntityId] = useState<string>("");
  const [depth, setDepth] = useState<number>(2);
  const [includeHistorical, setIncludeHistorical] = useState<boolean>(false);
  const [graphData, setGraphData] = useState<GraphResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void (async () => {
      try {
        const res = await api.listEntities(token);
        setEntities(res.items);
        if (res.items.length > 0 && !selectedEntityId) {
          setSelectedEntityId(res.items[0].entity_id);
        }
      } catch (err) {
        setError(err instanceof ApiError ? err.message : "Failed to load entities.");
      }
    })();
  }, [token]);

  useEffect(() => {
    if (!selectedEntityId) return;
    void (async () => {
      setLoading(true);
      setError(null);
      try {
        const data = await api.getGraph(token, selectedEntityId, depth, includeHistorical);
        setGraphData(data);
      } catch (err) {
        setError(err instanceof ApiError ? err.message : "Failed to load graph.");
      } finally {
        setLoading(false);
      }
    })();
  }, [token, selectedEntityId, depth, includeHistorical]);

  const { nodes, edges } = useMemo(() => {
    if (!graphData) return { nodes: [] as Node[], edges: [] as Edge[] };
    const radius = 210;
    const rfNodes: Node[] = graphData.nodes.map((n, idx) => {
      const angle = (2 * Math.PI * idx) / Math.max(1, graphData.nodes.length);
      return {
        id: n.id,
        position: n.is_seed
          ? { x: 260, y: 180 }
          : { x: 260 + Math.cos(angle) * radius, y: 180 + Math.sin(angle) * radius },
        data: { label: `${n.label} (${n.entity_type})` },
        style: {
          background: n.is_seed ? "#312e81" : "#0f172a",
          color: "#f8fafc",
          border: n.is_seed ? "2px solid #818cf8" : "1px solid #334155",
          borderRadius: 10,
          padding: "8px 14px",
          fontSize: 12,
          fontWeight: 600,
        },
      };
    });

    const rfEdges: Edge[] = graphData.edges.map((e) => ({
      id: e.id,
      source: e.source,
      target: e.target,
      label: e.label,
      animated: e.status === "active",
      markerEnd: { type: MarkerType.ArrowClosed, color: "#818cf8" },
      style: { stroke: e.status === "active" ? "#818cf8" : "#64748b", strokeWidth: 2 },
      labelStyle: { fill: "#cbd5e1", fontSize: 11, fontWeight: 600 },
      labelBgStyle: { fill: "#0f172a", fillOpacity: 0.9 },
    }));

    return { nodes: rfNodes, edges: rfEdges };
  }, [graphData]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-100">Interactive Memory Graph</h2>
          <p className="text-xs text-slate-400">
            Bounded multi-hop entity traversal with cycle prevention and claim-level evidence.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <select
            aria-label="Root Entity"
            value={selectedEntityId}
            onChange={(e) => setSelectedEntityId(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-100"
          >
            {entities.map((ent) => (
              <option key={ent.entity_id} value={ent.entity_id}>
                {ent.canonical_name} ({ent.entity_type})
              </option>
            ))}
          </select>

          <select
            aria-label="Traversal Depth"
            value={depth}
            onChange={(e) => setDepth(Number(e.target.value))}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-100"
          >
            <option value={1}>Depth 1</option>
            <option value={2}>Depth 2</option>
            <option value={3}>Depth 3</option>
          </select>

          <label className="inline-flex items-center gap-1.5 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={includeHistorical}
              onChange={(e) => setIncludeHistorical(e.target.checked)}
              className="rounded border-slate-600 bg-slate-900"
            />
            Include Historical
          </label>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      {entities.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-8 text-center text-sm text-slate-400">
          <Network className="w-8 h-8 text-slate-600 mx-auto mb-2" />
          No entities recorded yet. Ingest relational memories such as &ldquo;Alice works at Acme&rdquo; first.
        </div>
      ) : (
        <>
          <div className="h-[420px] rounded-xl border border-slate-800 bg-slate-950 overflow-hidden relative">
            {loading ? (
              <div className="h-full flex items-center justify-center text-sm text-slate-400">
                Traversing bounded subgraph...
              </div>
            ) : (
              <ReactFlow nodes={nodes} edges={edges} fitView>
                <Background color="#1e293b" gap={20} />
                <Controls />
              </ReactFlow>
            )}
          </div>

          {graphData && graphData.supporting_claims.length > 0 && (
            <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 space-y-2">
              <h3 className="text-sm font-medium text-slate-200">
                Supporting Evidence in Neighborhood ({graphData.supporting_claims.length})
              </h3>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                {graphData.supporting_claims.map((c) => (
                  <div
                    key={c.claim_id}
                    className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 flex items-center justify-between gap-2 text-xs"
                  >
                    <span className="text-slate-200">
                      {c.subject_name} <span className="font-mono text-indigo-300">{c.predicate}</span>{" "}
                      {c.object_value}
                    </span>
                    <StatusBadge status={c.status} />
                  </div>
                ))}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
