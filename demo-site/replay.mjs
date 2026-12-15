const featured = "b1c439b0f1fb1a8c541a5f0770946983c5d38b8c";
const methods = {standard: "Default", broader: "Broader", frequency: "Frequency"};
const reasons = {
  unseen_in_history: "The hidden file never appeared in the eligible history.",
  no_cochanges: "The hidden file never changed alongside the visible paths in eligible history.",
  below_threshold: "The evidence fell below the suggestion thresholds.",
  outside_top: "The file qualified, but ranked below the top three.",
};

export function matchingTrials(project, mode, filter) {
  return project.trials.filter(row =>
    filter === "all" || row[mode].includes(row.hidden) === (filter === "found"));
}

export function replayCommand(row, mode) {
  const wider = mode === "broader" ? " --broader" : "";
  return `git whatelse replay --no-config --revision ${row.oid} --history 151 --lookback 150 --trials 1${wider} --examples`;
}

export function caseFromHash(projects, hash) {
  const [, oid = featured, wider] = /^#([a-f0-9]{40})(-broader)?$/.exec(hash) || [];
  const project = projects.find(p => p.trials.some(row => row.oid === oid)) || projects[0];
  const trial = project.trials.find(row => row.oid === oid);
  return {project, trial: trial || project.trials[0], mode: trial && wider ? "broader" : "standard"};
}

const byId = id => document.getElementById(id);

function showPaths(id, paths, hidden) {
  const list = byId(id);
  list.replaceChildren(...paths.map(path => {
    const item = document.createElement("li");
    const code = document.createElement("code");
    code.textContent = path;
    if (path === hidden) item.className = "match";
    item.append(code);
    return item;
  }));
  list.hidden = !paths.length;
}

function showSample(project, mode) {
  const scores = byId("scores");
  scores.replaceChildren();
  for (const [method, name] of Object.entries(methods)) {
    const hits = matchingTrials(project, method, "found").length;
    const row = document.createElement("div");
    const term = document.createElement("dt");
    term.textContent = name;
    const count = document.createElement("dd");
    count.textContent = hits + "/" + project.trials.length;
    const meter = document.createElement("span");
    meter.style.setProperty("--share", 100 * hits / project.trials.length + "%");
    if (method === mode) row.className = "active";
    row.append(term, count);
    count.prepend(meter);
    scores.append(row);
  }
  const volume = project.trials.reduce((n, row) => n + row[mode].length, 0);
  byId("volume").textContent = `${methods[mode]} mode displayed ${volume} suggestions across all ${project.trials.length} changes.`;
}

function showTrial(project, row, mode) {
  const repoUrl = "https://github.com/" + project.repo;
  showPaths("visible", row.visible);
  byId("commit").href = repoUrl + "/commit/" + row.oid;
  byId("commit").textContent = "View commit " + row.oid.slice(0, 8) + " ↗";
  byId("hidden-path").textContent = row.hidden;
  const rank = row[mode].indexOf(row.hidden) + 1;
  const verdict = byId("verdict");
  verdict.dataset.status = rank ? "recommended" : "below_threshold";
  verdict.textContent = rank ? "Found at rank " + rank + "." :
    row[mode].length ? "Missed the hidden file." : "No suggestions for this change.";
  showPaths("ranked", row[mode], row.hidden);
  const status = mode === "broader" ? row.broader_status : row.status;
  const reason = byId("reason");
  reason.textContent = reasons[status] || "";
  const earlier = byId("earlier");
  earlier.replaceChildren();
  const pair = mode === "broader" && "broader_pair" in row ? row.broader_pair : row.pair;
  if (pair) {
    const {trigger, together, trigger_commits, evidence} = pair;
    const path = document.createElement("code");
    path.textContent = trigger;
    reason.append(reason.textContent ? " " : "", "The hidden file changed with ", path,
      ` in ${together} of ${trigger_commits} earlier edits (${Math.round(together / trigger_commits * 100)}%).`);
    if (evidence.length) earlier.append("Earlier commits ");
    for (const oid of evidence) {
      const link = document.createElement("a");
      link.href = repoUrl + "/commit/" + oid;
      link.textContent = oid.slice(0, 8);
      earlier.append(link, " ");
    }
  }
  const frequencyRank = row.frequency.indexOf(row.hidden) + 1;
  byId("frequency-verdict").textContent = frequencyRank ?
    "Frequency alone found the file at rank " + frequencyRank + "." :
    "The hidden file was absent from the frequency shortlist.";
  showPaths("frequent", row.frequency, row.hidden);
  byId("repository").href = repoUrl;
  byId("repository").textContent = project.repo;
  byId("reproduce").textContent = replayCommand(row, mode);
}

function browse(projects) {
  const project = byId("project");
  const mode = byId("mode");
  const filter = byId("filter");
  for (const item of projects) project.add(new Option(item.repo, item.repo));

  let current;
  function render(offset = 0, keepAnchor = false) {
    const data = projects[project.selectedIndex];
    const rows = matchingTrials(data, mode.value, filter.value);
    const position = Math.max(0, rows.indexOf(current));
    const index = (position + offset + rows.length) % rows.length;
    current = rows[index];
    byId("position").textContent = `${index + 1} / ${rows.length}`;
    showTrial(data, current, mode.value);
    showSample(data, mode.value);
    const suffix = mode.value === "broader" ? "-broader" : "";
    if (!keepAnchor) {
      history.replaceState(null, "", "#" + current.oid + suffix);
    }
  }

  function restore() {
    if (location.hash === "#try-replay" && current) return;
    const selected = caseFromHash(projects, location.hash);
    current = selected.trial;
    project.value = selected.project.repo;
    mode.value = selected.mode;
    filter.value = "all";
    render(0, location.hash === "#try-replay");
  }

  byId("prev").addEventListener("click", () => render(-1));
  byId("next").addEventListener("click", () => render(1));
  project.addEventListener("change", () => render());
  filter.addEventListener("change", () => render());
  mode.addEventListener("change", () => {
    // Keep the same commit visible when changing how it is scored.
    filter.value = "all";
    render();
  });
  window.addEventListener("hashchange", restore);
  restore();
  byId("explorer").hidden = false;
  byId("load").hidden = true;
  if (location.hash === "#try-replay") byId("try-replay").scrollIntoView();
}

async function startReplay() {
  const copy = byId("copy-replay");
  copy.hidden = false;
  copy.addEventListener("click", async () => {
    const field = byId("replay-command");
    try {
      await navigator.clipboard.writeText(field.value);
      byId("copy-status").textContent = "Replay command copied.";
    } catch {
      field.focus();
      field.select();
      byId("copy-status").textContent = "Command selected. Copy it into your terminal.";
    }
  });
  try {
    const response = await fetch("./replay.json");
    if (!response.ok) throw new Error("Replay data unavailable");
    browse(await response.json());
  } catch {
    byId("load").textContent = "Recorded changes could not load. Retry or use the local replay command below.";
  }
}

if (typeof document !== "undefined") startReplay();
