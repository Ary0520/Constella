/** A small history router (no dependency): paths -> screens, plus the
 * invitation links the relayer flows send (?pair, ?guard, ?recover). */
import { useEffect, useState } from "react";

export type RouteName = "home" | "new" | "vault" | "assets" | "passport" | "account" | "bring" | "facts" | "borrow" | "notfound";
export interface Route { name: RouteName; params: Record<string, string> }

const CONTRACT = /^C[A-Z2-7]{55}$/;
const STATIC: Record<string, RouteName> = { "": "home", new: "new", assets: "assets", passport: "passport", account: "account", bring: "bring", facts: "facts", borrow: "borrow" };

/** The product lives under /app; the landing page is "/" (one domain, owner 4 Dec 2026). */
export const APP_BASE = "/app";

/** Strip the app base (only a whole "/app" segment; "/apple" is not the app). */
function stripBase(pathname: string): string {
  if (pathname === APP_BASE) return "/";
  return pathname.startsWith(APP_BASE + "/") ? pathname.slice(APP_BASE.length) : pathname;
}

/** An in-app path ("/new", "/vault/C…", "?pair=…") as a real URL path under the base, once. */
export function appPath(to: string): string {
  if (to === APP_BASE || to.startsWith(APP_BASE + "/") || to.startsWith(APP_BASE + "?")) return to;
  if (to.startsWith("?")) return APP_BASE + to;
  if (to === "/" ) return APP_BASE;
  if (to.startsWith("/?")) return APP_BASE + to.slice(1);
  return APP_BASE + to;
}

/** Links sent to other people (pairing, guardians, recovery) open the app directly. */
export const inviteLink = (origin: string, kind: string, code: string) => `${origin}${APP_BASE}?${kind}=${code}`;

export function matchRoute(pathname: string): Route {
  const parts = stripBase(pathname).split("/").filter(Boolean);
  if (parts.length <= 1 && (parts[0] ?? "") in STATIC) return { name: STATIC[parts[0] ?? ""], params: {} };
  if (parts.length === 2 && parts[0] === "vault" && CONTRACT.test(parts[1])) return { name: "vault", params: { id: parts[1] } };
  return { name: "notfound", params: {} };
}

export type LinkIntent = { kind: "pair" | "guard" | "recover"; code: string } | null;

export function linkIntent(search: string): LinkIntent {
  const q = new URLSearchParams(search);
  for (const kind of ["pair", "guard", "recover"] as const) {
    const code = q.get(kind);
    if (code !== null) return /^[A-Z0-9]{8}$/.test(code) ? { kind, code } : null;
  }
  return null;
}

export function navigate(to: string) {
  const url = appPath(to);
  if (url === location.pathname + location.search) return;
  history.pushState(null, "", url);
  dispatchEvent(new PopStateEvent("popstate"));
  scrollTo(0, 0);
}

export function useRoute(): Route {
  const [r, setR] = useState(() => matchRoute(location.pathname));
  useEffect(() => {
    const on = () => setR(matchRoute(location.pathname));
    addEventListener("popstate", on);
    return () => removeEventListener("popstate", on);
  }, []);
  return r;
}
