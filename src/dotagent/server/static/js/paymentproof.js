// The owner's own proof of a payment's yes in the web UI (item 2339): a passkey of this device, made with user
// verification (Touch ID, Face ID, the device's PIN), which a paired iPhone confirmed after Face ID. A click alone, which
// a task driving this page could make, approves no payment: the daemon refuses a payment's yes without a proof.

import { api } from "./api.js";
import { t } from "./i18n.js";

/** Whether a yes to `approval` lets Dot pay: its step is a payment and the card is no hand-off. */
export function isPayment(approval) {
  const flags = approval.args?.flags;
  return Array.isArray(flags) && flags.includes("financial") && approval.severity !== "handoff";
}

/** @param {ArrayBuffer | Uint8Array} buffer */
function base64(buffer) {
  const bytes = buffer instanceof Uint8Array ? buffer : new Uint8Array(buffer);
  let text = "";
  for (const byte of bytes) {
    text += String.fromCharCode(byte);
  }
  return btoa(text);
}

/** @param {ArrayBuffer | Uint8Array} buffer */
function base64url(buffer) {
  return base64(buffer).replaceAll("+", "-").replaceAll("/", "_").replace(/=+$/, "");
}

/** @param {string} text */
function fromBase64url(text) {
  const padded = text.replaceAll("-", "+").replaceAll("_", "/") + "=".repeat((4 - (text.length % 4)) % 4);
  const raw = atob(padded);
  const bytes = new Uint8Array(raw.length);
  for (let index = 0; index < raw.length; index += 1) {
    bytes[index] = raw.charCodeAt(index);
  }
  return bytes;
}

/**
 * Whether a page at `hostname` can name it as a passkey's site: WebAuthn refuses an IP address as the relying party
 * (a `SecurityError`), which is the address Dot.app loads (`127.0.0.1`), so passkeys work only at a name, such as the
 * Mac's Tailscale name or `localhost` (item 2379).
 * @param {string} hostname
 */
export function passkeyHost(hostname) {
  const ipv4 = /^\d{1,3}(?:\.\d{1,3}){3}$/.test(hostname);
  return hostname !== "" && !ipv4 && !hostname.includes(":") && !hostname.startsWith("[");
}

/** Whether this browser makes and uses passkeys at this page's address. */
export function passkeysWork() {
  return typeof window.PublicKeyCredential === "function" && window.isSecureContext && passkeyHost(window.location.hostname);
}

/**
 * The proof of the owner's yes to the payment card `approvalId`: an assertion of a confirmed passkey of this origin
 * over the card's own challenge, with user verification. Throws an Error, in words the owner reads, when this device
 * has none or the owner cancels.
 * @param {string} approvalId
 */
export async function passkeyProof(approvalId) {
  if (!passkeysWork()) {
    throw new Error(t("payments.noPasskeysHere"));
  }
  const keys = await api.get("/payments/keys");
  const mine = keys.passkeys.filter((key) => key.confirmed_by !== null && key.origin === window.location.origin);
  if (mine.length === 0) {
    throw new Error(t("payments.noConfirmedPasskey"));
  }
  const challenge = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`dot-payment:${approvalId}`));
  const credential = await navigator.credentials.get({
    publicKey: {
      challenge,
      rpId: window.location.hostname,
      allowCredentials: mine.map((key) => ({ type: "public-key", id: fromBase64url(key.credential_id) })),
      userVerification: "required",
      timeout: 60_000,
    },
  });
  if (!(credential instanceof PublicKeyCredential) || !(credential.response instanceof AuthenticatorAssertionResponse)) {
    throw new Error(t("payments.noConfirmedPasskey"));
  }
  return {
    kind: "passkey",
    key_id: base64url(credential.rawId),
    signature: base64(credential.response.signature),
    client_data: base64url(credential.response.clientDataJSON),
    authenticator_data: base64url(credential.response.authenticatorData),
  };
}

/**
 * Make a passkey of this device for payments and register it; it answers nothing until a paired iPhone confirms it.
 * @param {string} label
 */
export async function addPasskey(label) {
  const user = crypto.getRandomValues(new Uint8Array(16));
  const credential = await navigator.credentials.create({
    publicKey: {
      challenge: crypto.getRandomValues(new Uint8Array(32)),
      rp: { id: window.location.hostname, name: "Dot" },
      user: { id: user, name: "dot-payments", displayName: t("payments.passkeyUser") },
      pubKeyCredParams: [{ type: "public-key", alg: -7 }],
      authenticatorSelection: { userVerification: "required", residentKey: "preferred" },
      attestation: "none",
      timeout: 60_000,
    },
  });
  if (!(credential instanceof PublicKeyCredential) || !(credential.response instanceof AuthenticatorAttestationResponse)) {
    throw new Error(t("payments.passkeyNotMade"));
  }
  const publicKey = credential.response.getPublicKey();
  if (publicKey === null) {
    throw new Error(t("payments.passkeyNotMade"));
  }
  return api.post("/payments/passkeys", { credential_id: base64url(credential.rawId), public_key: base64(publicKey), label });
}
