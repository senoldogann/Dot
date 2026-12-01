// The extension's service worker: it says it started to the server of the page that loads it, through the content
// script's message, so the test sees that the worker runs although Dot blocks the service workers of pages.
chrome.runtime.onMessage.addListener((message) => {
  if (message.from === "content") {
    fetch(`${message.origin}/from-worker`);
  }
});
