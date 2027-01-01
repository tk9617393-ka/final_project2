export function playSplashAnimation(duration = 1900) {
  const splash = document.getElementById("splash-screen");
  const skipButton = document.getElementById("skip-splash-button");
  if (!splash) return;

  let closed = false;
  const closeSplash = () => {
    if (closed) return;
    closed = true;
    splash.classList.add("is-leaving");
    window.setTimeout(() => {
      splash.classList.add("is-gone");
      splash.classList.remove("is-leaving");
      splash.style.display = "none";
      splash.setAttribute("aria-hidden", "true");
      splash.style.pointerEvents = "none";
    }, 420);
  };

  skipButton.addEventListener("click", closeSplash, { once: true });
  window.setTimeout(closeSplash, duration);
}
