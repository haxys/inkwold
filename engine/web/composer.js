// The command line: what is typed, what was typed before, and what could finish it.
import { $, el } from "/static/dom.js";
import { send } from "/static/link.js";
import { keep, recall } from "/static/memory.js";
import { echo } from "/static/transcript.js";

const input = $("input"), completions = $("completions");
let history = [], historyAt = 0, draft = "", options = [], picked = -1;

export function recallHistory() {
  try { history = JSON.parse(recall("history") || "[]"); } catch { history = []; }
  historyAt = history.length;
}

export function command(cmd, label) {
  if (cmd.endsWith(" ")) { input.value = cmd; input.focus(); return; }
  echo(label || cmd.replace(/#\S+/g, "").trim());
  send({ t: "line", text: cmd });
}
$("composer").addEventListener("submit", (event) => {
  event.preventDefault();
  const words = input.value.trim();
  hideCompletions();
  if (!words) return;
  echo(words);
  send({ t: "line", text: words });
  if (history.at(-1) !== words) history.push(words);
  history = history.slice(-100);
  keep("history", JSON.stringify(history));
  historyAt = history.length;
  input.value = "";
  delete input.dataset.tried;
});

input.addEventListener("input", () => {
  historyAt = history.length;
  if (input.value.trim().length > 1) send({ t: "complete", text: input.value });
  else hideCompletions();
});

input.addEventListener("keydown", (event) => {
  const open = !completions.hidden;
  if (event.key === "Tab" && !event.shiftKey && input.value.trim()) {
    if (open) { event.preventDefault(); accept(picked < 0 ? 0 : picked); }
    else if (input.selectionStart === input.value.length && input.dataset.tried !== input.value) {
      event.preventDefault();
      input.dataset.tried = input.value;
      send({ t: "complete", text: input.value });
    } else if ($("urgent").childElementCount) {
      event.preventDefault();  // Something is about to happen, and this is where the answer goes.
    }
  } else if (event.key === "Enter" && open && picked >= 0) {
    event.preventDefault();
    accept(picked);
  } else if (event.key === "Escape") {
    if (open) hideCompletions(); else input.value = "";
  } else if (event.key === "ArrowUp" || event.key === "ArrowDown") {
    const step = event.key === "ArrowUp" ? -1 : 1;
    event.preventDefault();
    if (open && (picked >= 0 || step > 0)) return pick(picked + step);
    hideCompletions();
    if (historyAt === history.length) draft = input.value;
    historyAt = Math.max(0, Math.min(history.length, historyAt + step));
    input.value = history[historyAt] ?? draft;
  }
});
input.addEventListener("blur", () => setTimeout(hideCompletions, 150));

export function showCompletions(message) {
  const chosen = options[picked];
  options = message.for === input.value ? message.options.filter((o) => o !== input.value) : [];
  picked = -1;
  // Tab was pressed for this, and there is only one thing that it can mean.
  if (options.length === 1 && input.dataset.tried === input.value) return accept(0);
  completions.replaceChildren(...options.map((option, index) => {
    const item = el("li", { role: "option", id: `option-${index}`, "aria-selected": "false" }, option);
    item.addEventListener("mousedown", (event) => { event.preventDefault(); accept(index); });
    return item;
  }));
  completions.hidden = !options.length;
  input.setAttribute("aria-expanded", String(!!options.length));
  pick(options.indexOf(chosen));  // A second, slower answer leaves what was picked alone.
}
function hideCompletions() { showCompletions({ for: null, options: [] }); }
function pick(index) {
  picked = Math.max(-1, Math.min(options.length - 1, index));
  [...completions.children].forEach((item, i) => item.setAttribute("aria-selected", String(i === picked)));
  if (picked >= 0) input.setAttribute("aria-activedescendant", `option-${picked}`);
  else input.removeAttribute("aria-activedescendant");
}
function accept(index) {
  input.value = options[index];
  hideCompletions();
  if (input.value.endsWith(" ")) send({ t: "complete", text: input.value });
}
