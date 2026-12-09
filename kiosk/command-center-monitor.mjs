// Read-only polling of the existing local Hermes and brain-health endpoints.
import { projectCommandCenter } from "./command-center-state.mjs";
import { renderCommandCenter, renderCommandOverview, floorAgentStatus, renderStatusFooter } from "./command-center-view.mjs";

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
    // A browser redraw must never make an old collector sample look fresh.
    const received = hermes?.received_at;
    const age = Number.isSafeInteger(received) ? now - received : null;
    const effective = hermes?.connection === "connected" &&
      (age === null || age < -2 || age > 45)
      ? { connection: "stale", events: [] } : hermes;
    const projection = projectCommandCenter(effective, brains, now);
    renderCommandCenter(root, projection, now);
    renderCommandOverview(root.ownerDocument, projection);
    renderStatusFooter(root.ownerDocument, projection, now);
    paintIndicator("penny-ai-indicator", floorAgentStatus(projection,"penny",now));
    paintIndicator("qc-ai-indicator", floorAgentStatus(projection,"qc",now));
    const updated = document.getElementById("command-updated");
    if (updated) {
      const sampleAge = age !== null && age >= -2 ? Math.max(0, age) + "s ago" : "unknown";
      updated.textContent = `Last collector sample: ${sampleAge} · Hermes ${projection.sources.hermes} · Production ${projection.sources.production} · Brain health ${projection.sources.brains}`;
    }
  };

  function drawSafely() {
    try {
      draw();
    } catch (error) {
      // Keep the refresh loop alive and never leave a failed view marked live.
      console.warn("Kiosk render unavailable", error.name);
      root.dataset.connection = "unavailable";
      root.textContent = "Display unavailable · retrying automatically";
      try {
        const now = Math.floor(Date.now() / 1000);
        const unknown = projectCommandCenter(null, null, now);
        renderStatusFooter(root.ownerDocument, unknown, now);
        renderCommandOverview(root.ownerDocument, unknown);
      }
      catch (resetError) { console.warn("Overview reset failed", resetError.name); }
      for (const id of ["penny-ai-indicator", "qc-ai-indicator", "research-ai-indicator"]) {
        paintIndicator(id, {state:"unknown",label:"UNKNOWN",detail:"Display refresh failed"});
      }
    }
  }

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
        hermesTimer = setTimeout(pollHermes, 5000);
        drawSafely();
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
        brainsTimer = setTimeout(pollBrains, 5000);
        drawSafely();
      }
    }
  }

  drawSafely();
  pollHermes();
  pollBrains();
  renderTimer = setInterval(drawSafely, 1000);
  return () => {
    stopped = true;
    clearTimeout(hermesTimer);
    clearTimeout(brainsTimer);
    clearInterval(renderTimer);
  };
}

const root = document.getElementById("command-center");
if (root) startCommandCenter(root);
