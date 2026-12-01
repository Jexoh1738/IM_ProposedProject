(() => {
  const daySelect = document.getElementById("day-choice");
  const timeSelect = document.getElementById("time-choice");
  const dataElement = document.getElementById("available-days");
  if (!daySelect || !timeSelect || !dataElement) return;
  const days = JSON.parse(dataElement.textContent);
  daySelect.addEventListener("change", () => {
    timeSelect.replaceChildren();
    const day = days.find((entry) => entry.value === daySelect.value);
    const placeholder = document.createElement("option");
    placeholder.value = "";
    placeholder.textContent = day ? "Choose a time" : "Choose a day first";
    timeSelect.append(placeholder);
    if (day) {
      day.times.forEach((slot) => {
        const option = document.createElement("option");
        option.value = slot.value;
        option.textContent = slot.label;
        timeSelect.append(option);
      });
    }
    timeSelect.disabled = !day;
  });
})();
