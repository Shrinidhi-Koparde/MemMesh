import React, { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Bot,
  Clock,
  FileCheck2,
  LogOut,
  Network,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { api } from "./api/client";
import type { TokenResponse, User } from "./types/memory";
import { AuthPanel } from "./components/AuthPanel";
import { SystemOverview } from "./components/SystemOverview";
import { MemoryStudio } from "./components/MemoryStudio";
import { ConflictIntelligence } from "./components/ConflictIntelligence";
import { MemoryGraph } from "./components/MemoryGraph";
import { TemporalExplorer } from "./components/TemporalExplorer";
import { ProvenanceExplorer } from "./components/ProvenanceExplorer";
import { MemoryAgent } from "./components/MemoryAgent";

type TabId =
  | "overview"
  | "studio"
  | "conflicts"
  | "graph"
  | "temporal"
  | "provenance"
  | "agent";

const TOKEN_STORAGE_KEY = "memorymesh_token";

export function App() {
  const [token, setToken] = useState<string | null>(() => sessionStorage.getItem(TOKEN_STORAGE_KEY));
  const [user, setUser] = useState<User | null>(null);
  const [authChecking, setAuthChecking] = useState<boolean>(Boolean(token));
  const [activeTab, setActiveTab] = useState<TabId>("overview");
  const [refreshNonce, setRefreshNonce] = useState(0);

  useEffect(() => {
    if (!token) {
      setAuthChecking(false);
      return;
    }
    let cancelled = false;
    void (async () => {
      try {
        const me = await api.me(token);
        if (!cancelled) setUser(me);
      } catch {
        if (!cancelled) {
          sessionStorage.removeItem(TOKEN_STORAGE_KEY);
          setToken(null);
          setUser(null);
        }
      } finally {
        if (!cancelled) setAuthChecking(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [token]);

  function handleAuthenticated(auth: TokenResponse) {
    sessionStorage.setItem(TOKEN_STORAGE_KEY, auth.access_token);
    setToken(auth.access_token);
    setUser(auth.user);
  }

  function handleLogout() {
    sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    setToken(null);
    setUser(null);
  }

  if (authChecking) {
    return (
      <div className="min-h-screen bg-slate-950 flex items-center justify-center text-sm text-slate-400">
        Verifying session...
      </div>
    );
  }

  if (!token || !user) {
    return <AuthPanel onAuthenticated={handleAuthenticated} />;
  }

  const navItems: Array<{ id: TabId; label: string; icon: React.ElementType }> = [
    { id: "overview", label: "System Overview", icon: Activity },
    { id: "studio", label: "Memory Studio", icon: Sparkles },
    { id: "conflicts", label: "Conflict Intelligence", icon: AlertTriangle },
    { id: "graph", label: "Memory Graph", icon: Network },
    { id: "temporal", label: "Temporal Explorer", icon: Clock },
    { id: "provenance", label: "Provenance Explorer", icon: FileCheck2 },
    { id: "agent", label: "AI Memory Agent", icon: Bot },
  ];

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col lg:flex-row">
      <aside className="w-full lg:w-64 border-b lg:border-b-0 lg:border-r border-slate-800 bg-slate-900/60 p-4 flex flex-col justify-between shrink-0">
        <div>
          <div className="flex items-center gap-2.5 px-2 py-2 mb-6">
            <div className="h-9 w-9 rounded-xl bg-indigo-600/20 border border-indigo-500/40 flex items-center justify-center text-indigo-400">
              <ShieldCheck className="w-5 h-5" />
            </div>
            <div>
              <div className="text-base font-bold tracking-tight">MemoryMesh</div>
              <div className="text-[11px] text-slate-400">Bitemporal Memory Engine</div>
            </div>
          </div>

          <nav className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-1 gap-1.5" aria-label="Main Navigation">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setActiveTab(item.id)}
                  className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-xs font-medium transition text-left ${
                    active
                      ? "bg-indigo-600 text-white shadow-sm"
                      : "text-slate-300 hover:bg-slate-800/80 hover:text-white"
                  }`}
                >
                  <Icon className="w-4 h-4 shrink-0" />
                  <span className="truncate">{item.label}</span>
                </button>
              );
            })}
          </nav>
        </div>

        <div className="mt-6 pt-4 border-t border-slate-800 flex items-center justify-between gap-2 px-2">
          <div className="min-w-0">
            <div className="text-xs font-semibold text-slate-200 truncate">{user.username}</div>
            <div className="text-[11px] text-slate-400 truncate">role: {user.role}</div>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            title="Sign out"
            className="rounded-lg border border-slate-700 bg-slate-950 p-2 text-slate-300 hover:text-white hover:border-slate-500"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </aside>

      <main className="flex-1 p-5 lg:p-8 max-w-6xl w-full mx-auto">
        {activeTab === "overview" && <SystemOverview key={`ov-${refreshNonce}`} token={token} />}
        {activeTab === "studio" && (
          <MemoryStudio token={token} onMutated={() => setRefreshNonce((n) => n + 1)} />
        )}
        {activeTab === "conflicts" && (
          <ConflictIntelligence
            key={`cf-${refreshNonce}`}
            token={token}
            onMutated={() => setRefreshNonce((n) => n + 1)}
          />
        )}
        {activeTab === "graph" && <MemoryGraph key={`gr-${refreshNonce}`} token={token} />}
        {activeTab === "temporal" && <TemporalExplorer key={`tm-${refreshNonce}`} token={token} />}
        {activeTab === "provenance" && <ProvenanceExplorer key={`pr-${refreshNonce}`} token={token} />}
        {activeTab === "agent" && <MemoryAgent token={token} />}
      </main>
    </div>
  );
}

export default App;
