// The story so far, as it was read.
import { $, el, spanNode } from "/static/dom.js";
import { recall } from "/static/memory.js";
import { addToSheet, refreshSheet } from "/static/sheet.js";

const log = $("log");
const KEEP = 600;
let seen = 0, myself = "", catchingUp = false;

export const lastSeen = () => seen;

// What was said while this reader was away.
export function catchUp(reader, lines) {
  if (myself && myself !== reader) log.replaceChildren(), seen = 0; // Someone else's story.
  myself = reader;
  catchingUp = true;
  lines.forEach(addLine);
  catchingUp = false;
}

export function addLine(line) {
  if (line.n) {
    if (line.n <= seen) return;
    seen = line.n;
  }
  // On coming back it was read already, or is out of date.
  if (line.kind === "sheet") return catchingUp || addToSheet(line);
  // Only what has to do with the reader belongs on a page of theirs. The rest is in the story behind it.
  const others = line.data?.actor && line.data.actor !== myself && line.tone !== "warning";
  if (!others) refreshSheet(line);
  const row = el("p", { class: `line l-${line.kind} t-${line.tone || "plain"}` });
  if (line.kind === "room") row.setAttribute("role", "heading"), row.setAttribute("aria-level", "2");
  // This can't wait its turn behind whatever else is being read out.
  if (line.data?.urgent) row.setAttribute("role", "alert");
  if (line.kind === "diff") row.dataset.sign = line.spans[0].v[0];
  // What is skipped can't hold a button either, or the keyboard would stop where nothing is read.
  const skipped = recall("quiet") && ["moved", "departed", "emoted"].includes(line.kind);
  if (skipped) row.setAttribute("aria-hidden", "true");
  row.append(...line.spans.map((span) => spanNode(skipped ? { ...span, cmd: "" } : span)));
  if (line.kind === "typed") passOver();
  log.append(row);
  while (log.childElementCount > KEEP) log.firstElementChild.remove();
  if (atEnd) follow();
  else $("to-latest").hidden = false;
}

// Tab goes through what came of the last thing typed, and not through the whole evening.
function passOver() {
  for (const node of log.querySelectorAll("button:not([tabindex])")) node.tabIndex = -1;
}

// Keep the newest words in sight until the reader scrolls up, and not only until the text changes shape
// by itself, as when a phone is turned, its keyboard opens or a font arrives.
let atEnd = true;
const shape = () => ({ top: log.scrollTop, size: `${log.clientWidth} ${log.clientHeight}` });
let was = shape();
export function follow() {
  atEnd = true;
  log.scrollTop = log.scrollHeight;
  was = shape();
}
log.addEventListener("scroll", () => {
  const now = shape();
  if (log.scrollHeight - log.scrollTop - log.clientHeight < 60) atEnd = $("to-latest").hidden = true;
  else if (now.top < was.top && now.size === was.size) atEnd = false;
  was = now;
});
new ResizeObserver(() => { if (atEnd) follow(); else was = shape(); }).observe(log);
document.fonts.addEventListener("loadingdone", () => { if (atEnd) follow(); });

export function echo(words) {
  passOver();
  log.append(el("p", { class: "line l-typed" }, words));
  follow();
}

$("to-latest").addEventListener("click", () => { follow(); $("input").focus(); });
