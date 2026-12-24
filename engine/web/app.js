// Where it all begins: the door, and what to do with each message from the server.
import { showAdmin } from "/static/admin.js";
import { command, recallHistory, showCompletions } from "/static/composer.js";
import "/static/controls.js";
import { $, el } from "/static/dom.js";
import { editorBack, editorRefused, editorSaved, openEditor } from "/static/editor.js";
import { connect, connected, leaving, send } from "/static/link.js";
import { keep, recall, remembering } from "/static/memory.js";
import { askPassword } from "/static/settings.js";
import { closeSheet } from "/static/sheet.js";
import { addLine, catchUp, follow, lastSeen } from "/static/transcript.js";
import { drawView } from "/static/view.js";

let joined = false;

function receive(message) {
  switch (message.t) {
    case "hello": return greet(message.game);
    case "joined": return enter(message);
    case "expired": keep("token", ""); document.body.dataset.stage = "door"; return;
    case "token": return keep("token", message.token);
    case "password_needed":
      $("password-row").hidden = false;
      $("door-note").textContent = "That name is known here. If it is yours, give its password.";
      return $("password").focus();
    case "refused": $("door-note").textContent = message.message; return;
    case "lines": return message.lines.forEach(addLine);
    case "sheet_over": return closeSheet();
    case "view": $("playtest").hidden = !message.playtest; return drawView(message.parts);
    case "complete": return showCompletions(message);
    case "ask_password": return askPassword();
    case "form": return openEditor(message, send, command);
    case "form_saved": return editorSaved(message);
    case "form_refused": return editorRefused(message);
    case "admin": return showAdmin(message);
    case "bye": return farewell(message.message);
  }
}

function greet(game) {
  connected();
  remembering(game.name);
  document.title = game.title;
  $("door-title").textContent = $("game-title").textContent = game.title;
  $("door-tagline").textContent = game.tagline;
  $("door-welcome").textContent = game.welcome;
  document.body.dataset.motif = game.theme.motif || "";
  document.body.dataset.gauge = game.theme.level || "";
  $("shortcuts").replaceChildren(...(game.shortcuts || []).map(({ label, cmd }) => {
    const node = el("button", { type: "button" }, label);
    node.dataset.cmd = cmd;
    return node;
  }));
  const token = recall("token");
  if (token) send({ t: "hello", token, seen: lastSeen() });
  else { document.body.dataset.stage = "door"; $("name").focus(); }
}

function enter(message) {
  if (message.token) keep("token", message.token);
  $("link").textContent = "";
  $("pw-user").value = message.player.name;
  document.body.dataset.stage = "world";
  catchUp(message.player.id, message.lines);
  editorBack();
  if (!joined) {
    joined = true;
    recallHistory();
    $("input").focus();
    follow();
  }
}

function farewell(words) {
  leaving();
  $("input").disabled = true;
  $("input").placeholder = "You have left.";
  $("link").textContent = words;
  $("offers").replaceChildren(el("button", { type: "button", id: "return" }, "Return"));
  $("return").addEventListener("click", () => location.reload());
  $("return").focus();
  follow();
}

$("door-form").addEventListener("submit", (event) => {
  event.preventDefault();
  $("door-note").textContent = "";
  send({ t: "start", name: $("name").value, password: $("password-row").hidden ? "" : $("password").value });
});
$("name").addEventListener("input", () => { $("password-row").hidden = true; });

connect(receive);
