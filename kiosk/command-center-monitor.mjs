// Read-only polling of the existing local Hermes and brain-health endpoints.
import { projectCommandCenter } from "./command-center-state.mjs";
import { renderCommandCenter, renderCommandOverview, floorAgentStatus } from "./command-center-view.mjs";

export function startCommandCenter(root) {
  let stopped = false;
  let hermesPending = false;
  let brainsPending = false;
  let hermes = null;
  let brains = null;
  let hermesTimer;
  let brainsTimer;
  let renderTimer;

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
    const projection = projectCommandCenter(hermes, brains, now);
    renderCommandCenter(root, projection, now);
    renderCommandOverview(root.ownerDocument, projection);
    paintIndicator("penny-ai-indicator", floorAgentStatus(projection,"penny",now));
    paintIndicator("qc-ai-indicator", floorAgentStatus(projection,"qc",now));
    const updated = document.getElementById("command-updated");
    if (updated) {
      const time = new Date().toLocaleTimeString();
      updated.textContent = `Rendered ${time} · Hermes ${projection.sources.hermes} · Production ${projection.sources.production} · Brain health ${projection.sources.brains}`;
    }
  };

  async function pollHermes() {
    if (stopped || hermesPending) return;
    hermesPending = true;
    try {
      const response = await fetch("/api/hermes", {
        cache: "no-store", signal: AbortSignal.timeout(4000),
      });
      if (!response.ok) throw Error("Hermes telemetry request failed");
      const data = await response.json();
      if (!["connected", "stale", "unavailable"].includes(data?.connection)) {
        throw Error("Invalid Hermes telemetry connection");
      }
      hermes = data;
    } catch (error) {
      hermes = null;
      console.warn("Command center Hermes source unavailable", error.name);
    } finally {
      hermesPending = false;
      if (!stopped) {
        draw();
        hermesTimer = setTimeout(pollHermes, 5000);
      }
    }
  }

  async function pollBrains() {
    if (stopped || brainsPending) return;
    brainsPending = true;
    try {
      const response = await fetch("/api/brains", {
        cache: "no-store", signal: AbortSignal.timeout(4000),
      });
      if (!response.ok) throw Error("Brain health request failed");
      brains = await response.json();
    } catch (error) {
      brains = null;
      console.warn("Command center brain source unavailable", error.name);
    } finally {
      brainsPending = false;
      if (!stopped) {
        draw();
        brainsTimer = setTimeout(pollBrains, 5000);
      }
    }
  }

  draw();
  pollHermes();
  pollBrains();
  renderTimer = setInterval(draw, 1000);
  return () => {
    stopped = true;
    clearTimeout(hermesTimer);
    clearTimeout(brainsTimer);
    clearInterval(renderTimer);
  };
}

const root = document.getElementById("command-center");
if (root) startCommandCenter(root);
