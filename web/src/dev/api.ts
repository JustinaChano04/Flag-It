// The developer trace API (/dev/*). Not a contract: these types are written by hand and change with the page.
import { API_BASE } from "../api/client";

export type Row = Record<string, unknown>;

export type TraceEvent = { id: string; kind: string; at: string; data: Row };

export type RunTrace = { run: Row; snapshot: Row | null; flags: Row[]; agent_verdicts: Row[]; reviews: Row[] };

export type Trace = {
  txn_id: string;
  stage: string;
  created_at: string;
  intake: { txn: Row; raw: Row | null };
  understand: { normalized: Row[]; categories: Row[]; anomalies: Row[] };
  receipts: { file: Row; extractions: Row[] }[];
  runs: RunTrace[];
  events: TraceEvent[];
  events_available: boolean;
};

export type RecentItem = {
  txn_id: string;
  created_at: string;
  merchant_name: string | null;
  amount: string | null;
  source: string | null;
  external_id: string | null;
  source_file: string | null;
  route: string | null;
  runs: number;
  stage: string;
};

export type Rejected = { at: string; index: number; external_id: string | null; errors: { field: string; message: string }[] };

async function get<T>(path: string): Promise<T> {
  const response = await fetch(API_BASE + path);
  if (!response.ok) throw new Error(`${path}: ${response.status}`);
  return (await response.json()) as T;
}

export const devStatus = () => get<{ dev_tools: boolean; events: boolean }>("/dev/status");
export const recentTransactions = () => get<{ items: RecentItem[] }>("/dev/transactions");
export const traceOf = (txnId: string) => get<Trace>(`/dev/transactions/${encodeURIComponent(txnId)}/trace`);
export const rejectedItems = () => get<{ items: Rejected[]; events_available: boolean }>("/dev/rejected");
