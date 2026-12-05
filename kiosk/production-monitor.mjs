// Poll existing read-only health endpoints; never use model calls for monitoring.
import { projectProduction } from "./production-state.mjs";
import { projectCommandCenter } from "./command-center-state.mjs";
import {renderProductionBoard} from "./production-board.mjs";

export function startProductionMonitor(root) {
  let stopped = false, pending = false;
  let snapshot = null, hermesData = null;
  let connection = "unavailable";
  let pollTimer, renderTimer;

  const paintIndicator = (id, projected) => {
    const node = document.getElementById(id);
    if (!node) return;
    node.dataset.state = projected.state;
    node.setAttribute("aria-label", `${projected.label}: ${projected.detail}`);
    const label = node.querySelector("[data-status-label]");
    const detail = node.querySelector("[data-status-detail]");
    if (label) label.textContent = projected.label;
    if (detail) detail.textContent = projected.detail;
  };

  const draw = () => {
    if (stopped) return;
    const now = Math.floor(Date.now() / 1000);
    const view = projectProduction(snapshot, now);
    if (connection !== "connected") view.connection = connection;
    renderProductionBoard(root, view, now);
    const agents = projectCommandCenter(hermesData, null, now).indicators;
    paintIndicator("penny-ai-indicator", agents.penny);
    paintIndicator("qc-ai-indicator", agents.qc);
  };

  async function pollHermes() {
    if (stopped || pending) return;
    pending = true;
    try {
      const response = await fetch("/api/hermes", {
        cache: "no-store", signal: AbortSignal.timeout(4000),
      });
      if (!response.ok) throw Error("Hermes telemetry request failed");
      const data = await response.json();
      if (!["connected", "stale", "unavailable"].includes(data?.connection)) {
        throw Error("Invalid Hermes telemetry connection");
      }
      hermesData = data;
      connection = data.connection;
      // Do not reuse earlier task data if the current response lacks it.
      snapshot = connection === "connected" ? (data.production ?? null) : null;
      if (connection === "connected" && !snapshot) connection = "unavailable";
    } catch (error) {
      snapshot = null;
      hermesData = null;
      connection = "unavailable";
      console.warn("Production monitoring unavailable", error.name);
    } finally {
      pending = false;
      if (!stopped) {
        draw();
        pollTimer = setTimeout(pollHermes, 5000);
      }
    }
  }

  draw();
  pollHermes();
  renderTimer = setInterval(draw, 1000);
  return () => {
    stopped = true;
    clearTimeout(pollTimer);
    clearInterval(renderTimer);
  };
}

const root = document.getElementById("production-board");
if (root) startProductionMonitor(root);
