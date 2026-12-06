/*
 * KnowledgeDesk floating chat widget.
 * Usage: <script src="https://YOUR-FRONTEND/widget.js" data-assistant-token="ast_..." async></script>
 * Adds a chat button in the bottom-right corner that opens the assistant in an iframe.
 */
(function () {
  var script = document.currentScript;
  if (!script) return;
  var token = script.getAttribute("data-assistant-token");
  if (!token) {
    console.error("[KnowledgeDesk] data-assistant-token is missing");
    return;
  }
  var origin = new URL(script.src).origin;
  var color = script.getAttribute("data-color") || "#4f46e5";

  var frame = document.createElement("iframe");
  frame.src = origin + "/assistant/" + encodeURIComponent(token);
  frame.title = "Chat assistant";
  frame.style.cssText =
    "position:fixed;bottom:88px;right:20px;width:380px;height:580px;max-width:calc(100vw - 40px);" +
    "max-height:calc(100vh - 110px);border:0;border-radius:14px;box-shadow:0 12px 40px rgba(0,0,0,.2);" +
    "z-index:2147483646;display:none;background:#fff";

  var button = document.createElement("button");
  button.type = "button";
  button.setAttribute("aria-label", "Open chat assistant");
  button.style.cssText =
    "position:fixed;bottom:20px;right:20px;width:56px;height:56px;border-radius:50%;border:0;cursor:pointer;" +
    "background:" + color + ";color:#fff;box-shadow:0 6px 20px rgba(0,0,0,.25);z-index:2147483647;" +
    "display:flex;align-items:center;justify-content:center";
  var chatIcon =
    '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" ' +
    'stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>';
  var closeIcon =
    '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" ' +
    'stroke-linecap="round"><path d="M18 6L6 18M6 6l12 12"/></svg>';
  button.innerHTML = chatIcon;

  var open = false;
  button.addEventListener("click", function () {
    open = !open;
    frame.style.display = open ? "block" : "none";
    button.innerHTML = open ? closeIcon : chatIcon;
    button.setAttribute("aria-label", open ? "Close chat assistant" : "Open chat assistant");
  });

  function mount() {
    document.body.appendChild(frame);
    document.body.appendChild(button);
  }
  if (document.body) mount();
  else document.addEventListener("DOMContentLoaded", mount);
})();
