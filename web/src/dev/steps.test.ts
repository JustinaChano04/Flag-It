import type { Trace, TraceEvent } from "./api";
import { isLive, jobStatus, runSteps, sharedSteps } from "./steps";
import { parseRoute } from "../route";

let n = 0;
const ev = (kind: string, data: Record<string, unknown>): TraceEvent => ({ id: `${++n}-0`, kind, at: "2026-11-24T19:00:00Z", data });

function trace(over: Partial<Trace> = {}): Trace {
  return {
    txn_id: "t1",
    stage: "investigate",
    created_at: "2026-11-24T19:00:00Z",
    intake: { txn: {}, raw: { source: "smoke", external_id: "s-1", merchant_name: "FISHER", amount: "84.50" } },
    understand: { normalized: [{ merchant_norm: "FISHER", amount: "84.50" }], categories: [{ category: "supplies", method: "lookup" }], anomalies: [{ status: "insufficient_history", score: null }] },
    receipts: [],
    runs: [
      {
        run: { decision_id: "d1", trigger: "initial", route: null, decided_by: null, screener_probability: 1, screener_threshold: 0.5, escalation_reasons: [] },
        snapshot: {},
        flags: [{ result: "not_evaluated" }, { result: "not_evaluated" }],
        agent_verdicts: [],
        reviews: [],
      },
    ],
    events: [],
    events_available: true,
    ...over,
  };
}

test("a job's status is its last lifecycle event", () => {
  const started = ev("job.started", { job: "investigate" });
  const retry = ev("job.retry", { job: "investigate", error: "auth" });
  expect(jobStatus([], "waiting")).toBe("waiting");
  expect(jobStatus([started], "waiting")).toBe("running");
  expect(jobStatus([started, retry], "waiting")).toBe("retrying");
  expect(jobStatus([started, retry, ev("job.finished", { job: "investigate" })], "waiting")).toBe("done");
});

test("a retrying investigation shows its tries and last error", () => {
  const p = { decision_id: "d1" };
  const t = trace({
    events: [
      ev("job.started", { job: "investigate", payload: p }),
      ev("job.retry", { job: "investigate", payload: p, error: "TypeError: no key" }),
      ev("job.started", { job: "investigate", payload: p }),
    ],
  });
  const investigate = runSteps(t, t.runs[0]).find((s) => s.title === "Investigation agent")!;
  expect(investigate.status).toBe("running");
  expect(investigate.summary).toBe("2 tries · last error: TypeError: no key");
  expect(isLive(t)).toBe(true);
});

test("a run decided by the rules skips the screener and the agent", () => {
  const t = trace();
  t.runs[0].run = { ...t.runs[0].run, route: "flag", decided_by: "rules", screener_probability: null };
  const steps = runSteps(t, t.runs[0]);
  expect(steps.map((s) => s.title)).toEqual(["Snapshot and rule checks", "Risk screener", "Route"]);
  expect(steps[1].status).toBe("skipped");
  expect(steps[2].summary).toBe("flag by rules");
  expect(isLive(t)).toBe(false);
});

test("shared steps summarize intake and understand", () => {
  const [intake, understand] = sharedSteps(trace());
  expect(intake.summary).toBe("smoke / s-1 → FISHER 84.50");
  expect(understand.summary).toBe("supplies (lookup) · anomaly insufficient_history");
});

test("dev routes", () => {
  expect(parseRoute("#/dev")).toEqual({ page: "dev" });
  expect(parseRoute("#/dev/abc")).toEqual({ page: "dev", txnId: "abc" });
  expect(parseRoute("#/")).toEqual({ page: "queue" });
});
