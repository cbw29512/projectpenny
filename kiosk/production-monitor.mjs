// Poll existing read-only health endpoints; never use model calls for monitoring.
import {
  projectProduction, projectPennyAiStatus, projectNucboxAiStatus,
} from "./production-state.mjs";
import {renderProductionBoard} from "./production-board.mjs";

export function startProductionMonitor(root) {
  let stopped = false, pending = false, brainPending = false;
  let snapshot = null, hermesData = null, brainData = null;
  let connection = "unavailable";
  let pollTimer, brainTimer, renderTimer;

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
    paintIndicator("penny-ai-indicator", projectPennyAiStatus(hermesData, now));
    paintIndicator("nucbox-ai-indicator", projectNucboxAiStatus(brainData, now));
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

  async function pollBrains() {
    if (stopped || brainPending) return;
    brainPending = true;
    try {
      const response = await fetch("/api/brains", {
        cache: "no-store", signal: AbortSignal.timeout(4000),
      });
      if (!response.ok) throw Error("Brain health request failed");
      brainData = await response.json();
    } catch (error) {
      brainData = null;
      console.warn("NucBox AI health unavailable", error.name);
    } finally {
      brainPending = false;
      if (!stopped) {
        draw();
        brainTimer = setTimeout(pollBrains, 5000);
      }
    }
  }

  draw();
  pollHermes();
  pollBrains();
  renderTimer = setInterval(draw, 1000);
  return () => {
    stopped = true;
    clearTimeout(pollTimer);
    clearTimeout(brainTimer);
    clearInterval(renderTimer);
  };
}

const root = document.getElementById("production-board");
if (root) startProductionMonitor(root);
