// Settings tabs: "Personal details" and "Preferences" show one panel at a time.
// Without JavaScript both panels stay visible, so nothing is lost.
(function () {
  var links = document.querySelectorAll("[data-tab]");
  var panels = document.querySelectorAll(".settings-panel");
  if (!links.length || !panels.length) return;

  function show(id) {
    if (!document.getElementById(id) || !document.getElementById(id).classList.contains("settings-panel")) id = "details";
    panels.forEach(function (p) { p.hidden = p.id !== id; });
    links.forEach(function (l) {
      var on = l.dataset.tab === id;
      l.classList.toggle("active", on);
      if (on) l.setAttribute("aria-current", "page"); else l.removeAttribute("aria-current");
    });
  }

  links.forEach(function (l) {
    l.addEventListener("click", function (e) {
      e.preventDefault();
      history.replaceState(null, "", "#" + l.dataset.tab);
      show(l.dataset.tab);
    });
  });
  window.addEventListener("hashchange", function () { show(location.hash.slice(1)); });
  show(location.hash.slice(1));

  // Dim the reminder-day row while the weekly reminder is switched off (it is still submitted).
  var weekly = document.querySelector('input[name="weekly_reminder"]');
  var dayRow = document.querySelector('select[name="reminder_day"]');
  dayRow = dayRow && dayRow.closest(".pref-row");
  function sync() { if (weekly && dayRow) dayRow.style.opacity = weekly.checked ? "1" : ".5"; }
  if (weekly) { weekly.addEventListener("change", sync); sync(); }
})();
