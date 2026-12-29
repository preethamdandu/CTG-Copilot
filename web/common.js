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
