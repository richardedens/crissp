/* crissp secure (E12-F2-07, D-10): registers the project's passkey. WebAuthn takes no IP address as its rp id, so the
   page moves itself from 127.0.0.1 to localhost. When approvers.json as committed has owners, an owner's touch comes
   first; then the new passkey (secure-webauthn.js), user verification required both times. The server (lib/secure.py)
   checks both and writes approvers.json; nothing secret leaves the device. */
(() => {
  const $ = sel => document.querySelector(sel);
  const say = message => { $("#said").textContent = message; };

  if (location.hostname !== "localhost") {
    location.replace(`http://localhost:${location.port}${location.pathname}`);
    return;
  }

  async function post(path, body) {
    const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const answer = await r.json();
    if (!r.ok) throw new Error(answer.error);
    return answer;
  }

  async function register() {
    $("#register").disabled = true;
    try {
      const begun = await post("/secure/begin", {});
      if (begun.owner) say("First an owner's touch: a passkey approvers.json has already.");
      const owner = begun.owner ? await window.Passkey.touch(begun.owner) : undefined;
      const credential = await window.Passkey.create(begun);
      const done = await post("/secure/register", { challenge: begun.challenge, credential, owner });
      say(`Registered for ${done.person} (${done.alg}). ${done.next}`);
    } catch (error) {
      say(`Not registered: ${error.message}`);
    } finally {
      $("#register").disabled = false;
    }
  }

  if (!window.PublicKeyCredential) {
    say("This browser has no passkeys (WebAuthn): open this page in a current browser.");
    $("#register").disabled = true;
  }
  $("#register").addEventListener("click", register);
})();
