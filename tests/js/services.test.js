// The services Dot knows by their address (the owner's grouped approval card of 2026-11-28): a step on their page is
// asked under the service's mark, an account's page an agent linked shows as the service's mark and the handle, and
// "Allow all" answers the waiting steps of one run that may hold. The phone's ServiceRules.swift holds the same cases.

import assert from "node:assert/strict";
import test from "node:test";

import { allowAllGroup, profileOf, serviceAction, serviceOfUrl } from "../../src/dotagent/server/static/js/services.js";

test("a page of a known service is read from its address alone, a subdomain of it too", () => {
  assert.equal(serviceOfUrl("https://x.com/compose/post"), "x");
  assert.equal(serviceOfUrl("https://mobile.twitter.com/home"), "x");
  assert.equal(serviceOfUrl("https://github.com/senoldogann/Dot/pull/1"), "github");
  assert.equal(serviceOfUrl("https://tr.linkedin.com/in/someone"), "linkedin");
  assert.equal(serviceOfUrl("https://www.instagram.com/p/abc"), "instagram");
  // A look-alike host, an address that is no page and words are not a service's.
  assert.equal(serviceOfUrl("https://x.com.evil.example/"), null);
  assert.equal(serviceOfUrl("https://notx.com/"), null);
  assert.equal(serviceOfUrl("rm -rf ~/x.com"), null);
  assert.equal(serviceOfUrl("javascript:alert(1)//x.com"), null);
  assert.equal(serviceOfUrl(""), null);
});

test("an account's page is its handle; a post, a search or the service's own page is none", () => {
  assert.deepEqual(profileOf("https://x.com/rashem48"), { service: "x", handle: "rashem48" });
  assert.deepEqual(profileOf("https://twitter.com/dg_codes_apps/"), { service: "x", handle: "dg_codes_apps" });
  assert.deepEqual(profileOf("https://github.com/senoldogann"), { service: "github", handle: "senoldogann" });
  assert.deepEqual(profileOf("https://www.linkedin.com/in/ada-lovelace-123"), { service: "linkedin", handle: "ada-lovelace-123" });
  assert.deepEqual(profileOf("https://www.instagram.com/some.one_/?hl=en"), { service: "instagram", handle: "some.one_" });
  assert.equal(profileOf("https://x.com/rashem48/status/2126075817050718234"), null);
  assert.equal(profileOf("https://x.com/explore"), null);
  assert.equal(profileOf("https://x.com/home"), null);
  assert.equal(profileOf("https://github.com/senoldogann/Dot"), null);
  assert.equal(profileOf("https://github.com/settings"), null);
  assert.equal(profileOf("https://www.linkedin.com/feed/"), null);
  assert.equal(profileOf("https://x.com/a_handle_far_too_long"), null);
  assert.equal(profileOf("https://example.com/rashem48"), null);
});

test("what a step on a service does is read from the policy's flags", () => {
  assert.equal(serviceAction(["public_post", "message_send"]), "post");
  assert.equal(serviceAction(["message_send"]), "message");
  assert.equal(serviceAction(["external_send"]), "message");
  assert.equal(serviceAction([]), "act");
});

test("Allow all takes the waiting steps of the shown one's run that may hold, and none when it is alone", () => {
  const ask = (id, runId, pending, rememberable) => ({ id, runId, pending, rememberable });
  const shown = ask("a", "run_1", true, true);
  const asks = [shown, ask("b", "run_1", true, true), ask("c", "run_2", true, true), ask("d", "run_1", false, true), ask("e", "run_1", true, false)];
  assert.deepEqual(
    allowAllGroup(shown, asks).map((each) => each.id),
    ["a", "b"],
  );
  // A step that may not hold (money, a credential, a kept step) is answered alone, and offers no Allow all.
  assert.deepEqual(allowAllGroup(asks[4], asks), []);
  // One waiting step of its run is no group.
  assert.deepEqual(allowAllGroup(asks[2], asks), []);
  assert.deepEqual(allowAllGroup(shown, [shown]), []);
});
