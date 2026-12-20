import { useEffect, useState } from "react";

// The optional studio introduction belongs only on the about page.
export function Opening() {
  const [stage, setStage] = useState(() =>
    matchMedia("(prefers-reduced-motion: reduce)").matches || location.hash ? "hidden" : "opening",
  );
  useEffect(() => {
    if (stage === "hidden") return;
    const events = new AbortController();
    const dismiss = () => setStage("leaving");
    const timer = setTimeout(
      stage === "opening" ? dismiss : () => setStage("hidden"),
      stage === "opening" ? 2050 : 550,
    );
    for (const event of ["pointerdown", "keydown", "wheel", "touchmove"])
      window.addEventListener(event, dismiss, { once: true, passive: true, signal: events.signal });
    return () => {
      events.abort();
      clearTimeout(timer);
    };
  }, [stage]);
  return stage === "hidden" ? null : (
    <div id="opening" className={stage} aria-hidden="true">
      <span>Rowproof</span>
      <video
        width="288"
        height="288"
        autoPlay
        loop
        muted
        playsInline
        disablePictureInPicture
        poster="/art/rowproof-silver.jpg"
        src="/art/rowproof-spin.mp4"
      />
      <span>Studio</span>
    </div>
  );
}
