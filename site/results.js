"use strict";

const table = document.querySelector("#leaderboard");
const statusLine = document.querySelector("#result-status");
const suite = document.querySelector("#suite");
const section = document.querySelector("#section");
const track = document.querySelector("#track");
const body = table.querySelector("tbody");
const score = ({ passed, total }) => `${passed}/${total}`;

function render(results) {
  const matching = results.filter(row => row.track === track.value && row.section === section.value && (!suite.value || row.suite === suite.value));
  body.replaceChildren();
  for (const result of matching) {
    const row = body.insertRow();
    for (const text of [result.model, result.arm, result.suite, score(result.bare), score(result.reference)]) {
      row.insertCell().textContent = text;
    }
    const cell = row.insertCell();
    if (result.artifact.startsWith("https://")) {
      const link = document.createElement("a");
      link.href = result.artifact;
      link.textContent = "Evidence";
      cell.append(link);
    }
  }
  table.hidden = matching.length === 0;
  statusLine.textContent = results.length === 0
    ? "No scored benchmark runs have been published."
    : matching.length === 0 ? "No runs match these filters." : "";
}

fetch("results.json").then(response => {
  if (!response.ok) throw new Error("Results could not be loaded");
  return response.json();
}).then(results => {
  for (const name of [...new Set(results.map(row => row.suite))].sort()) {
    suite.add(new Option(name, name));
  }
  suite.addEventListener("change", () => render(results));
  section.addEventListener("change", () => render(results));
  track.addEventListener("change", () => render(results));
  render(results);
}).catch(() => {
  statusLine.textContent = "Results could not be loaded.";
});
