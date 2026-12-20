import { lazy, StrictMode, Suspense, useLayoutEffect } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes, useLocation } from "react-router-dom";
import "@fontsource-variable/geist";
import "./styles.css";
import { Opening } from "./components/Opening";
import { Landing } from "./pages/Landing";

const Verify = lazy(() => import("./pages/Verify"));
const Study = lazy(() => import("./study/Study"));
const Workspace = lazy(() => import("./Workspace"));

function Pages() {
  const { pathname, hash } = useLocation();
  useLayoutEffect(() => {
    const anchor = document.getElementById(hash.slice(1));
    if (anchor) anchor.scrollIntoView({ behavior: "instant" });
    else window.scrollTo({ top: 0, behavior: "instant" });
    document.title =
      pathname === "/" || pathname === "/about"
        ? "Rowproof — Catch misleading headlines before publication"
        : pathname === "/evaluation" ? "Reader evaluation — Rowproof"
        : pathname === "/verify" ? "Verify evidence — Rowproof"
        : pathname.startsWith("/study") ? "Rowproof — Editorial study" : "Rowproof — Workspace";
  }, [pathname, hash]);
  return (
    <Suspense
      fallback={
        <p className="app-loading" role="status">
          Opening Rowproof…
        </p>
      }
    >
      {pathname === "/about" && <Opening />}
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/about" element={<Landing />} />
        <Route path="/verify" element={<Verify />} />
        <Route path="/study/*" element={<Study />} />
        <Route path="*" element={<Workspace />} />
      </Routes>
    </Suspense>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <Pages />
    </BrowserRouter>
  </StrictMode>,
);
