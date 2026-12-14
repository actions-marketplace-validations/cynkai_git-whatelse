// Only accept a repository root. Parsing an arbitrary URL first would normalize
// dot segments and could silently select a different repository.
function repositoryPath(input) {
  const clean = input.trim().replace(/^https:\/\/github\.com\//i, "").replace(/\/$/, "").replace(/\.git$/, "");
  const parts = clean.split("/");
  const [owner, repo] = parts;
  if (parts.length !== 2 || !/^[a-zA-Z0-9][a-zA-Z0-9-]{0,38}$/.test(owner) ||
      owner.endsWith("-") || !/^[a-zA-Z0-9._-]{1,100}$/.test(repo) || /^\.+$/.test(repo)) return null;
  return clean;
}

function branchPath(branch) {
  if (!/^[\p{L}\p{N}_][\p{L}\p{N}\p{M}._/+-]*$/u.test(branch) ||
      branch === "HEAD" || branch.includes("..") || branch.endsWith(".")) return null;
  const parts = branch.split("/");
  if (parts.some(part => !part || part.startsWith(".") || part.endsWith(".lock"))) return null;
  return parts.map(encodeURIComponent).join("/");
}

export function workflowEditor(repository, branch, yaml) {
  const path = repositoryPath(repository);
  const ref = branchPath(branch);
  if (!path || !ref) return {invalid: !path ? "repository" : "branch"};
  const url = new URL("https://github.com/" + path + "/new/" + ref);
  url.searchParams.set("filename", ".github/workflows/companion-files.yml");
  url.searchParams.set("value", yaml);
  return {href: url.href};
}

function enableEditor() {
  const panel = document.getElementById("github-editor");
  const repo = document.getElementById("github-repo");
  const branch = document.getElementById("github-branch");
  const workflow = document.getElementById("quick-start-workflow");
  const link = document.getElementById("open-github-editor");
  const error = document.getElementById("editor-error");

  function update() {
    const {href, invalid} = workflowEditor(repo.value, branch.value, workflow.value);
    const badRepo = invalid === "repository" && repo.value !== "";
    repo.setAttribute("aria-invalid", String(badRepo));
    branch.setAttribute("aria-invalid", String(invalid === "branch"));
    error.textContent = badRepo ? "Use owner/repo or https://github.com/owner/repo without a branch or PR path."
      : invalid === "branch" ? "Enter a branch like main or feature/docs. For other names, copy the workflow below." : "";
    if (href) link.href = href;
    else link.removeAttribute("href");
    link.setAttribute("aria-disabled", String(!href));
  }

  function reveal() {
    if (location.hash === "#github-editor") panel.open = true;
  }
  repo.addEventListener("input", update);
  branch.addEventListener("input", update);
  workflow.addEventListener("change", update);
  window.addEventListener("hashchange", reveal);
  window.addEventListener("pageshow", update);
  update();
  document.getElementById("editor-fallback").hidden = true;
  document.getElementById("editor-controls").hidden = false;
  reveal();
}

if (typeof document !== "undefined") enableEditor();
