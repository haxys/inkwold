// The content editor. It is drawn entirely from field descriptions sent by the server, which
// are generated from the content schemas, so new content types need no code here.
import { $, el } from "/static/dom.js";
import { Unfinished, formFor } from "/static/widgets.js";

let form, send, run, read, asText = false, next = null, waiting = false, saved = "";

export function openEditor(message, sender, runner) {
  [form, send, run] = [message, sender, runner];
  $("editor-title").textContent = `Edit ${form.type} ${form.id}`;
  $("editor-problems").replaceChildren();
  $("editor-text").value = form.yaml;
  next = null;
  waiting = false;
  try {
    draw(form.raw);
    show(false);
  } catch (error) {
    console.error(error);
    problems("This can't be shown as a form, so it is shown as text.");
    show(true);
  }
  saved = contents();
  if (!$("editor").open) {
    $("editor").showModal();
    $("editor-fields").querySelector("input, textarea, select")?.focus();
  }
}

export function editorSaved(message) {
  if (!form || message.id !== form.id) return;
  form.raw = message.raw;
  form.yaml = message.yaml;
  if (asText) draw(message.raw); else $("editor-text").value = message.yaml;
  saved = contents();
  if (!message.changed) say("Nothing here differs from what is live, so there is no draft.");
  else if (message.ok) say("Draft saved. Nobody else sees it until you publish.");
  else {
    problems(...message.problems.map((p) => `${p.where}: ${p.message}`));
    if (!next) point(message.problems);
  }
  const then = next;
  next = null;
  if (then) then(message.ok);
}

// Nothing was saved, so nothing that was waiting for the save may happen.
export function editorRefused(message) {
  if (!form || message.id !== form.id) return;
  next = null;
  problems(message.message);
}

// Mark the fields that need attention, and go to the first.
function point(found) {
  for (const node of $("editor-fields").querySelectorAll("[aria-invalid]")) node.removeAttribute("aria-invalid");
  if (asText) return;
  const marked = found.flatMap(({ where }) => {
    const name = where.split(" → ")[1]?.split(".")[0];
    const top = [...$("editor-fields").querySelectorAll("[data-field]")].find((node) => node.dataset.field === name);
    if (!top) return [];
    if (top.matches("details")) top.open = true;
    const node = top.matches("details") ? top.querySelector("input, textarea, select, button") || top.querySelector("summary") : top;
    if (node.matches("input, textarea, select")) node.setAttribute("aria-invalid", "true");
    return [node];
  });
  marked[0]?.focus();
}

function problems(...found) {
  $("editor-problems").replaceChildren(el("ul", { class: "problems" }, ...found.map((words) => el("li", {}, words))));
}

function say(words) {
  $("editor-problems").replaceChildren(el("p", {}, words));
}

// What is on screen now, to tell whether any of it is unsaved.
function contents() {
  if (asText) return $("editor-text").value;
  try { return JSON.stringify(read()); } catch (error) { return `unfinished: ${error.message}`; }
}

// Close, unless that would lose something. Asking a second time closes anyway.
let warned = false;
function leave() {
  if (contents() === saved || warned) { warned = false; $("editor").close(); return; }
  warned = true;
  const drop = el("button", { type: "button" }, "Close without saving");
  drop.addEventListener("click", leave);
  $("editor-problems").replaceChildren(el("p", {}, "You have changes that are not saved. "), drop);
  drop.focus();
}
$("editor").addEventListener("cancel", (event) => { event.preventDefault(); leave(); });
$("editor-close").addEventListener("click", leave);
$("editor-form").addEventListener("input", () => { warned = false; });

// The connection is back. If a save was waiting for it, send it now.
export function editorBack() {
  if (waiting && $("editor").open) save(next);
}

function draw(raw) {
  const [box, reader] = formFor(form, raw || {});
  read = reader;
  $("editor-fields").replaceChildren(box);
}

function show(text) {
  asText = text;
  $("editor-fields").hidden = text;
  $("editor-text-row").hidden = !text;
  $("as-form").setAttribute("aria-pressed", String(!text));
  $("as-text").setAttribute("aria-pressed", String(text));
}
$("as-form").addEventListener("click", () => { if (asText) save(() => show(false)); });
$("as-text").addEventListener("click", () => { if (!asText) save(() => show(true)); });

// Save, and once the server has it, go on to whatever comes next.
function save(then = null) {
  next = then;
  warned = false;
  const body = { t: "form", type: form.type, id: form.id, base: form.base };
  try {
    Object.assign(body, asText ? { yaml: $("editor-text").value } : { raw: read() });
  } catch (error) {
    if (!(error instanceof Unfinished)) throw error;
    next = null;
    problems(error.message);
    for (let box = error.node.closest("details"); box; box = box.parentElement.closest("details")) box.open = true;
    return error.node.focus();
  }
  waiting = send(body) === false;
  if (waiting) problems("The connection is down, so this is not saved yet. It will be saved when the connection is back.");
  else say("Saving…");  // What was said of the last save is not true of this one.
}
$("editor-form").addEventListener("submit", (event) => { event.preventDefault(); save(); });
const after = (cmd) => () => save((ok) => { if (ok) { $("editor").close(); run(cmd()); } });
$("ed-preview").addEventListener("click", after(() => `build preview ${form.type} ${form.id}`));
$("ed-playtest").addEventListener("click", after(() => "build playtest"));
$("ed-publish").addEventListener("click", after(() => "build publish"));
