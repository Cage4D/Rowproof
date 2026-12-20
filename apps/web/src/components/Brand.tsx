import { Icon } from "./Icon";
import ArrowUpRight01Icon from "@hugeicons/core-free-icons/ArrowUpRight01Icon";
import { Link } from "react-router-dom";

export function Brand() {
  return (
    <Link className="brand" to="/" aria-label="Rowproof home">
      <img src="/rowproof.svg" width="40" height="34" alt="" />
      Rowproof
    </Link>
  );
}

export function Arrow() {
  return <Icon icon={ArrowUpRight01Icon} className="arrow" />;
}

export const appLinks = [
  ["/dashboard", "Dashboard"], ["/datasets", "Datasets"], ["/history", "Investigations"],
  ["/check", "Check a claim"], ["/import", "Paste a table"],
  ["/method", "Method"], ["/evaluation", "Reader evaluation"], ["/evidence", "Evidence"], ["/guide", "Quick start"],
] as const;
