// Simple client-side password gate.
// NOTE: This is a deterrent only, not real security — this is a static
// site with no backend, so the hash below is visible to anyone who views
// source. Do not use this to protect sensitive content.
(function () {
  var SESSION_KEY = "site-unlocked-v1";
  var CORRECT_HASH =
    "3ef76052dc8f35f7f0e32c19263c32a320f77bc389ee82ff92dc266de96cfd59";

  function sha256Hex(message) {
    var enc = new TextEncoder().encode(message);
    return crypto.subtle.digest("SHA-256", enc).then(function (buf) {
      return Array.from(new Uint8Array(buf))
        .map(function (b) {
          return b.toString(16).padStart(2, "0");
        })
        .join("");
    });
  }

  function unlock() {
    sessionStorage.setItem(SESSION_KEY, "1");
    var overlay = document.getElementById("lock-overlay");
    if (overlay) overlay.remove();
    document.documentElement.classList.remove("lock-active");
  }

  if (sessionStorage.getItem(SESSION_KEY) === "1") {
    return;
  }

  document.documentElement.classList.add("lock-active");

  function buildOverlay() {
    var overlay = document.createElement("div");
    overlay.id = "lock-overlay";
    overlay.innerHTML =
      '<div class="lock-box">' +
      '<p class="lock-title">This site is password protected</p>' +
      '<form id="lock-form" autocomplete="off">' +
      '<input id="lock-input" type="password" placeholder="Enter password" autofocus />' +
      '<button type="submit">Enter</button>' +
      "</form>" +
      '<p id="lock-error" class="lock-error" hidden>Incorrect password.</p>' +
      "</div>";
    document.body.appendChild(overlay);

    document.getElementById("lock-form").addEventListener("submit", function (e) {
      e.preventDefault();
      var input = document.getElementById("lock-input");
      var errorEl = document.getElementById("lock-error");
      sha256Hex(input.value).then(function (hash) {
        if (hash === CORRECT_HASH) {
          unlock();
        } else {
          errorEl.hidden = false;
          input.value = "";
          input.focus();
        }
      });
    });
  }

  if (document.body) {
    buildOverlay();
  } else {
    document.addEventListener("DOMContentLoaded", buildOverlay);
  }
})();
