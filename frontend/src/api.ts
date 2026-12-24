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
