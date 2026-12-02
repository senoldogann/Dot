import assert from "node:assert/strict";
import { test } from "node:test";
import { passkeyHost } from "../../src/dotagent/server/static/js/paymentproof.js";

test("a passkey is offered only at a name, never at an IP address WebAuthn refuses (item 2379)", () => {
  assert.equal(passkeyHost("127.0.0.1"), false);
  assert.equal(passkeyHost("100.101.102.103"), false);
  assert.equal(passkeyHost("[::1]"), false);
  assert.equal(passkeyHost("::1"), false);
  assert.equal(passkeyHost("mac.tailnet.ts.net"), true);
  assert.equal(passkeyHost("localhost"), true);
});
