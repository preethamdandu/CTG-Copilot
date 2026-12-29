// Helpers shared by every page. Nothing is sent anywhere.
"use strict";

const byId = (id) => document.getElementById(id);
const title = (word) => word[0].toUpperCase() + word.slice(1);

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function loadScript(address) {
  return new Promise((resolve, reject) => {
    const file = el("script");
    file.src = address;
    file.addEventListener("load", () => { file.remove(); resolve(); });
    file.addEventListener("error", () => { file.remove(); reject(new Error(address)); });
    document.head.append(file);
  });
}

function lasting(seconds) {
  const [minutes, rest] = [Math.floor(seconds / 60), Math.round(seconds % 60)];
  return minutes === 0 ? `${rest} s` : seconds >= 600 || rest === 0 ? `${Math.round(seconds / 60)} min` : `${minutes} min ${rest} s`;
}
