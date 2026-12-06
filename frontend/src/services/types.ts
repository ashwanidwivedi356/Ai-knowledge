export interface Organization {
  id: string;
  name: string;
  created_at: string;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_at: string;
  user: User;
  organization: Organization;
}

export interface DocumentItem {
  id: string;
  filename: string;
  size_bytes: number;
  page_count: number;
  chunk_count: number;
  status: string;
  error_message: string | null;
  embedding_model: string;
  created_at: string;
  updated_at: string;
}

export interface DocumentList {
  documents: DocumentItem[];
  limits: { max_documents: number; max_pages_per_pdf: number; max_pdf_size_mb: number };
  document_count: number;
  remaining_slots: number;
  current_embedding_model: string;
  stale_documents: number;
}

export interface AssistantInfo {
  id: string;
  name: string;
  welcome_message: string;
  token: string;
  is_active: boolean;
  token_created_at: string;
  assistant_url: string;
  embed_code: string;
  script_embed_code: string;
}

export interface RecentQuestion {
  id: string;
  question: string;
  status: string;
  question_type: string | null;
  verdict: string | null;
  latency_ms: number;
  created_at: string;
}

export interface AnalyticsOverview {
  total_questions: number;
  answered: number;
  no_answer: number;
  needs_review: number;
  errors: number;
  decisions_executed: number;
  by_question_type: Record<string, number>;
  document_count: number;
  recent_questions: RecentQuestion[];
}

export interface Reference {
  document_name: string;
  page_number: number;
  citation: string;
  snippet: string;
}

export interface ConditionResult {
  id: string;
  category: string | null;
  requirement: string;
  user_value: string | number | boolean | null;
  outcome: "TRUE" | "FALSE" | "UNKNOWN" | "ERROR";
  explanation: string;
  source: string | null;
}

export interface DecisionResult {
  verdict: string;
  target_category: string | null;
  summary: string;
  conditions: ConditionResult[];
  choice: { options: string[]; selected: string | null; rationale: string } | null;
  scores: { category: string; support_score: number; confidence: number; band: string }[];
  missing_information: string[];
  requires_human_review: boolean;
  parallel_tasks: number;
}

export interface PipelineStep {
  step: string;
  component: "llm" | "system1" | "retrieval" | "application";
  duration_ms: number;
  detail: string;
}

export interface AskResponse {
  question_id: string;
  status: "answered" | "no_answer" | "needs_review";
  answer: string;
  question_type: string | null;
  references: Reference[];
  decision: DecisionResult | null;
  pipeline: PipelineStep[];
  degraded: boolean;
}

export interface PublicAssistant {
  name: string;
  organization_name: string;
  welcome_message: string;
}
