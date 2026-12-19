export type Locale = "zh" | "en";
export type Status = "match" | "clarify" | "conflict" | "unlisted";
export type Decision = "open" | "accepted" | "held";
export type Field =
  | "family"
  | "diameter"
  | "length"
  | "grade"
  | "pitch"
  | "standard"
  | "finish"
  | "thread";
export type Family =
  "socket" | "hex" | "button" | "countersunk" | "nut" | "washer";
export type Pair = (zh: string, en: string) => string;
export interface Source {
  description: string;
  source: string;
  row: number;
}
export interface Product extends Source {
  sku: string;
}
export interface RequestLine extends Source {
  line: string;
  quantity: number | null;
}
export interface Batch {
  title: string;
  lines: RequestLine[];
  catalog: Product[];
}
export type Specs = Record<Field, string | null> & {
  family: Family | null;
  notes: string[];
};
export interface Check {
  field: Field;
  requested: string | null;
  catalog: string | null;
  state: "same" | "different" | "missing" | "extra";
}
export interface Candidate {
  product: Product;
  specs: Specs;
  checks: Check[];
  lexical_rank: number;
  semantic_rank: number | null;
  retrieval_rank: number;
  compatible: boolean;
}
export interface Result {
  request: RequestLine;
  specs: Specs;
  status: Status;
  reasons: string[];
  candidates: Candidate[];
  viable: number;
  trace: { tool: string; detail: Record<string, number | string | string[]> }[];
  question: string;
  decision: Decision;
  note: string;
  selected: string | null;
  version: number;
}
export interface Review {
  line: string;
  at: string;
  decision: Decision;
  note: string;
  version: number;
  sku: string | null;
}
export interface RecordData {
  id: string;
  title: string;
  createdAt: string;
  engine: "hybrid" | "lexical";
  catalog: Product[];
  results: Result[];
  history: Review[];
  draft: string;
}
export interface Summary {
  id: string;
  title: string;
  createdAt: string;
  engine: string;
  lines: number;
  products: number;
  counts: Partial<Record<Status, number>>;
  reviewed: number;
}
export interface Page {
  items: Summary[];
  total: number;
  page: number;
  pageSize: number;
}
export interface Answer {
  summary: string;
  citations: number[];
  mode: "generated" | "planned" | "fallback" | "rules";
  facts: { id: number; text: string; source: string }[];
  trace: { tool: string; mode?: string; focus?: string }[];
}
export interface Health {
  version: string;
  modelConfigured: boolean;
  retrieval: "hybrid" | "lexical";
  limits: { catalog: number; lines: number; fileBytes: number };
}
export type DialogName =
  | "new"
  | "catalog"
  | "history"
  | "draft"
  | "chat"
  | "review"
  | "model"
  | "export"
  | null;
