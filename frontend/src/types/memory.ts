export interface User {
  user_id: string;
  email: string;
  username: string;
  role: "user" | "reviewer" | "admin";
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface Provenance {
  source_id: string;
  source_type: string;
  source_reference: string | null;
  original_content: string;
  source_reliability: number;
  extraction_confidence: number;
  combined_confidence: number;
  verification_status: string;
  created_at: string;
}

export interface Claim {
  claim_id: string;
  subject_id: string;
  subject_name: string;
  subject_type: string;
  predicate: string;
  object_value: string;
  object_entity_id: string | null;
  context: Record<string, string>;
  valid_from: string | null;
  valid_to: string | null;
  recorded_at: string;
  invalidated_at: string | null;
  extraction_confidence: number;
  confidence: number;
  verification_status: string;
  status: "active" | "superseded" | "historical" | "flagged" | "rejected";
  decision: "ADD" | "UPDATE" | "SUPERSEDE" | "COEXIST" | "REJECT" | "FLAG";
  decision_reason: string;
  supersedes_claim_id: string | null;
  created_at: string;
  provenance: Provenance | null;
}

export interface EntityResolutionTrace {
  input_name: string;
  resolved_entity_id: string;
  canonical_name: string;
  entity_type: string;
  method: string;
  confidence: number;
  created_new: boolean;
  reason: string;
}

export interface IngestionItemResult {
  claim: Claim | null;
  decision: "ADD" | "UPDATE" | "SUPERSEDE" | "COEXIST" | "REJECT" | "FLAG";
  reason: string;
  conflict_id: string | null;
  affected_claim_id: string | null;
  entity_resolution: EntityResolutionTrace | null;
}

export interface MemoryAddResponse {
  source_id: string;
  results: IngestionItemResult[];
  needs_clarification: boolean;
  clarification_reason: string | null;
  processing_ms: number;
  llm_calls: number;
}

export interface GraphPathStep {
  source_entity: string;
  predicate: string;
  target_entity: string;
  claim_id: string;
  valid_from: string | null;
  valid_to: string | null;
  status: string;
}

export interface MemoryQueryResponse {
  question: string;
  intent: string;
  answer: string;
  abstained: boolean;
  abstention_reason: string | null;
  confidence: number;
  supporting_claims: Claim[];
  graph_paths: GraphPathStep[][];
  as_of_valid: string | null;
  as_of_transaction: string | null;
  latency_ms: number;
  llm_calls: number;
}

export interface Conflict {
  conflict_id: string;
  conflict_type: string;
  resolution_status: string;
  resolution_reason: string;
  created_at: string;
  resolved_at: string | null;
  claim_a: Claim;
  claim_b: Claim;
}

export interface MemoryEvent {
  event_id: string;
  claim_id: string;
  event_type: string;
  previous_state: Record<string, unknown> | null;
  new_state: Record<string, unknown>;
  reason: string;
  timestamp: string;
}

export interface Entity {
  entity_id: string;
  canonical_name: string;
  normalized_name: string;
  entity_type: string;
  aliases: string[];
  created_at: string;
  updated_at: string;
}

export interface GraphResponse {
  root_entity_id: string;
  depth: number;
  nodes: Array<{
    id: string;
    label: string;
    entity_type: string;
    is_seed: boolean;
  }>;
  edges: Array<{
    id: string;
    source: string;
    target: string;
    label: string;
    claim_id: string;
    status: string;
    valid_from: string | null;
    valid_to: string | null;
  }>;
  supporting_claims: Claim[];
}

export interface SystemMetrics {
  total_entities: number;
  total_claims: number;
  current_claims: number;
  historical_claims: number;
  flagged_claims: number;
  conflicts_detected: number;
  unresolved_conflicts: number;
  successful_retrievals: number;
  avg_processing_latency_ms: number;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}
