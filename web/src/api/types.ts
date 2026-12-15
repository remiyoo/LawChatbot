export type ChatMode = "auto" | "search";
export type MessageRole = "user" | "assistant";
export type ResponseMode = "retrieval_only" | "search_fallback" | "generated";
export type CompletionState = "completed" | "cancelled" | "failed";

export interface ResponseNotice {
  code: string;
  message: string;
}

export interface ResponseTrace {
  timings?: Record<string, number>;
  response_mode?: ResponseMode;
  reason?: string | null;
  notices?: ResponseNotice[];
  completion_state?: CompletionState;
  elapsed_ms?: number;
}

export interface ArticleSource {
  n: number;
  law_id: string;
  article_id: string;
  title: string;
  text: string;
  score: number;
  rank: number;
  law_year: number | null;
}

export type Citation = number;

export interface MessageRecord {
  id: string;
  role: MessageRole;
  content: string;
  mode?: ChatMode;
  route?: string | null;
  sources?: ArticleSource[];
  citations?: Citation[];
  rejected?: boolean;
  rejection_reason?: string | null;
  truncated?: boolean;
  trace?: ResponseTrace | null;
  error?: string;
  notices?: string[];
  statuses?: Array<{ step: string; state: string; elapsed_ms?: number }>;
  streaming?: boolean;
}

export interface ConversationSummary {
  id: string;
  title: string;
  mode: string;
  message_count?: number;
  created_at: string;
  updated_at: string;
}

export interface ConversationRecord extends ConversationSummary {
  messages: MessageRecord[];
}

export interface ModelFile {
  name: string;
  size_bytes: number;
}

export interface AppConfig {
  profile: string;
  model: string;
  gguf_file: ModelFile | null;
  corpus_label: string;
  snapshot_year: number;
  suggestions: string[];
}

export interface HealthStatus {
  status: string;
  index: string;
  llm: string;
  embed?: string;
  rerank?: string;
}

export interface StreamMeta {
  conversation_id: string;
  user_message_id: string;
  assistant_message_id: string;
}

export interface StreamFinal {
  answer: string;
  citations: Citation[];
  rejected: boolean;
  reason: string | null;
  truncated: boolean;
  timings: Record<string, number>;
  response_mode?: ResponseMode;
}
