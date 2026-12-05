// Fixed-size 3x3 renderer. Overflow rotates within each tile; no page scrolling.
const PAGE_SIZE = 3;
const ROTATE_SECONDS = 8;

export function commandCenterRows(projection, now, pageSize = PAGE_SIZE) {
  return projection.tiles.map(tile => {
    const items = Array.isArray(tile.items) ? tile.items : [];
    const pages = Math.max(1, Math.ceil(items.length / pageSize));
    const page = Math.floor(now / ROTATE_SECONDS) % pages;
    return { ...tile, page: page + 1, pages, visible: items.slice(page * pageSize, (page + 1) * pageSize) };
  });
}

export function renderCommandCenter(root, projection, now) {
  const doc = root.ownerDocument;
  const element = (tag, css, value) => {
    const node = doc.createElement(tag);
    node.className = css;
    if (value !== undefined) node.textContent = String(value);
    return node;
  };
  try {
    const grid = element("div", "command-grid");
    // Choose capacity from the actual available height, not browser zoom or resolution.
    const height = root.clientHeight / 3;
    const pageSize = height < 155 ? 1 : height < 230 ? 2 : PAGE_SIZE;
    for (const tile of commandCenterRows(projection, now, pageSize)) {
      const section = element("section", "command-tile");
      section.dataset.tile = tile.key;
      section.dataset.state = tile.state;
      const heading = element("header", "command-tile-heading");
      heading.append(element("h2", "command-tile-title", tile.title));
      heading.append(element("span", "command-tile-state", tile.state.toUpperCase()));
      section.append(heading);
      section.append(element("p", "command-tile-summary", tile.summary));
      const list = element("ul", "command-items");
      if (tile.visible.length) {
        for (const item of tile.visible) {
          const row = element("li", "command-item");
          row.append(element("strong", "command-item-label", item.label));
          const detail = Number.isSafeInteger(item.timestamp)
            ? `${item.detail} · ${new Date(item.timestamp * 1000).toLocaleTimeString()}`
            : item.detail;
          row.append(element("small", "command-item-detail", detail));
          list.append(row);
        }
      } else {
        list.append(element("li", "command-empty", tile.empty));
      }
      section.append(list);
      const footer = tile.pages > 1
        ? `Page ${tile.page}/${tile.pages} · rotates every ${ROTATE_SECONDS}s`
        : `${tile.items.length} item${tile.items.length === 1 ? "" : "s"}`;
      section.append(element("small", "command-tile-footer", footer));
      grid.append(section);
    }
    root.replaceChildren(grid);
    root.dataset.connection = projection.sources.production;
  } catch (error) {
    const fallback = element("p", "command-empty", "Command center rendering unavailable");
    root.replaceChildren(fallback);
    root.dataset.connection = "unavailable";
    if (typeof console !== "undefined") console.warn("Command center render failed");
  }
}

export function renderCommandOverview(doc, projection) {
  // All values come from the validated projection; missing evidence remains unknown.
  const put = (id, value) => { const node = doc.getElementById(id); if (node) node.textContent = value == null ? "—" : String(value); };
  try {
    const overview = projection.overview;
    const queue = overview?.queue;
    const exam = overview?.exam;
    put("penny-current", overview?.assignment);
    for (const key of ["ready","running","rework","blocked"]) put("penny-"+key, queue?.[key]);
    put("qc-waiting", queue?.review);
    const meter = doc.getElementById("qc-exam-progress");
    if (meter) {
      meter.hidden = !exam;
      if (exam) {
        meter.max = exam.total;
        meter.value = exam.completed;
        meter.dataset.outcome = exam.stale ? "stale" : exam.state !== "running" && !exam.passed ? "failed" : "normal";
      }
    }
    const outcome = !exam ? "QUALIFICATION · NO DATA" : exam.stale ? "LAST CHECKPOINT · STALE" :
      exam.state === "running" ? ((exam.total === 1 ? "PILOT · " : "EXAM · ") + exam.current) :
      exam.state === "aborted" ? "EXAM · ABORTED" :
      exam.total === 1 ? (exam.passed ? "PILOT PASSED" : "PILOT FAILED") :
      exam.passed ? "DIAGNOSTIC PASSED" : "DIAGNOSTIC FAILED";
    put("qc-exam-heading", outcome);
    put("qc-exam-count", exam ? exam.completed + "/" + exam.total : null);
    put("qc-correct", exam?.correct);
    put("qc-incorrect", exam ? exam.completed - exam.correct : null);
    const incorrect = doc.getElementById("qc-incorrect");
    if (incorrect) incorrect.classList.toggle("metric-bad", Boolean(exam && exam.completed > exam.correct));
    put("qc-accuracy", exam?.completed ? (100 * exam.correct / exam.completed).toFixed(1) + "%" : null);
    put("command-live", projection.sources.hermes === "connected" ? "MacBook telemetry connected" : "Telemetry " + projection.sources.hermes);
  } catch (error) {
    console.warn("Command center overview unavailable", error.name);
  }
}
