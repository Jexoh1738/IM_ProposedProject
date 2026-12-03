// Quick exit: leaves the page immediately and replaces it in history so the Back button
// does not return here. Pressing Esc twice quickly does the same.
(function () {
  var exit = document.querySelector(".quick-exit");
  if (!exit) return;
  function leave() { window.location.replace(exit.getAttribute("href")); }
  exit.addEventListener("click", function (e) { e.preventDefault(); leave(); });
  var last = 0;
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    var now = Date.now();
    if (now - last < 600) leave();
    last = now;
  });
})();
