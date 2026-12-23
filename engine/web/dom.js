// Making and finding elements. Everything from the server is data: text is only ever placed as
// text, so nothing a player types can become markup.
export const $ = (id) => document.getElementById(id);

export function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) if (value !== null) node.setAttribute(name, value);
  node.append(...children.filter((child) => child !== null && child !== undefined));
  return node;
}

export function spanNode(span) {
  if (!span.cmd) return el(span.t === "strong" ? "strong" : "span", { class: `s-${span.t}` }, span.v);
  const node = el("button", { type: "button", class: `s-${span.t} k-${span.kind || "cmd"}` }, span.v);
  node.dataset.cmd = span.cmd;
  return node;
}

export const act = (label, cmd, className = "", full = "") => {
  const node = el("button", { type: "button", class: className, "aria-label": full || null }, label);
  node.dataset.cmd = cmd;
  if (full) node.dataset.label = full;
  return node;
};

// Replacing a list must not throw away the keyboard user's place in it.
export function redraw(box, ...children) {
  const held = box.contains(document.activeElement) ? document.activeElement.dataset.cmd : null;
  box.replaceChildren(...children);
  if (held === null || held === undefined) return;
  const again = [...box.querySelectorAll("[data-cmd]")].find((node) => node.dataset.cmd === held);
  (again || box.querySelector("[data-cmd]") || $("input")).focus();
}
