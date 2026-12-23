// What this browser remembers for a player. It may not be allowed to remember anything.
// Keys begin with "mud." because that was this project's name, and players' sign-ins are kept under them.
let game = "";
export const remembering = (name) => { game = name; };

const read = (key) => { try { return localStorage.getItem(key) || ""; } catch { return ""; } };
const write = (key, value) => { try { localStorage.setItem(key, value); } catch { /* private mode */ } };

// For this game only, and for every game.
export const recall = (name) => read(`mud.${game}.${name}`);
export const keep = (name, value) => write(`mud.${game}.${name}`, value);
export const recallShared = (name) => read(`mud.${name}`);
export const keepShared = (name, value) => write(`mud.${name}`, value);
