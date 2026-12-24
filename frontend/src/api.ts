export type Status = "ready" | "warning" | "blocked";
export type Counts = { fixed: number; flagged: number; noted: number; rejected: number };

export type ImportSummary = {
  id: number;
  filename: string;
  status: "staged" | "committed" | "discarded";
  created_at: string;
  rows: number;
  houses: number;
  usable_on_arrival: number;
};

export type Outcome = {
  new_houses: number;
  updated_houses: number;
  unchanged_houses: number;
  changed_values: number;
  questions: number;
};

export type ValueChange = {
  address: string;
  city: string;
  field: string;
  old: string | null;
  new: string | null;
  reason: string;
};

export type ImportReport = {
  id: number;
  filename: string;
  status: ImportSummary["status"];
  created_at: string;
  committed_at: string | null;
  report: {
    rows: number;
    houses: number;
    rejected: number;
    duplicates: number;
    status: Record<Status, number>;
    questions: number;
    /** Each pair is [as it arrived, after cleaning]. */
    before_after: Record<"city_spellings" | "badly_formatted" | "gaps", [number, number]>;
    problems: ({ problem: string } & Counts)[];
    sources: { source: string; rows: number; score: number; previous_score: number | null }[];
  };
  result: Outcome | null;
  preview?: Outcome & { value_changes: ValueChange[] };
  same_file_as?: number | null;
};

const MAX_FILE_BYTES = 4 * 1024 * 1024;

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch {
    throw new Error("Couldn't reach the server. Check your connection and try again.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(
      typeof body?.detail === "string"
        ? body.detail
        : `Something went wrong on the server (error ${response.status}). Try again.`,
    );
  }
  return response.json();
}

export const listImports = () => request<ImportSummary[]>("/api/imports");
export const getImport = (id: number) => request<ImportReport>(`/api/imports/${id}`);
export const commitImport = (id: number) =>
  request<ImportReport>(`/api/imports/${id}/commit`, { method: "POST" });
export const discardImport = (id: number) =>
  request<ImportReport>(`/api/imports/${id}/discard`, { method: "POST" });

export async function uploadFile(file: File): Promise<{ id: number }> {
  if (file.size > MAX_FILE_BYTES) {
    throw new Error("The file is larger than 4 MB. Split it into smaller files.");
  }
  const body = new FormData();
  body.append("file", file);
  return request("/api/imports", { method: "POST", body });
}

export type Candidate = {
  value: string;
  note?: string;
  source?: string;
  row_number?: number;
  import_id?: number | null;
  listed_date?: string | null;
  warnings?: string[];
};

export type Question = {
  id: number;
  property_id: number;
  field: string;
  problem: string;
  message: string;
  blocks_export: boolean;
  candidates: Candidate[];
  suggested_value: string | null;
  suggestion_strength: "strong" | "weak" | "none";
  suggestion_reason: string | null;
  address: string;
  city: string;
  state: string;
  current_value: string | null;
};

export type HouseRecord = {
  id: number;
  import_id: number;
  row_number: number;
  source: string;
  filename: string;
  data: Record<string, string>;
};

export type House = {
  id: number;
  export_status: Status;
  human_fields: string[];
  values: Record<string, string | null>;
  records: HouseRecord[];
  history: {
    id: number;
    field: string;
    old_value: string | null;
    new_value: string | null;
    actor_type: "rule" | "person";
    actor: string;
    reason: string;
    created_at: string;
    import_id: number | null;
  }[];
  questions: {
    id: number;
    field: string;
    problem: string;
    message: string;
    status: "open" | "approved" | "edited" | "rejected";
    decided_value: string | null;
    decided_by: string | null;
    decided_at: string | null;
  }[];
};

export type Answer = { property_id: number; status: string; value: string | null };

export const listQuestions = () => request<Question[]>("/api/reviews");
export const getHouse = (id: number) => request<House>(`/api/properties/${id}`);
export const reopenQuestion = (id: number) =>
  request<{ id: number }>(`/api/reviews/${id}/reopen`, { method: "POST" });
export const answerQuestion = (
  id: number,
  answer: { value: string | null; reviewer: string; note: string },
) =>
  request<Answer>(`/api/reviews/${id}/decision`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(answer),
  });

export type HouseRow = {
  id: number;
  address: string;
  city: string;
  state: string;
  zip: string | null;
  beds: number | null;
  baths: string | null;
  sqft: number | null;
  list_price: string | null;
  export_status: Status;
};

export type HouseList = {
  files: number;
  counts: Record<Status, number>;
  total: number;
  page_size: number;
  houses: HouseRow[];
};

export const listHouses = (status: Status | "", search: string, page: number) =>
  request<HouseList>(
    `/api/properties?${new URLSearchParams({ status, search, page: String(page) })}`,
  );

export type Opinion = {
  choice: string;
  confidence: "low" | "medium" | "high";
  reasons: string[];
  next_step: string;
  model: string;
};

export type PairHouse = Record<string, string | null> & { address: string; city: string };

export type DuplicatePair = {
  id: number;
  first_id: number;
  second_id: number;
  why: string;
  ai_verdict: "same_house" | "different_houses" | "unsure" | null;
  ai_confidence: string | null;
  ai_reason: string | null;
  first: PairHouse;
  second: PairHouse;
};

export const askOpinion = (questionId: number) =>
  request<Opinion>(`/api/reviews/${questionId}/opinion`, { method: "POST" });
export const listDuplicates = () => request<DuplicatePair[]>("/api/duplicates");
export const askAboutDuplicates = () =>
  request<DuplicatePair[]>("/api/duplicates/ask", { method: "POST" });
/** The house whose address to keep, "unsure" which one is right, or "separate" houses. */
export type PairChoice = number | "unsure" | "separate";
export const decideDuplicate = (id: number, choice: PairChoice, reviewer: string) =>
  request<{ property_id: number | null }>(`/api/duplicates/${id}/decision`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      keep_id: typeof choice === "number" ? choice : null,
      address_unsure: choice === "unsure",
      reviewer,
    }),
  });
