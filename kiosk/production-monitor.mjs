// Poll the existing read-only Hermes endpoint; never use model calls for monitoring.
import {projectProduction} from "./production-state.mjs";
import {renderProductionBoard} from "./production-board.mjs";

export function startProductionMonitor(root) {
  let stopped = false, pending = false, snapshot = null, connection = "unavailable";
  let pollTimer, renderTimer;
  const draw = () => {
    if (stopped) return;
    const now = Math.floor(Date.now() / 1000);
    const view = projectProduction(snapshot, now);
    if (connection !== "connected") view.connection = connection;
    renderProductionBoard(root, view, now);
  };
  async function poll() {
    if (stopped || pending) return;
    pending = true;
    try {
      const response = await fetch("/api/hermes", {
        cache: "no-store", signal: AbortSignal.timeout(4000),
      });
      if (!response.ok) throw Error("Telemetry request failed");
      const data = await response.json();
      if (!["connected", "stale", "unavailable"].includes(data?.connection)) {
        throw Error("Invalid telemetry connection");
      }
      connection = data.connection;
      // Do not reuse earlier task data if the current response lacks it.
      snapshot = connection === "connected" ? (data.production ?? null) : null;
      if (connection === "connected" && !snapshot) connection = "unavailable";
    } catch (error) {
      snapshot = null;
      connection = "unavailable";
      console.warn("Production monitoring unavailable", error.name);
    } finally {
      pending = false;
      if (!stopped) {
        draw();
        pollTimer = setTimeout(poll, 5000);
      }
    }
  }
  draw();
  poll();
  renderTimer = setInterval(draw, 1000);
  return () => {
    stopped = true;
    clearTimeout(pollTimer);
    clearInterval(renderTimer);
  };
}

const root = document.getElementById("production-board");
if (root) startProductionMonitor(root);
