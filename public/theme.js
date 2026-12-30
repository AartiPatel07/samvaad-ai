// Runs in <head>, before the page is drawn, so the theme never flashes.
(() => {
  const KEY = "samvaad-theme";
  const dark = window.matchMedia("(prefers-color-scheme: dark)");
  const preference = () => {
    try {
      return localStorage.getItem(KEY) || "system";
    } catch {
      return "system";
    }
  };
  const apply = () => {
    const choice = preference();
    const theme = choice === "system" ? (dark.matches ? "dark" : "light") : choice;
    document.documentElement.dataset.theme = theme;
  };
  dark.addEventListener("change", apply);
  apply();

  window.samvaadTheme = {
    preference,
    set(choice) {
      try {
        localStorage.setItem(KEY, choice);
      } catch {
        // Private windows may refuse storage; the choice lasts until reload.
      }
      apply();
    },
  };
})();
