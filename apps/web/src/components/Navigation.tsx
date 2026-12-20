import { useEffect, useRef, useState, type ReactNode } from "react";
import { NavLink, useLocation } from "react-router-dom";

import { Icon } from "./Icon";
import BookOpen01Icon from "@hugeicons/core-free-icons/BookOpen01Icon";
import Database01Icon from "@hugeicons/core-free-icons/Database01Icon";
import Calculator01Icon from "@hugeicons/core-free-icons/Calculator01Icon";
import Layers01Icon from "@hugeicons/core-free-icons/Layers01Icon";
import DashboardSquare01Icon from "@hugeicons/core-free-icons/DashboardSquare01Icon";
import Menu01Icon from "@hugeicons/core-free-icons/Menu01Icon";
import SidebarLeft01Icon from "@hugeicons/core-free-icons/SidebarLeft01Icon";
import PencilEdit01Icon from "@hugeicons/core-free-icons/PencilEdit01Icon";
import TimeQuarterPassIcon from "@hugeicons/core-free-icons/TimeQuarterPassIcon";
import FileUploadIcon from "@hugeicons/core-free-icons/FileUploadIcon";
import Cancel01Icon from "@hugeicons/core-free-icons/Cancel01Icon";
import { appLinks, Brand } from "./Brand";

const icons = {
  "/dashboard": DashboardSquare01Icon,
  "/datasets": Database01Icon,
  "/history": TimeQuarterPassIcon,
  "/check": PencilEdit01Icon,
  "/import": FileUploadIcon,
  "/method": Calculator01Icon,
  "/evidence": Layers01Icon,
  "/guide": BookOpen01Icon,
};

function Sidebar({ close, children }: { close?: () => void; children?: ReactNode }) {
  const { pathname } = useLocation();
  return (
    <div className="sidebar">
      <div className="sidebar-head">
        <Brand />
        {close && (
          <button className="icon-button" onClick={close} aria-label="Close menu">
            <Icon icon={Cancel01Icon} />
          </button>
        )}
      </div>
      <nav aria-label="Dashboard navigation">
        {appLinks.map(([to, label]) => {
          const group = to === "/check" ? "Investigate" : to === "/method" ? "Resources" : "";
          return (
            <div key={to}>
              {group && <div className="nav-group">{group}</div>}
              <NavLink
                to={to}
                aria-label={label}
                onClick={close}
                className={({ isActive }) =>
                  isActive ||
                  (pathname === "/" && to === "/check") ||
                  (to === "/history" && pathname.startsWith("/runs/"))
                    ? "active"
                    : ""
                }
              >
                <Icon icon={icons[to]} />
                <span>{label}</span>
              </NavLink>
            </div>
          );
        })}
      </nav>
      {children}
    </div>
  );
}

export function Navigation({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  const drawer = useRef<HTMLDialogElement>(null);
  const [compact, setCompact] = useState(() => sessionStorage.getItem("rowproof.compact") === "true");
  const toggleSidebar = () => {
    sessionStorage.setItem("rowproof.compact", String(!compact));
    setCompact(!compact);
  };
  const toggleLabel = compact ? "Expand sidebar" : "Collapse sidebar";
  const label = pathname.startsWith("/runs/")
    ? "Investigation"
    : (appLinks.find(([to]) => to === pathname)?.[1] ?? "Rowproof");

  useEffect(() => {
    const desktop = matchMedia("(min-width: 961px)");
    const close = () => {
      if (desktop.matches) drawer.current?.close();
    };
    desktop.addEventListener("change", close);
    return () => desktop.removeEventListener("change", close);
  }, []);

  return (
    <>
      <aside className={compact ? "compact" : ""}>
        <Sidebar>
          <div className="sidebar-bottom">
            <button
              className="sidebar-toggle"
              aria-label={toggleLabel}
              aria-expanded={!compact}
              onClick={toggleSidebar}
            >
              <Icon icon={SidebarLeft01Icon} />
              <span>{toggleLabel}</span>
            </button>
          </div>
        </Sidebar>
      </aside>
      <dialog
        className="drawer"
        ref={drawer}
        aria-label="Menu"
        onClick={(event) => {
          if (event.target === drawer.current || (event.target as Element).closest("a")) drawer.current?.close();
        }}
      >
        <Sidebar close={() => drawer.current?.close()} />
      </dialog>
      <header className="app-bar">
        <button
          className="icon-button drawer-toggle"
          aria-label="Open menu"
          aria-haspopup="dialog"
          onClick={() => drawer.current?.showModal()}
        >
          <Icon icon={Menu01Icon} />
        </button>
        <h1>{label}</h1>
        {children}
      </header>
    </>
  );
}
