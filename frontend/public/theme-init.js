// Applies the saved theme before first paint (kept external so the CSP can forbid inline scripts).
try {
  var t = localStorage.getItem("radar-theme");
  if (t === "light" || t === "dark") document.documentElement.dataset.theme = t;
  var meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute("content", t === "light" ? "#F5F7FA" : "#0B0F14");
} catch (e) {}
