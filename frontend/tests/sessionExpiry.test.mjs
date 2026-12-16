import test from "node:test";
import assert from "node:assert/strict";
import { shouldHandleSessionExpiry } from "../src/sessionExpiry.mjs";

test("handles unauthorized responses from authenticated API routes", () => {
  assert.equal(shouldHandleSessionExpiry(401, "/messages"), true);
  assert.equal(shouldHandleSessionExpiry(401, "/api/messages/12?folder=inbox"), true);
});

test("does not treat forbidden or server errors as session expiry", () => {
  assert.equal(shouldHandleSessionExpiry(403, "/messages"), false);
  assert.equal(shouldHandleSessionExpiry(500, "/messages"), false);
});

test("preserves login, initial identity check, and explicit logout behavior", () => {
  for (const path of ["/auth/login", "/api/auth/login", "/auth/me", "/auth/logout", "/auth/logout-all"]) {
    assert.equal(shouldHandleSessionExpiry(401, path), false, path);
  }
});

test("does not react to malformed request paths", () => {
  assert.equal(shouldHandleSessionExpiry(401, ""), false);
  assert.equal(shouldHandleSessionExpiry(401, null), false);
  assert.equal(shouldHandleSessionExpiry(200, "/messages"), false);
});
