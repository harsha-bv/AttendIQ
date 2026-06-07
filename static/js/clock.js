(function () {
  const el = document.getElementById("liveClock");
  if (!el) return;

  function tick() {
    const now = new Date();
    const date = now.toLocaleDateString("en-US", {
      weekday: "long",
      year: "numeric",
      month: "long",
      day: "numeric",
    });
    const time = now.toLocaleTimeString("en-US", { hour12: false });
    el.textContent = `${date} - ${time}`;
  }

  tick();
  setInterval(tick, 1000);
})();
