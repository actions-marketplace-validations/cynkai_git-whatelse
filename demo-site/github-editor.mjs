// Only accept a repository root. Parsing an arbitrary URL first would normalize
// dot segments and could silently select a different repository.
function repositoryPath(input) {
  const clean = input.trim().replace(/^https:\/\/github\.com\//i, "").replace(/\/$/, "").replace(/\.git$/, "");
  const parts = clean.split("/");
  const [owner, repo] = parts;
  if (parts.length !== 2 || !/^[a-zA-Z0-9][a-zA-Z0-9-]{0,38}$/.test(owner) ||
      owner.endsWith("-") || !/^[a-zA-Z0-9._-]{1,100}$/.test(repo) ||
      /^\.+$/.test(repo) || repo.endsWith(".git")) return null;
  return clean;
}

function branchPath(branch) {
  if (!/^[\p{L}\p{N}_][\p{L}\p{N}\p{M}._/+-]*$/u.test(branch) ||
      branch === "HEAD" || branch.includes("..") || branch.endsWith(".")) return null;
  const parts = branch.split("/");
  if (parts.some(part => !part || part.startsWith(".") || part.endsWith(".lock"))) return null;
  return parts.map(encodeURIComponent).join("/");
}

// Accept PR tabs and copied diff anchors, but never send a query or fragment.
export function publicPullRequest(input) {
  const match = /^https:\/\/github\.com\/([^/?#]+\/[^/?#]+)\/pull\/([1-9][0-9]{0,9})(?:\/(?:files|changes|checks|commits))?\/?(?:[?#].*)?$/i.exec(input.trim());
  if (!match || repositoryPath(match[1]) !== match[1]) return null;
  return {repository: match[1], number: Number(match[2])};
}

export async function findSource(pr, signal, request = fetch) {
  const {repository, number} = pr;
  const response = await request(`https://api.github.com/repos/${repository}/pulls/${number}`, {
    credentials: "omit", referrerPolicy: "no-referrer", redirect: "error", cache: "no-store", signal,
  });
  if (response.status === 403 || response.status === 429) {
    return {error: "GitHub limited or denied this lookup. Try again later or enter owner/repo and branch."};
  }
  if (response.status === 404) {
    return {error: "Public PR not found. Check the URL or enter the source owner/repo and branch for a private PR."};
  }
  if (!response.ok) throw new Error("PR lookup failed");
  const data = await response.json();
  const base = data?.base?.repo?.full_name;
  if (data?.number !== number || typeof base !== "string" || base.toLowerCase() !== repository.toLowerCase()) {
    return {error: "GitHub returned a different PR. Check the URL."};
  }
  if (data.state !== "open") return {error: "Use an open pull request. This PR is no longer open."};
  const source = data.head?.repo?.full_name;
  const ref = data.head?.ref;
  if (typeof source !== "string" || repositoryPath(source) !== source ||
      typeof ref !== "string" || !branchPath(ref)) {
    return {error: "The source repository or branch is unavailable or unsupported. Check the PR and copy the workflow manually."};
  }
  return {repository: source, branch: ref};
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
  const lookup = document.getElementById("lookup-pr");
  const status = document.getElementById("pr-status");
  const checks = document.getElementById("pr-checks");
  let pr, source, pending;

  function update() {
    const {href, invalid} = pr && !source ? {} :
      workflowEditor(source?.repository ?? repo.value, source?.branch ?? branch.value.trim(), workflow.value);
    const badRepo = invalid === "repository" && repo.value !== "";
    repo.setAttribute("aria-invalid", String(badRepo));
    branch.setAttribute("aria-invalid", String(invalid === "branch"));
    error.textContent = badRepo ? "Use owner/repo, a GitHub repository URL or https://github.com/owner/repo/pull/123."
      : invalid === "branch" ? "Enter a branch like main or feature/docs. For other names, copy the workflow below." : "";
    if (href) link.href = href;
    else link.removeAttribute("href");
    link.setAttribute("aria-disabled", String(!href));
    document.getElementById("pr-result").hidden = !source;
    if (source) checks.href = `https://github.com/${pr.repository}/pull/${pr.number}/checks`;
    else checks.removeAttribute("href");
  }

  function reset() {
    pending?.abort();
    pending = source = null;
    pr = publicPullRequest(repo.value);
    branch.closest("label").hidden = !!pr;
    document.getElementById("pr-lookup").hidden = !pr;
    lookup.disabled = false;
    status.textContent = "";
    status.removeAttribute("data-found");
    update();
  }

  lookup.addEventListener("click", async () => {
    if (!pr || pending) return;
    reset();
    const controller = new AbortController();
    pending = controller;
    const timeout = setTimeout(() => controller.abort(), 12000);
    lookup.disabled = true;
    status.textContent = "Looking up the source branch on GitHub…";
    try {
      const result = await findSource(pr, controller.signal);
      if (pending !== controller) return;
      if (result.error) {
        status.textContent = result.error;
        return;
      }
      source = result;
      const fork = source.repository.toLowerCase() !== pr.repository.toLowerCase();
      status.textContent = `PR #${pr.number} uses branch ${source.branch} in ${fork ? "the fork " : ""}${source.repository}. Check that you can commit there.`;
      status.setAttribute("data-found", "");
      update();
    } catch {
      if (pending === controller) status.textContent = "Could not reach GitHub. Retry or enter the source owner/repo and branch.";
    } finally {
      clearTimeout(timeout);
      if (pending === controller) {
        pending = null;
        lookup.disabled = false;
      }
    }
  });

  function reveal() {
    if (location.hash === "#github-editor") panel.open = true;
  }
  repo.addEventListener("input", reset);
  branch.addEventListener("input", update);
  workflow.addEventListener("change", update);
  window.addEventListener("hashchange", reveal);
  window.addEventListener("pageshow", reset);
  reset();
  document.getElementById("editor-fallback").hidden = true;
  document.getElementById("editor-controls").hidden = false;
  reveal();
}

if (typeof document !== "undefined") enableEditor();
