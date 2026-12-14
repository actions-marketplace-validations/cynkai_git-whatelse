import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import test from "node:test";
import {workflowEditor} from "../demo-site/github-editor.mjs";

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
    "http://github.com/a/b", "https://github.com/other/repo/../../o/r", "a/b\\c"]) {
    assert.deepEqual(workflowEditor(input, "main", yaml), {invalid:"repository"}, input);
  }
});

test("the editor needs a branch name, not a local symbolic ref or URL fragment", () => {
  for (const branch of ["", "HEAD", "../main", "fix/../other", "/main", "main/", "main.",
    "-topic", "main//dev", ".hidden", "feature/.lock", "main.lock", "x\\y", "a%2fb",
    "main#fragment", "topic?x", "main&value=x", "new branch"]) {
    assert.deepEqual(workflowEditor("owner/repo", branch, yaml), {invalid:"branch"}, branch);
  }
});
