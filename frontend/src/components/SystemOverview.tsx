import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Activity, AlertTriangle, Database, GitBranch, RefreshCw, SearchCheck } from "lucide-react";
import { api, ApiError } from "../api/client";
import type { SystemMetrics } from "../types/memory";

export function SystemOverview({ token }: { token: string }) {
  const [metrics, setMetrics] = useState<SystemMetrics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function loadMetrics() {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getMetrics(token);
      setMetrics(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load system metrics.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadMetrics();
  }, [token]);

  if (loading) {
    return <div className="text-sm text-slate-400 p-6">Loading real-time database metrics...</div>;
  }

  if (error || !metrics) {
    return (
      <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-300">
        {error || "Unable to fetch metrics."}
      </div>
    );
  }

  const statCards = [
    { label: "Total Entities", value: metrics.total_entities, icon: Database, color: "text-sky-400" },
    { label: "Total Claims", value: metrics.total_claims, icon: GitBranch, color: "text-indigo-400" },
    { label: "Current Claims", value: metrics.current_claims, icon: SearchCheck, color: "text-emerald-400" },
    { label: "Historical Claims", value: metrics.historical_claims, icon: Activity, color: "text-slate-300" },
    { label: "Conflicts Detected", value: metrics.conflicts_detected, icon: AlertTriangle, color: "text-amber-400" },
    { label: "Unresolved Conflicts", value: metrics.unresolved_conflicts, icon: AlertTriangle, color: "text-rose-400" },
    { label: "Successful Retrievals", value: metrics.successful_retrievals, icon: SearchCheck, color: "text-teal-400" },
    {
      label: "Avg Processing Latency",
      value: `${metrics.avg_processing_latency_ms} ms`,
      icon: Activity,
      color: "text-violet-400",
    },
  ];

  const barData = [
    { name: "Current", count: metrics.current_claims },
    { name: "Historical", count: metrics.historical_claims },
    { name: "Flagged", count: metrics.flagged_claims },
    { name: "Conflicts", count: metrics.conflicts_detected },
    { name: "Retrievals", count: metrics.successful_retrievals },
  ];

  const pieData = [
    { name: "Current Active", value: metrics.current_claims, color: "#10b981" },
    { name: "Historical / Superseded", value: metrics.historical_claims, color: "#6366f1" },
    { name: "Flagged", value: metrics.flagged_claims, color: "#f59e0b" },
  ].filter((d) => d.value > 0);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-slate-100">System Telemetry Overview</h2>
          <p className="text-xs text-slate-400">
            Live counters and latency computed directly from persistent database records.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadMetrics()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Refresh
        </button>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {statCards.map((card) => {
          const Icon = card.icon;
          return (
            <div
              key={card.label}
              className="rounded-xl border border-slate-800 bg-slate-900/70 p-4 flex flex-col justify-between"
            >
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>{card.label}</span>
                <Icon className={`w-4 h-4 ${card.color}`} />
              </div>
              <div className="mt-2 text-2xl font-bold text-slate-100">{card.value}</div>
            </div>
          );
        })}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
          <h3 className="text-sm font-medium text-slate-200 mb-4">Memory Lifecycle Distribution</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={barData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="name" stroke="#94a3b8" fontSize={12} />
                <YAxis stroke="#94a3b8" fontSize={12} allowDecimals={false} />
                <Tooltip
                  contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", color: "#f8fafc" }}
                />
                <Bar dataKey="count" fill="#6366f1" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
          <h3 className="text-sm font-medium text-slate-200 mb-4">Claim State Breakdown</h3>
          {pieData.length === 0 ? (
            <div className="h-64 flex items-center justify-center text-xs text-slate-500">
              Ingest memories in Memory Studio to populate claim breakdown analytics.
            </div>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={pieData}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    outerRadius={80}
                    label
                  >
                    {pieData.map((entry) => (
                      <Cell key={entry.name} fill={entry.color} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", color: "#f8fafc" }}
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
