import test from "node:test";
import assert from "node:assert/strict";

import {
  clearStoredSession,
  deleteAccount,
  exportAccountData,
  fetchAccountPrivacy,
  loadStoredSession,
  saveStoredSession
} from "../src/services/userApi.js";

function createMemoryStorage() {
  const map = new Map();
  return {
    async getItem(k) {
      return map.has(k) ? map.get(k) : null;
    },
    async setItem(k, v) {
      map.set(k, String(v));
    },
    async removeItem(k) {
      map.delete(k);
    },
    _dump() {
      return Object.fromEntries(map.entries());
    }
  };
}

function createMemorySecureStore() {
  const map = new Map();
  return {
    async getItemAsync(k) {
      return map.has(k) ? map.get(k) : null;
    },
    async setItemAsync(k, v) {
      map.set(k, String(v));
    },
    async deleteItemAsync(k) {
      map.delete(k);
    },
    _dump() {
      return Object.fromEntries(map.entries());
    }
  };
}

test("SecureStore token adapter migrates legacy AsyncStorage token cleanly and wipes on clear", async () => {
  const storage = createMemoryStorage();
  const secStore = createMemorySecureStore();

  // Simulate legacy v1 session stored unencrypted in AsyncStorage
  await storage.setItem(
    "nutriscan.auth.session.v1",
    JSON.stringify({
      access_token: "legacy_tok_1234567890",
      user: { id: 7, email: "alice@example.com", password_hash: "should_strip" }
    })
  );

  // Loading with SecureStore active upgrades token out of AsyncStorage cleanly without breaking login
  const loaded = await loadStoredSession(storage, secStore);
  assert.equal(loaded.access_token, "legacy_tok_1234567890");
  assert.equal(secStore._dump()["nutriscan.auth.token.v2"], "legacy_tok_1234567890");
  const upgradedMeta = JSON.parse(storage._dump()["nutriscan.auth.session.v1"]);
  assert.equal(upgradedMeta.access_token, undefined);
  assert.equal(upgradedMeta.token_in_secure_store, true);
  assert.equal(upgradedMeta.user.password_hash, undefined);

  // Saving new session writes token exclusively to SecureStore
  await saveStoredSession({ access_token: "fresh_tok_abc12345", user: { id: 7, password: "secret" } }, storage, secStore);
  assert.equal(secStore._dump()["nutriscan.auth.token.v2"], "fresh_tok_abc12345");
  const rawAfter = JSON.parse(storage._dump()["nutriscan.auth.session.v1"]);
  assert.equal(rawAfter.access_token, undefined);
  assert.equal(rawAfter.user.password, undefined);

  // Clear wipes both stores completely
  await clearStoredSession(storage, secStore);
  assert.equal(await loadStoredSession(storage, secStore), null);
  assert.equal(secStore._dump()["nutriscan.auth.token.v2"], undefined);
});

test("Account privacy, export and delete clients require valid params and clear session on delete", async () => {
  const storage = createMemoryStorage();
  const secStore = createMemorySecureStore();
  await saveStoredSession({ access_token: "tok_del_123456789", user: { id: 9 } }, storage, secStore);

  const mockFetch = async (url, init) => {
    if (url.endsWith("/account/privacy")) {
      return { ok: true, status: 200, text: async () => JSON.stringify({ data_collected: [] }) };
    }
    if (url.endsWith("/account/export")) {
      assert.equal(init.headers.Authorization, "Bearer tok_del_123456789");
      return { ok: true, status: 200, text: async () => JSON.stringify({ export_version: "v1" }) };
    }
    if (url.endsWith("/account/delete")) {
      const b = JSON.parse(init.body);
      assert.equal(b.confirm_text, "DELETE MY ACCOUNT");
      return { ok: true, status: 200, text: async () => JSON.stringify({ ok: true }) };
    }
    return { ok: false, status: 400, text: async () => "{}" };
  };

  const priv = await fetchAccountPrivacy({ fetchImpl: mockFetch, baseUrl: "http://localhost:8000" });
  assert.ok(priv.data_collected);
  const exp = await exportAccountData("tok_del_123456789", { fetchImpl: mockFetch, baseUrl: "http://localhost:8000" });
  assert.equal(exp.export_version, "v1");

  const delRes = await deleteAccount("tok_del_123456789", "Password123", "DELETE MY ACCOUNT", {
    fetchImpl: mockFetch,
    baseUrl: "http://localhost:8000",
    storage,
    secureStore: secStore
  });
  assert.equal(delRes.ok, true);
  assert.equal(await loadStoredSession(storage, secStore), null);
});
