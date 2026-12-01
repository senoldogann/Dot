// Marks the page it runs in, then asks the page's server for /from-content: the test reads both.
const mark = document.createElement("p");
mark.id = "dot-extension-mark";
mark.textContent = "The fixture extension ran here.";
document.body.append(mark);
fetch("/from-content");
chrome.runtime.sendMessage({ from: "content", origin: location.origin });
