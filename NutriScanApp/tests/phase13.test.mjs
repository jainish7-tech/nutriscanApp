import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

import { DEFAULT_LAN_API_URL, resolveApiBaseUrl } from "../src/services/foodApi.js";

test("resolveApiBaseUrl rejects localhost/127.0.0.1 and preserves valid EXPO_PUBLIC_API_URL", () => {
  assert.equal(resolveApiBaseUrl("http://localhost:8000"), DEFAULT_LAN_API_URL);
  assert.equal(resolveApiBaseUrl("http://127.0.0.1:8000/"), DEFAULT_LAN_API_URL);
  assert.equal(resolveApiBaseUrl("https://api.nutriscan.example.com/"), "https://api.nutriscan.example.com");
  assert.equal(resolveApiBaseUrl("http://10.72.22.198:8000/"), "http://10.72.22.198:8000");
});

test("Phase 13 Android preview APK configuration & minimal permissions verified", () => {
  const root = path.resolve(import.meta.dirname, "..");
  const appCfg = JSON.parse(fs.readFileSync(path.join(root, "app.json"), "utf8"));
  const easCfg = JSON.parse(fs.readFileSync(path.join(root, "eas.json"), "utf8"));

  assert.equal(appCfg.expo.name, "NutriScan");
  assert.equal(appCfg.expo.android.package, "com.nutriscan.app");
  assert.ok(appCfg.expo.android.versionCode >= 1);
  assert.ok(appCfg.expo.android.permissions.includes("android.permission.CAMERA"));
  assert.ok(appCfg.expo.android.permissions.includes("android.permission.INTERNET"));
  assert.ok(appCfg.expo.android.blockedPermissions.includes("android.permission.RECORD_AUDIO"));

  const camPlugin = appCfg.expo.plugins.find((p) => Array.isArray(p) && p[0] === "expo-camera");
  assert.ok(camPlugin && camPlugin[1].recordAudioAndroid === false);

  assert.equal(easCfg.build.preview.android.buildType, "apk");
  assert.equal(easCfg.build["preview-lan"].android.buildType, "apk");
  assert.equal(easCfg.build.production.android.buildType, "app-bundle");
});
