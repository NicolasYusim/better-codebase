function initTheme() {
  const control = document.getElementById("theme");
  const root = document.documentElement;
  const system = matchMedia("(prefers-color-scheme: dark)");
  function sync() {
    const dark = root.dataset.theme ? root.dataset.theme === "dark" : system.matches;
    control.setAttribute("aria-pressed", String(dark));
  }
  control.addEventListener("click", () => {
    root.dataset.theme = control.getAttribute("aria-pressed") === "true" ? "light" : "dark";
    sync();
  });
  system.addEventListener("change", sync);
  sync();
  return sync;
}
