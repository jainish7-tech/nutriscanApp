import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

import { loadStoredSession, saveStoredSession } from "../src/services/userApi.js";

test("Phase 12 Expo APK config, SecureStore plugin & index binding are configured properly", () => {
  const root = path.resolve(import.meta.dirname, "..");
  const pkg = JSON.parse(fs.readFileSync(path.join(root, "package.json"), "utf8"));
  const appCfg = JSON.parse(fs.readFileSync(path.join(root, "app.json"), "utf8"));
  const easCfg = JSON.parse(fs.readFileSync(path.join(root, "eas.json"), "utf8"));
  const indexSrc = fs.readFileSync(path.join(root, "index.js"), "utf8");

  assert.ok(pkg.dependencies["expo-secure-store"], "expo-secure-store must be installed in dependencies");
  assert.equal(appCfg.expo.android.package, "com.nutriscan.app");
  assert.ok(appCfg.expo.android.versionCode >= 1);
  assert.ok(appCfg.expo.plugins.includes("expo-secure-store"));
  assert.equal(easCfg.build.preview.android.buildType, "apk");
  assert.ok(!easCfg.build.production.env.EXPO_PUBLIC_API_URL.includes("localhost"));
  assert.ok(!easCfg.build.production.env.EXPO_PUBLIC_API_URL.includes("10.72."));
  assert.ok(!easCfg.build.production.env.EXPO_PUBLIC_API_URL.includes("10.199."));
  assert.match(indexSrc, /expo-secure-store/);
  assert.match(indexSrc, /__NUTRISCAN_SECURE_STORE__/);
});

test("SecureStore read/write failure handling never leaks raw token into AsyncStorage", async () => {
  const mem = new Map();
  const storage = {
    async getItem(k) { return mem.has(k) ? mem.get(k) : null; },
    async setItem(k, v) { mem.set(k, String(v)); },
    async removeItem(k) { mem.delete(k); }
  };
  const brokenSecureStore = {
    async getItemAsync() { throw new Error("Keystore locked"); },
    async setItemAsync() { throw new Error("Keystore locked"); },
    async deleteItemAsync() { throw new Error("Keystore locked"); }
  };

  await saveStoredSession({ access_token: "tok_secret_999", user: { id: 1, email: "u@example.com" } }, storage, brokenSecureStore);
  const stored = JSON.parse(mem.get("nutriscan.auth.session.v1"));
  assert.equal(stored.access_token, undefined);
  assert.equal(stored.token_in_secure_store, true);

  // When SecureStore read fails, loadStoredSession safely returns null instead of crashing
  const res = await loadStoredSession(storage, brokenSecureStore);
  assert.equal(res, null);
});
