// A sheet is a page of its own over the story. Its lines come one after another, and "open" starts it
// again, so that pressing something on it redraws it. The focus stays on what was pressed.
// While it is open, it says what has just happened and asks for itself again. When there is no longer
// a sheet to show, as once a choice is made, the server says so and it closes.
import { $, el, spanNode } from "/static/dom.js";
import { send } from "/static/link.js";

let pressed = null, sheetAgain = "", sheetTimer = 0;
export function refreshSheet(line) {
  if (!$("sheet").open) return;
  $("sheet-news").replaceChildren(...line.spans.map(spanNode));
  clearTimeout(sheetTimer);
  if (sheetAgain) sheetTimer = setTimeout(() => $("sheet").open && send({ t: "redraw", text: sheetAgain }), 300);
}
export const closeSheet = () => $("sheet").close();
$("sheet").addEventListener("click", (event) => { pressed = event.target.closest("[data-cmd]")?.dataset.cmd ?? pressed; });
$("sheet").addEventListener("close", () => { pressed = null; sheetAgain = ""; $("sheet-news").replaceChildren(); $("input").focus(); });
export function addToSheet({ data, spans, tone }) {
  const box = $("sheet"), body = $("sheet-body");
  if (data.sheet === "open") {
    const at = data.again === sheetAgain ? body.scrollTop : 0;
    if (data.again !== sheetAgain) $("sheet-news").replaceChildren();
    sheetAgain = data.again;
    $("sheet-title").replaceChildren(...spans.map(spanNode));
    body.replaceChildren();
    if (!box.open) { pressed = null; box.showModal(); $("sheet-title").focus(); }
    requestAnimationFrame(() => {
      body.scrollTop = at;
      if (pressed === null || box.contains(document.activeElement) && document.activeElement !== box) return;
      ([...body.querySelectorAll("[data-cmd]")].find((n) => n.dataset.cmd === pressed) || $("sheet-title")).focus();
    });
    return;
  }
  const tag = { section: "h3", note: "p", row: "p" }[data.sheet];
  const node = el(tag, { class: `sheet-${data.sheet} t-${tone || "plain"}` }, ...spans.map(spanNode));
  if (typeof data.gauge === "number") node.append(el("meter", { min: 0, max: 1, value: data.gauge, "aria-label": data.label || node.textContent }));
  body.append(node);
}
