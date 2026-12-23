// The connection to the server. It is made again whenever it is lost, until the player leaves.
import { $ } from "/static/dom.js";

let socket, retry = 0, farewell = false;

export function connect(receive) {
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  socket = new WebSocket(`${scheme}://${location.host}/play`);
  socket.onmessage = (event) => receive(JSON.parse(event.data));
  socket.onclose = () => {
    if (farewell) return;
    $("link").textContent = "Connection lost. Reconnecting…";
    setTimeout(() => connect(receive), Math.min(8000, 400 * 2 ** retry++));
  };
}

export const connected = () => { retry = 0; };
export const leaving = () => { farewell = true; };

// Whether it was sent. While the connection is down nothing is.
export function send(message) {
  if (socket?.readyState !== WebSocket.OPEN) return false;
  socket.send(JSON.stringify(message));
  return true;
}
