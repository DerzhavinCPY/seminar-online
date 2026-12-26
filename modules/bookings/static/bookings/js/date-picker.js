"use strict";

document.querySelectorAll("input[data-date-picker]").forEach((input) => {
  const picker = document.createElement("input");
  picker.type = "date";
  if (typeof picker.showPicker !== "function") return;

  const wrapper = document.createElement("div");
  wrapper.className = "date-picker-input";
  input.before(wrapper);
  wrapper.append(input);
  picker.className = "date-picker-native";
  picker.tabIndex = -1;
  picker.setAttribute("aria-hidden", "true");

  const button = document.createElement("button");
  button.type = "button";
  button.className = "date-picker-button";
  button.title = "Выбрать дату в календаре";
  button.setAttribute("aria-label", "Выбрать дату в календаре");
  button.setAttribute("aria-haspopup", "dialog");
  button.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 11h18"/></svg>';
  wrapper.append(picker, button);

  function syncPicker() {
    const parts = /^(\d{2})\.(\d{2})\.(\d{4})$/.exec(input.value.trim());
    picker.value = parts ? `${parts[3]}-${parts[2]}-${parts[1]}` : "";
  }
  input.addEventListener("change", syncPicker);
  button.addEventListener("click", () => {
    syncPicker();
    picker.showPicker();
  });
  picker.addEventListener("change", () => {
    input.value = picker.value ? picker.value.split("-").reverse().join(".") : "";
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
    input.focus();
  });
  syncPicker();
});
