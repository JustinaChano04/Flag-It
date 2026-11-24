// Developer trace: watch transactions move through the pipeline, live. Shown only when the API has dev tools on.
import type { ReactNode } from "react";
import { money } from "../labels";
import { recentTransactions, rejectedItems, traceOf, type RecentItem, type Row, type Trace, type TraceEvent } from "./api";
import { conversationOf, isLive, runSteps, sharedSteps, type Step } from "./steps";
import { usePoll } from "./usePoll";
import "./trace.css";

export const traceHref = (txnId?: string) => (txnId ? `#/dev/${encodeURIComponent(txnId)}` : "#/dev");

const time = (iso: string) => new Date(iso).toLocaleTimeString([], { hour12: false });
const short = (id: string) => id.slice(0, 8);

function Json({ value }: { value: unknown }) {
  return <pre className="json">{JSON.stringify(value, null, 2)}</pre>;
}

function EventLine({ event }: { event: TraceEvent }) {
  const { job, by, error, seconds, defer_seconds } = event.data as Record<string, unknown>;
  const tries = event.data.try ? ` try ${String(event.data.try)}/${String(event.data.max_tries ?? "?")}` : "";
  return (
    <li className={`ev ev-${event.kind.replace(".", "-")}`}>
      <span className="t">{time(event.at)}</span> <b>{event.kind}</b>
      {job ? ` ${String(job)}` : ""}
      {tries}
      {by ? ` (by ${String(by)})` : ""}
      {seconds != null ? ` · ${String(seconds)}s` : ""}
      {defer_seconds != null ? ` · again in ${String(defer_seconds)}s` : ""}
      {error ? <div className="err">{String(error)}</div> : null}
    </li>
  );
}

function Conversation({ events }: { events: TraceEvent[] }) {
  if (!events.length) return null;
  return (
    <details className="convo">
      <summary>
        Agent conversation ({events.filter((e) => e.kind === "agent.request").length} calls,{" "}
        {events.filter((e) => e.kind === "agent.error").length} errors)
      </summary>
      {events.map((e) => (
        <div key={e.id} className={`turn ${e.kind.replace(".", "-")}`}>
          <div className="meta">
            {time(e.at)} · {e.kind} · turn {String(e.data.turn)}
            {e.data.force_tool ? ` · forced ${String(e.data.force_tool)}` : ""}
          </div>
          {e.kind === "agent.request" && e.data.system ? (
            <details>
              <summary>system prompt</summary>
              <pre className="json">{String(e.data.system)}</pre>
            </details>
          ) : null}
          {e.kind === "agent.error" ? <div className="err">{String(e.data.error)}</div> : <Json value={e.kind === "agent.request" ? e.data.messages : { text: e.data.text, tool_uses: e.data.tool_uses }} />}
        </div>
      ))}
    </details>
  );
}

function StepCard({ step, children }: { step: Step; children?: ReactNode }) {
  return (
    <li className={`step st-${step.status}`}>
      <div className="dot" aria-hidden />
      <div className="body">
        <div className="head">
          <b>{step.title}</b> <span className="status">{step.status}</span>
        </div>
        {step.summary ? <div className="summary">{step.summary}</div> : null}
        {step.events.length ? (
          <ul className="events">
            {step.events.map((e) => (
              <EventLine key={e.id} event={e} />
            ))}
          </ul>
        ) : null}
        {children}
        {step.data.map(({ label, value }) => (
          <details key={label}>
            <summary>{label}</summary>
            <Json value={value} />
          </details>
        ))}
      </div>
    </li>
  );
}

function TraceView({ trace }: { trace: Trace }) {
  const raw = trace.intake.raw as Row | null;
  return (
    <>
      <div className="trace-head">
        <h1>
          {String(raw?.merchant_name ?? "(no merchant)")} <span className="amount">{raw?.amount ? money(String(raw.amount)) : ""}</span>
        </h1>
        <span className={`stage stage-${trace.stage}`}>{trace.stage}</span>
        <code>{trace.txn_id}</code>
      </div>
      {!trace.events_available ? <p className="note">Job and agent events are unavailable (Redis not configured or down). Stage results below are from Postgres.</p> : null}
      <ol className="steps">
        {sharedSteps(trace).map((step) => (
          <StepCard key={step.key} step={step} />
        ))}
      </ol>
      {trace.runs.length === 0 ? <p className="note">No decision run yet.</p> : null}
      {trace.runs.map((entry, i) => {
        const run = entry.run;
        const id = String(run.decision_id);
        return (
          <section key={id} className={`run ${i === 0 ? "latest" : "older"}`}>
            <h2>
              Run {short(id)} · {String(run.trigger)}
              {run.replaces_decision_id ? ` · replaces ${short(String(run.replaces_decision_id))}` : ""}
              {i > 0 ? " · replaced" : ""} · {time(String(run.created_at))}
            </h2>
            <ol className="steps">
              {runSteps(trace, entry).map((step) => (
                <StepCard key={step.key} step={step}>
                  {step.key.endsWith("-investigate") ? <Conversation events={conversationOf(trace, id)} /> : null}
                </StepCard>
              ))}
            </ol>
          </section>
        );
      })}
      <details className="log">
        <summary>Full event log ({trace.events.length})</summary>
        <ul className="events">
          {trace.events.map((e) => (
            <EventLine key={e.id} event={e} />
          ))}
        </ul>
      </details>
    </>
  );
}

function RecentList({ selected }: { selected?: string }) {
  const recent = usePoll(recentTransactions, "recent", () => 2000);
  const rejected = usePoll(rejectedItems, "rejected", () => 5000);
  return (
    <aside className="recent">
      <h2>Recent transactions {recent.error ? <span className="err"> · offline</span> : null}</h2>
      <ul>
        {(recent.data?.items ?? []).map((item: RecentItem) => (
          <li key={item.txn_id} className={item.txn_id === selected ? "sel" : ""}>
            <a href={traceHref(item.txn_id)}>
              <span className="m">{item.merchant_name ?? "(no merchant)"}</span>
              <span className="a">{item.amount ? money(item.amount) : ""}</span>
              <span className={`stage stage-${item.stage}`}>{item.stage}</span>
              <span className="meta">
                {time(item.created_at)}
                {item.runs > 1 ? ` · ${item.runs} runs` : ""}
              </span>
            </a>
          </li>
        ))}
      </ul>
      {rejected.data?.items.length ? (
        <>
          <h2>Rejected at intake</h2>
          <ul className="rejected">
            {rejected.data.items.map((r, i) => (
              <li key={i}>
                <span className="meta">{time(r.at)}</span> {r.external_id ?? `item ${r.index}`}:{" "}
                {r.errors.map((e) => `${e.field} ${e.message}`).join("; ")}
              </li>
            ))}
          </ul>
        </>
      ) : null}
    </aside>
  );
}

function SelectedTrace({ txnId }: { txnId: string }) {
  const trace = usePoll(() => traceOf(txnId), txnId, (data) => (isLive(data) ? 1000 : 5000));
  if (!trace.data) return <p>{trace.error ? `Couldn't load the trace: ${trace.error}` : "Loading…"}</p>;
  return (
    <>
      <p className="note live">
        {isLive(trace.data) ? "● live" : "○ settled"} · updated {trace.updated?.toLocaleTimeString([], { hour12: false })}
        {trace.error ? ` · last refresh failed: ${trace.error}` : ""}
      </p>
      <TraceView trace={trace.data} />
    </>
  );
}

export function TracePage({ txnId }: { txnId?: string }) {
  return (
    <div className="trace-page">
      <RecentList selected={txnId} />
      <div className="trace-main">{txnId ? <SelectedTrace key={txnId} txnId={txnId} /> : <p className="note">Pick a transaction. New ones appear at the top as they arrive.</p>}</div>
    </div>
  );
}
