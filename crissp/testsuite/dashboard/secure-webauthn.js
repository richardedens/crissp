/* The browser's side of a passkey for the Secure page (E12-F2-07): navigator.credentials.get and .create with what
   lib/secure.py's /secure/begin gave, user verification required, and their answers as JSON of base64url fields, the
   way lib/passkey.py reads them. */
(() => {
  const bytes = b64url => Uint8Array.from(atob(b64url.replace(/-/g, "+").replace(/_/g, "/")), c => c.charCodeAt(0));
  const b64url = buffer => btoa(String.fromCharCode(...new Uint8Array(buffer)))
    .replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");

  /* an owner's touch over the owner challenge: the yes for one more owner */
  async function touch(owner) {
    const got = await navigator.credentials.get({ publicKey: {
      challenge: bytes(owner.challenge), rpId: "localhost", userVerification: "required",
      allowCredentials: owner.credentials.map(id => ({ type: "public-key", id: bytes(id) })) } });
    const r = got.response;
    const assertion = { id: b64url(got.rawId), clientDataJSON: b64url(r.clientDataJSON),
      authenticatorData: b64url(r.authenticatorData), signature: b64url(r.signature) };
    return { challenge: owner.challenge, assertion };
  }

  /* the new passkey: ES256 or EdDSA, no attestation (which device it is proves nothing about who touched it) */
  async function create(begun) {
    const made = await navigator.credentials.create({ publicKey: {
      rp: begun.rp, challenge: bytes(begun.challenge), user: { ...begun.user, id: bytes(begun.user.id) },
      pubKeyCredParams: begun.algorithms.map(alg => ({ type: "public-key", alg })),
      authenticatorSelection: { userVerification: "required", residentKey: "preferred" }, attestation: "none" } });
    const r = made.response;
    return { id: b64url(made.rawId), clientDataJSON: b64url(r.clientDataJSON), attestationObject: b64url(r.attestationObject) };
  }

  window.Passkey = { touch, create };
})();
