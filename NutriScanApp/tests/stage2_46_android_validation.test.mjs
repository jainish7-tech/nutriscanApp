import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const APP_ROOT = path.resolve(import.meta.dirname, "..");

test("Stage 2.46 Gradle 9 compatibility plugin patches VersionNumber.parse safely", () => {
  const { patchOnnxRuntimeBuildGradle } = require(
    path.join(APP_ROOT, "plugins", "withOnnxRuntimeGradleFix.js")
  );

  const sampleGradle = [
    "dependencies {",
    '  extractLibs "com.microsoft.onnxruntime:onnxruntime-android:latest.integration@aar"',
    '  if (VersionNumber.parse(REACT_NATIVE_VERSION) < VersionNumber.parse("0.71")) {',
    '    extractLibs "com.facebook.fbjni:fbjni:+:headers"',
    "  }",
    "}"
  ].join("\n");

  const patched = patchOnnxRuntimeBuildGradle(sampleGradle);
  assert.ok(!patched.includes("VersionNumber"), "VersionNumber reference must be removed for Gradle 9");
  assert.match(patched, /REACT_NATIVE_VERSION\.tokenize\('\.'\)/);

  // Idempotent when applied a second time
  assert.equal(patchOnnxRuntimeBuildGradle(patched), patched);

  // Confirm live node_modules gradle snippet matches exact legacy target before EAS prebuild
  const ortGradlePath = path.join(
    APP_ROOT,
    "node_modules",
    "onnxruntime-react-native",
    "android",
    "build.gradle"
  );
  const liveSrc = fs.readFileSync(ortGradlePath, "utf8");
  const livePatched = patchOnnxRuntimeBuildGradle(liveSrc);
  assert.ok(!livePatched.includes("VersionNumber"), "Patched ORT build.gradle must have zero VersionNumber calls");
});

test("Stage 2.46 Expo config registers Gradle 9 fix plugin alongside ONNX and camera plugins", () => {
  const appCfg = JSON.parse(fs.readFileSync(path.join(APP_ROOT, "app.json"), "utf8"));
  const easCfg = JSON.parse(fs.readFileSync(path.join(APP_ROOT, "eas.json"), "utf8"));
  const pkg = JSON.parse(fs.readFileSync(path.join(APP_ROOT, "package.json"), "utf8"));

  assert.ok(appCfg.expo.plugins.includes("onnxruntime-react-native"));
  assert.ok(appCfg.expo.plugins.includes("./plugins/withOnnxRuntimeGradleFix.js"));
  assert.ok(pkg.dependencies["onnxruntime-react-native"]);
  assert.equal(easCfg.build.preview.android.buildType, "apk");
  assert.equal(easCfg.build["preview-lan"].android.buildType, "apk");
});
