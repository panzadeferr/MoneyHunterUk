(function () {
  var toggle = document.querySelector(".mh-nav-toggle");
  var drawer = document.getElementById("mhNavDrawer");
  if (!toggle || !drawer) return;
  function setOpen(open) {
    drawer.classList.toggle("open", open);
    drawer.hidden = !open;
    toggle.setAttribute("aria-expanded", open ? "true" : "false");
    toggle.setAttribute("aria-label", open ? "Close menu" : "Open menu");
  }
  toggle.addEventListener("click", function () {
    setOpen(!drawer.classList.contains("open"));
  });
  drawer.addEventListener("click", function (e) {
    if (e.target.closest("a")) setOpen(false);
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") setOpen(false);
  });
})();
