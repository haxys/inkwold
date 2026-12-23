// The map: rooms that have been seen, those next to them, and the ways between.
import { $, act, el, redraw } from "/static/dom.js";
import { command } from "/static/composer.js";

const SVG = "http://www.w3.org/2000/svg", CELL = 46, SPAN_X = 7, SPAN_Y = 5;

function shape(tag, attributes, text) {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  if (text) node.textContent = text;
  return node;
}

export function drawMap(map) {
  const here = map.nodes.find((n) => n.id === map.here);
  if (!here) return;
  const places = new Map(map.nodes.map((n) => [n.id, n]));
  const near = (n) => Math.abs(n.x - here.x) <= SPAN_X / 2 + 1 && Math.abs(n.y - here.y) <= SPAN_Y / 2 + 1;
  const at = (n) => [(n.x - here.x) * CELL, (n.y - here.y) * CELL];
  const w = SPAN_X * CELL, h = SPAN_Y * CELL;
  const known = map.nodes.filter((n) => n.seen).length;
  const svg = shape("svg", { viewBox: `${-w / 2} ${-h / 2} ${w} ${h}`, role: "img",
    "aria-label": `Map. You are at ${here.name}. ${known} places known.` });
  for (const [a, b] of map.edges) {
    const from = places.get(a), to = places.get(b);
    if (!from || !to || !(near(from) || near(to))) continue;
    const [x1, y1] = at(from), [x2, y2] = at(to);
    svg.append(shape("line", { x1, y1, x2, y2, class: from.seen && to.seen ? "way" : "way new" }));
  }
  for (const node of map.nodes.filter(near)) {
    const [x, y] = at(node), mine = node.id === map.here;
    const mark = shape("rect", { x: x - 9, y: y - 9, width: 18, height: 18, rx: 3,
      class: `room ${node.seen ? "seen" : "new"} ${mine ? "here" : ""} ${node.area === here.area ? "" : "other"}` });
    mark.append(shape("title", {}, node.seen ? node.name : "Not visited yet"));
    if (node.seen) {
      if (!mine) mark.addEventListener("click", () => command(`travel to #${node.id}`, `travel to ${node.name}`));
    }
    svg.append(mark);
  }
  svg.append(shape("text", { x: 0, y: 25, class: "label" }, here.name));
  $("map").replaceChildren(svg);
  const rooms = map.nodes.filter((n) => n.seen && n.id !== map.here).sort((a, b) => a.name.localeCompare(b.name));
  $("places").hidden = !rooms.length;
  redraw($("places-list"), ...rooms.map((n) =>
    el("li", {}, act(n.name, `travel to #${n.id}`, "", `travel to ${n.name}`), el("small", {}, map.areas[n.area] || ""))));
}
