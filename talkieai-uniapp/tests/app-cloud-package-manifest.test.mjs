import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";

const manifestPath = new URL("../src/manifest.json", import.meta.url);
const manifestSource = fs.readFileSync(manifestPath, "utf8");

test("cloud package manifest does not declare unused SDK plugins", () => {
  assert.doesNotMatch(manifestSource, /"sdkConfigs"\s*:/);
  assert.doesNotMatch(manifestSource, /"speech"\s*:\s*\{\s*\}/);
  assert.doesNotMatch(manifestSource, /"ad"\s*:\s*\{\s*\}/);
});

test("Android permission entries contain one valid manifest element each", () => {
  const permissionLines = [...manifestSource.matchAll(/^\s*"(<uses-(?:permission|feature)[^"]*(?:\\"[^"]*)*\/>)",?\s*$/gm)]
    .map((match) => match[1]);

  assert.ok(permissionLines.length > 0, "expected Android manifest permission entries");
  for (const entry of permissionLines) {
    assert.doesNotMatch(entry, /<!--|-->/);
  }
  assert.doesNotMatch(manifestSource, /^\s*""\s*,?\s*$/m);
});
