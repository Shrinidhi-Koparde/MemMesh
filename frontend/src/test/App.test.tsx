import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import App from "../App";

// Mock React Flow resize observer & canvas requirements in jsdom
class ResizeObserverMock {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver = ResizeObserverMock as unknown as typeof ResizeObserver;

describe("MemoryMesh Frontend", () => {
  beforeEach(() => {
    sessionStorage.clear();
    vi.restoreAllMocks();
  });

  it("renders authentication screen when unauthenticated and logs in", async () => {
    const fetchMock = vi.fn(async (url: string) => {
      if (url.endsWith("/api/auth/login")) {
        return new Response(
          JSON.stringify({
            access_token: "jwt-token-123",
            token_type: "bearer",
            user: {
              user_id: "u1",
              email: "alice@example.com",
              username: "alice",
              role: "user",
              is_active: true,
              created_at: "2026-12-02T00:00:00Z",
            },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      if (url.endsWith("/api/auth/me")) {
        return new Response(
          JSON.stringify({
            user_id: "u1",
            email: "alice@example.com",
            username: "alice",
            role: "user",
            is_active: true,
            created_at: "2026-12-02T00:00:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      if (url.endsWith("/api/memory/metrics")) {
        return new Response(
          JSON.stringify({
            total_entities: 3,
            total_claims: 4,
            current_claims: 3,
            historical_claims: 1,
            flagged_claims: 0,
            conflicts_detected: 1,
            unresolved_conflicts: 0,
            successful_retrievals: 2,
            avg_processing_latency_ms: 4.5,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      return new Response(JSON.stringify({ items: [], total: 0, limit: 50, offset: 0 }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);
    expect(screen.getByText(/Conflict-Aware Bitemporal AI Memory/i)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/Email or Username/i), {
      target: { value: "alice@example.com" },
    });
    fireEvent.change(screen.getByLabelText(/Password/i), {
      target: { value: "StrongPass123!" },
    });
    const signInButtons = screen.getAllByRole("button", { name: /Sign In/i });
    fireEvent.click(signInButtons[signInButtons.length - 1]);

    await waitFor(() => {
      expect(screen.getByText(/System Telemetry Overview/i)).toBeInTheDocument();
    });
    expect(screen.getByText("4.5 ms")).toBeInTheDocument();
  });

  it("submits memory in Memory Studio, displays conflicts, history, and graph", async () => {
    sessionStorage.setItem("memorymesh_token", "jwt-token-123");

    const fetchMock = vi.fn(async (url: string) => {
      if (url.endsWith("/api/auth/me")) {
        return new Response(
          JSON.stringify({
            user_id: "u1",
            email: "alice@example.com",
            username: "alice",
            role: "user",
            is_active: true,
            created_at: "2026-12-02T00:00:00Z",
          }),
          { status: 200 },
        );
      }
      if (url.endsWith("/api/memory/metrics")) {
        return new Response(
          JSON.stringify({
            total_entities: 2,
            total_claims: 2,
            current_claims: 1,
            historical_claims: 1,
            flagged_claims: 1,
            conflicts_detected: 1,
            unresolved_conflicts: 1,
            successful_retrievals: 1,
            avg_processing_latency_ms: 3.1,
          }),
          { status: 200 },
        );
      }
      if (url.endsWith("/api/memory/add")) {
        return new Response(
          JSON.stringify({
            source_id: "s1",
            needs_clarification: false,
            clarification_reason: null,
            processing_ms: 4.2,
            llm_calls: 0,
            results: [
              {
                decision: "SUPERSEDE",
                reason: "Confirmed transition supersedes prior value.",
                conflict_id: "cf1",
                affected_claim_id: "c0",
                entity_resolution: {
                  input_name: "Server A",
                  resolved_entity_id: "e1",
                  canonical_name: "Server A",
                  entity_type: "system",
                  method: "normalized_name",
                  confidence: 0.98,
                  created_new: false,
                  reason: "Matched existing entity",
                },
                claim: {
                  claim_id: "c1",
                  subject_id: "e1",
                  subject_name: "Server A",
                  subject_type: "system",
                  predicate: "uses_python",
                  object_value: "3.12",
                  object_entity_id: null,
                  context: { environment: "production" },
                  valid_from: "2026-02-15T00:00:00Z",
                  valid_to: null,
                  recorded_at: "2026-03-01T00:00:00Z",
                  invalidated_at: null,
                  extraction_confidence: 0.95,
                  confidence: 0.87,
                  verification_status: "unverified",
                  status: "active",
                  decision: "SUPERSEDE",
                  decision_reason: "Confirmed transition",
                  supersedes_claim_id: "c0",
                  created_at: "2026-03-01T00:00:00Z",
                  provenance: {
                    source_id: "s1",
                    source_type: "user",
                    source_reference: null,
                    original_content: "Server A migrated to Python 3.12",
                    source_reliability: 0.78,
                    extraction_confidence: 0.95,
                    combined_confidence: 0.87,
                    verification_status: "unverified",
                    created_at: "2026-03-01T00:00:00Z",
                  },
                },
              },
            ],
          }),
          { status: 201 },
        );
      }
      if (url.includes("/api/memory/conflicts")) {
        return new Response(
          JSON.stringify({
            total: 1,
            limit: 50,
            offset: 0,
            items: [
              {
                conflict_id: "cf1",
                conflict_type: "direct_contradiction",
                resolution_status: "unresolved",
                resolution_reason: "3.12 vs 3.11 in production",
                created_at: "2026-03-01T00:00:00Z",
                resolved_at: null,
                claim_a: {
                  claim_id: "c1",
                  subject_id: "e1",
                  subject_name: "Server A",
                  subject_type: "system",
                  predicate: "uses_python",
                  object_value: "3.12",
                  object_entity_id: null,
                  context: { environment: "production" },
                  valid_from: null,
                  valid_to: null,
                  recorded_at: "2026-03-01T00:00:00Z",
                  invalidated_at: null,
                  extraction_confidence: 0.95,
                  confidence: 0.87,
                  verification_status: "unverified",
                  status: "active",
                  decision: "ADD",
                  decision_reason: "Initial",
                  supersedes_claim_id: null,
                  created_at: "2026-03-01T00:00:00Z",
                  provenance: null,
                },
                claim_b: {
                  claim_id: "c2",
                  subject_id: "e1",
                  subject_name: "Server A",
                  subject_type: "system",
                  predicate: "uses_python",
                  object_value: "3.11",
                  object_entity_id: null,
                  context: { environment: "production" },
                  valid_from: null,
                  valid_to: null,
                  recorded_at: "2026-03-01T00:00:00Z",
                  invalidated_at: null,
                  extraction_confidence: 0.95,
                  confidence: 0.87,
                  verification_status: "disputed",
                  status: "flagged",
                  decision: "FLAG",
                  decision_reason: "Contradiction",
                  supersedes_claim_id: null,
                  created_at: "2026-03-01T00:00:00Z",
                  provenance: null,
                },
              },
            ],
          }),
          { status: 200 },
        );
      }
      if (url.includes("/api/memory/entities")) {
        return new Response(
          JSON.stringify({
            total: 1,
            limit: 100,
            offset: 0,
            items: [
              {
                entity_id: "e1",
                canonical_name: "Alice",
                normalized_name: "alice",
                entity_type: "person",
                aliases: [],
                created_at: "2026-03-01T00:00:00Z",
                updated_at: "2026-03-01T00:00:00Z",
              },
            ],
          }),
          { status: 200 },
        );
      }
      if (url.includes("/api/memory/graph/")) {
        return new Response(
          JSON.stringify({
            root_entity_id: "e1",
            depth: 2,
            nodes: [
              { id: "e1", label: "Alice", entity_type: "person", is_seed: true },
              { id: "e2", label: "Acme", entity_type: "organization", is_seed: false },
            ],
            edges: [
              {
                id: "edge1",
                source: "e1",
                target: "e2",
                label: "works_at",
                claim_id: "c9",
                status: "active",
                valid_from: null,
                valid_to: null,
              },
            ],
            supporting_claims: [],
          }),
          { status: 200 },
        );
      }
      if (url.includes("/api/memory/claims")) {
        return new Response(
          JSON.stringify({
            total: 1,
            limit: 100,
            offset: 0,
            items: [
              {
                claim_id: "c1",
                subject_id: "e1",
                subject_name: "Server A",
                subject_type: "system",
                predicate: "uses_python",
                object_value: "3.12",
                object_entity_id: null,
                context: { environment: "production" },
                valid_from: "2026-02-15T00:00:00Z",
                valid_to: null,
                recorded_at: "2026-03-01T00:00:00Z",
                invalidated_at: null,
                extraction_confidence: 0.95,
                confidence: 0.87,
                verification_status: "unverified",
                status: "active",
                decision: "SUPERSEDE",
                decision_reason: "Confirmed transition",
                supersedes_claim_id: null,
                created_at: "2026-03-01T00:00:00Z",
                provenance: null,
              },
            ],
          }),
          { status: 200 },
        );
      }
      return new Response(JSON.stringify([]), { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);
    await waitFor(() => screen.getByText(/System Telemetry Overview/i));

    // Memory Studio submission
    fireEvent.click(screen.getByRole("button", { name: /Memory Studio/i }));
    fireEvent.change(screen.getByLabelText(/Natural-Language Memory Statement/i), {
      target: { value: "Server A migrated to Python 3.12 in production on February 15, 2026." },
    });
    fireEvent.click(screen.getByRole("button", { name: /Ingest & Evaluate Conflict/i }));
    await waitFor(() => {
      expect(screen.getByText("SUPERSEDE")).toBeInTheDocument();
    });

    // Conflict Intelligence display
    fireEvent.click(screen.getByRole("button", { name: /Conflict Intelligence/i }));
    await waitFor(() => {
      expect(screen.getByText(/3.12 vs 3.11 in production/i)).toBeInTheDocument();
    });

    // Temporal Explorer display
    fireEvent.click(screen.getByRole("button", { name: /Temporal Explorer/i }));
    await waitFor(() => {
      expect(screen.getByText(/Bitemporal Memory Explorer/i)).toBeInTheDocument();
    });

    // Memory Graph display
    fireEvent.click(screen.getByRole("button", { name: /Memory Graph/i }));
    await waitFor(() => {
      expect(screen.getByText(/Interactive Memory Graph/i)).toBeInTheDocument();
    });
  });

  it("displays useful error message when API returns an error", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(JSON.stringify({ detail: "Invalid credentials." }), { status: 401 }),
      ),
    );

    render(<App />);
    fireEvent.change(screen.getByLabelText(/Email or Username/i), {
      target: { value: "bad@example.com" },
    });
    fireEvent.change(screen.getByLabelText(/Password/i), {
      target: { value: "WrongPassword123!" },
    });
    const signInButtons = screen.getAllByRole("button", { name: /Sign In/i });
    fireEvent.click(signInButtons[signInButtons.length - 1]);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Invalid credentials.");
    });
  });

  it("renders user-generated strings safely without XSS script injection", async () => {
    sessionStorage.setItem("memorymesh_token", "jwt-token-123");
    const xssPayload = "<script>window.__xss=true</script>";
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url.endsWith("/api/auth/me")) {
          return new Response(
            JSON.stringify({
              user_id: "u1",
              email: "alice@example.com",
              username: xssPayload,
              role: "user",
              is_active: true,
              created_at: "2026-12-02T00:00:00Z",
            }),
            { status: 200 },
          );
        }
        return new Response(
          JSON.stringify({
            total_entities: 0,
            total_claims: 0,
            current_claims: 0,
            historical_claims: 0,
            flagged_claims: 0,
            conflicts_detected: 0,
            unresolved_conflicts: 0,
            successful_retrievals: 0,
            avg_processing_latency_ms: 0,
          }),
          { status: 200 },
        );
      }),
    );

    const { container } = render(<App />);
    await waitFor(() => {
      expect(screen.getByText(xssPayload)).toBeInTheDocument();
    });
    expect(container.querySelectorAll("script").length).toBe(0);
  });
});
