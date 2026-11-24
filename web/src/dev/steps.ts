// Turn a trace into the steps the page draws. Pure functions, so they are tested without a browser.
import type { Row, RunTrace, Trace, TraceEvent } from "./api";

export type Status = "done" | "running" | "retrying" | "failed" | "waiting" | "skipped";

export type Step = {
  key: string;
  title: string;
  status: Status;
  summary: string;
  events: TraceEvent[];
  data: { label: string; value: unknown }[];
};

const isJob = (e: TraceEvent) => e.kind.startsWith("job.") && e.kind !== "job.queued";
const str = (v: unknown) => (v === null || v === undefined ? "" : String(v));

/** The events of one job, chosen by name and optionally by a payload field. */
export function jobEvents(events: TraceEvent[], job: string, match?: (payload: Row) => boolean): TraceEvent[] {
  return events.filter((e) => {
    if (e.data.job !== job) return false;
    if (!match) return true;
    const payload = (e.data.payload ?? {}) as Row;
    return e.kind === "job.queued" || match(payload);
  });
}

/** The job's state from its last lifecycle event, or `fallback` when it has none (events expired or off). */
export function jobStatus(events: TraceEvent[], fallback: Status): Status {
  const last = [...events].reverse().find(isJob);
  if (!last) return fallback;
  if (last.kind === "job.started") return "running";
  if (last.kind === "job.retry") return "retrying";
  if (last.kind === "job.failed") return "failed";
  return fallback === "waiting" ? "done" : fallback;
}

function countBy(rows: Row[], field: string): string {
  const counts = new Map<string, number>();
  for (const row of rows) counts.set(str(row[field]), (counts.get(str(row[field])) ?? 0) + 1);
  return [...counts].map(([k, n]) => `${n} ${k}`).join(", ");
}

export function sharedSteps(trace: Trace): Step[] {
  const { raw } = trace.intake;
  const { normalized, categories, anomalies } = trace.understand;
  const origin = raw?.source_file ? `${raw.source_file}:${raw.source_line_no}` : `${str(raw?.source)} / ${str(raw?.external_id)}`;
  const understand = jobEvents(trace.events, "understand");
  const category = categories.at(-1);
  const anomaly = anomalies.at(-1);
  const steps: Step[] = [
    {
      key: "intake",
      title: "Intake and normalize",
      status: "done",
      summary: `${origin} → ${str(normalized.at(-1)?.merchant_norm)} ${str(normalized.at(-1)?.amount)}`,
      events: trace.events.filter((e) => e.kind.startsWith("intake.")),
      data: [
        { label: "raw_transaction", value: raw },
        { label: "normalized_transaction", value: normalized },
      ],
    },
    {
      key: "understand",
      title: "Understand (categorize, anomaly)",
      status: jobStatus(understand, category ? "done" : "waiting"),
      summary: category
        ? `${str(category.category)} (${str(category.method)}) · anomaly ${str(anomaly?.status)}${anomaly?.score != null ? ` ${Number(anomaly.score).toFixed(2)}` : ""}`
        : "",
      events: understand,
      data: [
        { label: "category_result", value: categories },
        { label: "anomaly_result", value: anomalies },
      ],
    },
  ];
  for (const { file, extractions } of trace.receipts) {
    const id = str(file.receipt_id);
    const read = jobEvents(trace.events, "read_receipt", (p) => p.receipt_id === id);
    const extraction = extractions.at(-1);
    steps.push({
      key: `receipt-${id}`,
      title: "Receipt",
      status: jobStatus(read, extraction ? "done" : "waiting"),
      summary: extraction ? `${str(extraction.match_status)} · total ${str(extraction.total)} · ${str(extraction.reader_model)}` : `${str(file.content_type)}, not read yet`,
      events: [...trace.events.filter((e) => e.kind === "receipt.uploaded" && e.data.receipt_id === id), ...read],
      data: [
        { label: "receipt_file", value: file },
        { label: "receipt_extraction", value: extractions },
      ],
    });
  }
  return steps;
}

export function runSteps(trace: Trace, entry: RunTrace): Step[] {
  const { run, snapshot, flags, agent_verdicts, reviews } = entry;
  const id = str(run.decision_id);
  const byRules = run.decided_by === "rules";
  const decide = jobEvents(trace.events, "decide", (p) => p.trigger === run.trigger);
  const investigate = jobEvents(trace.events, "investigate", (p) => p.decision_id === id);
  const sweep = trace.events.filter((e) => e.kind.startsWith("sweep.") && e.data.decision_id === id);
  const p = run.screener_probability;
  const steps: Step[] = [
    {
      key: `${id}-decide`,
      title: "Snapshot and rule checks",
      status: "done",
      summary: `${flags.length} checks: ${countBy(flags, "result")}`,
      events: decide,
      data: [
        { label: "snapshot", value: snapshot },
        { label: "flags", value: flags },
      ],
    },
    {
      key: `${id}-screener`,
      title: "Risk screener",
      status: byRules ? "skipped" : "done",
      summary: byRules
        ? "skipped: a rule check decided the route"
        : `p ${str(p)} vs threshold ${str(run.screener_threshold)} (${str(run.screener_model_version)}) → ${Number(p) >= Number(run.screener_threshold) ? "agent" : "auto approve"}`,
      events: [],
      data: [],
    },
  ];
  if (!byRules && run.decided_by !== "screener") {
    const fallback: Status = run.route ? "done" : "waiting";
    steps.push({
      key: `${id}-investigate`,
      title: "Investigation agent",
      status: jobStatus(investigate, fallback),
      summary: agent_verdicts.length
        ? `verdicts: ${countBy(agent_verdicts, "result")}`
        : (() => {
            const tries = investigate.filter((e) => e.kind === "job.started").length;
            const err = [...investigate].reverse().find((e) => e.data.error)?.data.error;
            return tries ? `${tries} tr${tries === 1 ? "y" : "ies"}${err ? ` · last error: ${str(err)}` : ""}` : "";
          })(),
      events: [...investigate, ...sweep],
      data: [{ label: "agent_verdict", value: agent_verdicts }],
    });
  }
  steps.push({
    key: `${id}-route`,
    title: "Route",
    status: run.route ? "done" : "waiting",
    summary: run.route
      ? `${str(run.route)} by ${str(run.decided_by)}${(run.escalation_reasons as string[] | null)?.length ? ` · ${(run.escalation_reasons as string[]).join(", ")}` : ""}`
      : "",
    events: [],
    data: [{ label: "decision_run", value: run }],
  });
  for (const review of reviews) {
    steps.push({
      key: `review-${str(review.review_id)}`,
      title: "Review",
      status: "done",
      summary: `${str(review.final)} by ${str(review.reviewer)}`,
      events: [],
      data: [{ label: "review_outcome", value: review }],
    });
  }
  return steps;
}

/** The agent's conversation for a run, from its trace events. */
export const conversationOf = (trace: Trace, decisionId: string) =>
  trace.events.filter((e) => e.kind.startsWith("agent.") && e.data.decision_id === decisionId);

/** Still moving: no run yet, the newest run has no route, or a job is mid-flight. Poll fast while true. */
export function isLive(trace: Trace | null): boolean {
  if (!trace) return true;
  const latest = trace.runs[0]?.run;
  if (!latest || !latest.route) return true;
  const last = [...trace.events].reverse().find(isJob);
  return last?.kind === "job.started" || last?.kind === "job.retry";
}
