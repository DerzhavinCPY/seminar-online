const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = readFileSync(join(__dirname, "static/interface/js/site.js"), "utf8");

class Element {
  constructor() { this.events = {}; this.hidden = false; this.attributes = {}; }
  addEventListener(name, callback) { (this.events[name] ??= []).push(callback); }
  fire(name, event = {}) { (this.events[name] ?? []).forEach((callback) => callback(event)); }
  setAttribute(name, value) { this.attributes[name] = value; }
  focus() { this.focused = true; }
}

function fixture({ reducedMotion = false, toastCount = 0 } = {}) {
  const slides = Array.from({ length: 4 }, (_, index) => {
    const slide = new Element();
    slide.querySelector = () => ({ alt: `Изображение ${index + 1}` });
    return slide;
  });
  const controls = new Element();
  const previous = new Element();
  const next = new Element();
  const pause = new Element();
  const count = new Element();
  const status = new Element();
  const elements = {
    "[data-slider-controls]": controls,
    "[data-slide-prev]": previous,
    "[data-slide-next]": next,
    "[data-slide-pause]": pause,
    "[data-slide-count]": count,
    "[data-slide-status]": status,
  };
  const slider = new Element();
  slider.querySelector = (selector) => elements[selector];
  slider.querySelectorAll = () => slides;
  slider.contains = (element) => Object.values(elements).includes(element);
  const toasts = [];
  const main = new Element();
  const stack = { querySelector: () => toasts.find((toast) => !toast.removed)?.close };
  for (let i = 0; i < toastCount; i++) {
    const toast = { parentElement: stack, remove() { this.removed = true; }, close: new Element() };
    toast.close.closest = () => toast;
    toasts.push(toast);
  }
  const document = new Element();
  document.hidden = false;
  document.querySelectorAll = (selector) => selector === "[data-slider]" ? [slider] : toasts.map((toast) => toast.close);
  document.getElementById = () => main;
  const timers = new Map();
  let serial = 0;
  const window = {
    matchMedia: () => ({ matches: reducedMotion }),
    setInterval(callback, delay) { const id = ++serial; timers.set(id, { callback, delay }); return id; },
    clearInterval(id) { timers.delete(id); },
  };
  vm.runInNewContext(source, { document, window });
  return { slider, slides, controls, previous, next, pause, count, status, document, timers, toasts, main };
}

test("четыре слайда, интервал 3000 мс, полный цикл и один таймер", () => {
  const f = fixture();
  assert.equal(f.controls.hidden, false);
  assert.equal(f.count.textContent, "01 / 04");
  assert.equal(f.timers.size, 1);
  const timer = [...f.timers.values()][0];
  assert.equal(timer.delay, 3000);
  for (const expected of ["02 / 04", "03 / 04", "04 / 04", "01 / 04"]) {
    timer.callback();
    assert.equal(f.count.textContent, expected);
    assert.equal(f.slides.filter((slide) => !slide.hidden).length, 1);
  }
});

test("обе кнопки переходят через границы и объявляют ручной переход", () => {
  const f = fixture();
  f.previous.fire("click");
  assert.equal(f.count.textContent, "04 / 04");
  assert.match(f.status.textContent, /Слайд 4 из 4/);
  f.next.fire("click");
  assert.equal(f.count.textContent, "01 / 04");
  assert.equal(f.timers.size, 1);
});

test("автопереход не создаёт лишних объявлений", () => {
  const f = fixture();
  [...f.timers.values()][0].callback();
  assert.equal(f.status.textContent, undefined);
});

test("пауза сохраняется после наведения, фокуса и возврата вкладки", () => {
  const f = fixture();
  f.pause.fire("click");
  assert.equal(f.timers.size, 0);
  assert.match(f.pause.attributes["aria-label"], /Продолжить/);
  f.slider.fire("mouseenter"); f.slider.fire("mouseleave");
  f.slider.fire("focusin"); f.slider.fire("focusout", { relatedTarget: null });
  f.document.hidden = true; f.document.fire("visibilitychange");
  f.document.hidden = false; f.document.fire("visibilitychange");
  assert.equal(f.timers.size, 0);
  f.pause.fire("click");
  assert.equal(f.timers.size, 1);
});

test("фокус внутри слайдера, указатель и скрытая вкладка останавливают таймер", () => {
  const f = fixture();
  f.slider.fire("focusin");
  assert.equal(f.timers.size, 0);
  f.slider.fire("focusout", { relatedTarget: f.next });
  assert.equal(f.timers.size, 0);
  f.slider.fire("focusout", { relatedTarget: null });
  assert.equal(f.timers.size, 1);
  f.slider.fire("mouseenter");
  assert.equal(f.timers.size, 0);
  f.slider.fire("mouseleave");
  f.document.hidden = true; f.document.fire("visibilitychange");
  assert.equal(f.timers.size, 0);
  f.document.hidden = false; f.document.fire("visibilitychange");
  assert.equal(f.timers.size, 1);
});

test("при уменьшении движения автопоказ изначально приостановлен", () => {
  const f = fixture({ reducedMotion: true });
  assert.equal(f.timers.size, 0);
  f.next.fire("click");
  assert.equal(f.count.textContent, "02 / 04");
  f.pause.fire("click");
  assert.equal(f.timers.size, 1);
});

test("закрытие уведомлений переводит фокус к следующему или к содержимому", () => {
  const f = fixture({ toastCount: 2 });
  f.toasts[0].close.fire("click");
  assert.equal(f.toasts[0].removed, true);
  assert.equal(f.toasts[1].close.focused, true);
  f.toasts[1].close.fire("click");
  assert.equal(f.main.focused, true);
});
