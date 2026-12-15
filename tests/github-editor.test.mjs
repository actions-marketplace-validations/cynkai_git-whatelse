import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import test from "node:test";
import {findSource, publicPullRequest, workflowEditor} from "../demo-site/github-editor.mjs";

const yaml = readFileSync(new URL("../examples/companion-files.yml", import.meta.url), "utf8");

test("the editor opens a new workflow with the exact selected YAML", () => {
  for (const input of ["owner/repo", "https://github.com/owner/repo/", " https://github.com/owner/repo.git "]) {
    const content = yaml + "# a+b & c=d %23 #끝\n";
    const url = new URL(workflowEditor(input, "feature/api+문서", content).href);
    assert.equal(url.origin, "https://github.com");
    assert.equal(url.hash, "");
    assert.equal(url.pathname, "/owner/repo/new/feature/api%2B%EB%AC%B8%EC%84%9C");
    assert.deepEqual([...url.searchParams], [
      ["filename", ".github/workflows/companion-files.yml"], ["value", content],
    ]);
  }
});

test("ambiguous repository inputs never create a destination", () => {
  for (const input of ["", "owner", "a/..", "a/.", "a/b/c", "o/r?x", "o/r#x", "a/b%2fc",
    "https://github.com.example.com/a/b", "https://user@github.com/a/b", "//github.com/a/b",
    "http://github.com/a/b", "https://github.com/other/repo/../../o/r", "a/b\\c", "a/b.git.git"]) {
    assert.deepEqual(workflowEditor(input, "main", yaml), {invalid:"repository"}, input);
  }
});

const pr = {repository: "Acme/project", number: 42};
const openPR = {
  number: 42, state: "open", base: {repo: {full_name: "acme/project"}},
  head: {repo: {full_name: "dev/fork"}, ref: "feature/문서+tests"},
};

test("only public GitHub PR addresses select lookup mode", () => {
  for (const suffix of ["", "/", "/files#diff-123", "/changes?diff=split", "/checks", "/commits/"]) {
    assert.deepEqual(publicPullRequest(" https://github.com/Acme/project/pull/42" + suffix + " "), pr);
  }
  for (const input of ["Acme/project", "github.com/a/b/pull/1", "https://github.com.evil.test/a/b/pull/1",
    "https://user@github.com/a/b/pull/1", "https://github.com/a/../pull/1",
    "https://github.com/a/b.git/pull/1", "https://github.com/a%2fb/c/pull/1",
    ...["0", "-1", "012", "1e1", "1/other", "1/../2", "1.patch", "1%2f2"].map(n => "https://github.com/a/b/pull/" + n)]) {
    assert.equal(publicPullRequest(input), null, input);
  }
});

test("lookups use anonymous GitHub requests and target the fork's branch", async () => {
  const signal = new AbortController().signal;
  const source = await findSource(pr, signal, async (url, options) => {
    assert.equal(url, "https://api.github.com/repos/Acme/project/pulls/42");
    assert.deepEqual(options, {
      credentials: "omit", referrerPolicy: "no-referrer", redirect: "error", cache: "no-store", signal,
    });
    return {ok: true, json: async () => openPR};
  });
  assert.deepEqual(source, {repository: "dev/fork", branch: "feature/문서+tests"});
  const link = workflowEditor(source.repository, source.branch, yaml);
  assert.equal(new URL(link.href).pathname, "/dev/fork/new/feature/%EB%AC%B8%EC%84%9C%2Btests");
});

test("never offer a destination for a mismatched, closed or unavailable PR", async () => {
  for (const overrides of [{state:"closed"}, {number:43}, {base:{repo:{full_name:"other/app"}}},
    {head:null}, {head:{repo:null, ref:"main"}},
    {head:{...openPR.head, ref:"fix/../main"}}, {head:{...openPR.head, ref:42}},
    {head:{...openPR.head, repo:{full_name:"https://github.com/o/r"}}}]) {
    const response = {ok: true, json: async () => ({...openPR, ...overrides})};
    const result = await findSource(pr, undefined, async () => response);
    assert.ok(result.error);
    assert.equal(result.repository, undefined);
  }
  for (const status of [403, 404, 429]) {
    const result = await findSource(pr, undefined, async () => ({status}));
    assert.match(result.error, /owner\/repo/);
  }
  await assert.rejects(findSource(pr, undefined, async () => ({status: 500})));
});

test("the editor needs a branch name, not a local symbolic ref or URL fragment", () => {
  for (const branch of ["", "HEAD", "../main", "fix/../other", "/main", "main/", "main.",
    "-topic", "main//dev", ".hidden", "feature/.lock", "main.lock", "x\\y", "a%2fb",
    "main#fragment", "topic?x", "main&value=x", "new branch"]) {
    assert.deepEqual(workflowEditor("owner/repo", branch, yaml), {invalid:"branch"}, branch);
  }
});
