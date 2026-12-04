// "Did you go?" form: hide the checkup details when the person picks "No, I couldn't make it".
// Without JavaScript the details simply stay visible and are ignored for "didn't go".
(function () {
  document.querySelectorAll(".followup-form").forEach(function (form) {
    var details = form.querySelector(".followup-details");
    var category = form.querySelector('select[name="category"]');
    function sync() {
      var went = form.querySelector('input[name="outcome"]:checked').value === "attended";
      details.hidden = !went;
      if (category) category.required = went;   // a hidden required field would block "didn't go"
    }
    form.querySelectorAll('input[name="outcome"]').forEach(function (r) { r.addEventListener("change", sync); });
    sync();
  });
  if (location.hash === "#past") {
    var first = document.querySelector(".appt-followup");
    if (first) first.open = true;
  }
})();
