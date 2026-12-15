import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import test from "node:test";
import {caseFromHash, matchingTrials, replayCommand} from "../demo-site/replay.mjs";

const projects = JSON.parse(readFileSync(new URL("../demo-site/replay.json", import.meta.url)));

test("every recorded change has a stable link for each mode", () => {
  for (const project of projects) {
    for (const trial of project.trials) {
      for (const mode of ["standard", "broader"]) {
        const hash = "#" + trial.oid + (mode === "broader" ? "-broader" : "");
        const selected = caseFromHash(projects, hash);
        assert.equal(selected.project, project);
        assert.equal(selected.trial, trial);
        assert.equal(selected.mode, mode);
        const command = replayCommand(selected.trial, mode);
        assert.ok(command.includes("--revision " + trial.oid + " --history 151 --lookback 150 --trials 1"));
        assert.equal(command.includes("--broader"), mode === "broader");
        assert.ok(command.endsWith("--examples"));
      }
    }
  }
});

test("the two filters partition each project, preserving newest-first order", () => {
  for (const project of projects) {
    for (const mode of ["standard", "broader"]) {
      const rows = matchingTrials(project, mode, "all");
      const found = matchingTrials(project, mode, "found");
      const missed = matchingTrials(project, mode, "missed");
      const key = mode === "standard" ? "status" : "broader_status";
      assert.ok(found.length && missed.length);
      assert.deepEqual(rows, project.trials);
      assert.deepEqual(found, rows.filter(row => row[key] === "recommended"));
      assert.deepEqual(missed, rows.filter(row => row[key] !== "recommended"));
    }
  }
});

test("the opening example is reproducible and fragments cannot supply command arguments", () => {
  for (const hash of ["", "#try-replay", "#unknown; echo", "#" + "f".repeat(40) + "-broader;cmd"]) {
    const {trial, mode} = caseFromHash(projects, hash);
    assert.equal(trial.standard[0], "tests/test_metadata.py");
    assert.equal(mode, "standard");
    assert.equal(trial.pair.together, 8);
    assert.equal(trial.pair.trigger_commits, 12);
    assert.doesNotMatch(replayCommand(trial, mode), /[;#]/);
  }
});
