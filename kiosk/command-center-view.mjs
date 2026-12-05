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
    for (const tile of commandCenterRows(projection, now)) {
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
