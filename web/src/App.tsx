import { lazy, Suspense } from "react";
import { useDevTools } from "./dev/useDevTools";
import { DecisionPage } from "./pages/DecisionPage";
import { QueuePage } from "./pages/QueuePage";
import { useRoute } from "./route";

const TracePage = lazy(() => import("./dev/TracePage").then((m) => ({ default: m.TracePage })));

export function App() {
  const route = useRoute();
  const devTools = useDevTools();
  return (
    <>
      <header className="top">
        <a href="#/">Flag-It review</a>
        {devTools ? <a href="#/dev" style={{ marginLeft: 16, fontWeight: 500 }}>Trace</a> : null}
      </header>
      <main>
        {route.page === "dev" ? (
          <Suspense fallback={<p>Loading…</p>}>
            <TracePage txnId={route.txnId} />
          </Suspense>
        ) : route.page === "decision" ? (
          <DecisionPage key={route.decisionId} decisionId={route.decisionId} />
        ) : (
          <QueuePage />
        )}
      </main>
    </>
  );
}
