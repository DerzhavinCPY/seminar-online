"use strict";

document.querySelectorAll("[data-toast-close]").forEach((button) => {
  button.addEventListener("click", () => {
    const toast = button.closest("[data-toast]");
    if (!toast) return;
    const stack = toast.parentElement;
    toast.remove();
    const nextClose = stack.querySelector("[data-toast-close]");
    if (nextClose) nextClose.focus();
    else document.getElementById("main-content")?.focus();
  });
});

document.querySelectorAll("[data-slider]").forEach((slider) => {
  const slides = Array.from(slider.querySelectorAll("[data-slide]"));
  const controls = slider.querySelector("[data-slider-controls]");
  const previous = slider.querySelector("[data-slide-prev]");
  const next = slider.querySelector("[data-slide-next]");
  const pause = slider.querySelector("[data-slide-pause]");
  const count = slider.querySelector("[data-slide-count]");
  const status = slider.querySelector("[data-slide-status]");
  if (slides.length < 2 || !controls || !previous || !next || !pause || !count || !status) return;

  let index = 0;
  let timer = null;
  let userPaused = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  let hovered = false;
  let focused = false;

  function showSlide(target, announce = false) {
    index = (target + slides.length) % slides.length;
    slides.forEach((slide, position) => { slide.hidden = position !== index; });
    count.textContent = `${String(index + 1).padStart(2, "0")} / ${String(slides.length).padStart(2, "0")}`;
    if (announce) status.textContent = `Слайд ${index + 1} из ${slides.length}. ${slides[index].querySelector("img").alt}`;
  }

  function updateTimer() {
    if (timer !== null) window.clearInterval(timer);
    timer = null;
    if (!userPaused && !hovered && !focused && !document.hidden) {
      timer = window.setInterval(() => showSlide(index + 1), 3000);
    }
    pause.textContent = userPaused ? "Продолжить" : "Пауза";
    pause.setAttribute("aria-label", userPaused ? "Продолжить автоматический показ" : "Приостановить автоматический показ");
  }

  previous.addEventListener("click", () => { showSlide(index - 1, true); updateTimer(); });
  next.addEventListener("click", () => { showSlide(index + 1, true); updateTimer(); });
  pause.addEventListener("click", () => { userPaused = !userPaused; updateTimer(); });
  slider.addEventListener("mouseenter", () => { hovered = true; updateTimer(); });
  slider.addEventListener("mouseleave", () => { hovered = false; updateTimer(); });
  slider.addEventListener("focusin", () => { focused = true; updateTimer(); });
  slider.addEventListener("focusout", (event) => {
    focused = slider.contains(event.relatedTarget);
    updateTimer();
  });
  document.addEventListener("visibilitychange", updateTimer);
  controls.hidden = false;
  showSlide(0);
  updateTimer();
});
