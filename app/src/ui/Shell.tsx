/** Signed-in frame (redesign, 2 Dec): a slim icon rail, a top bar with where you
 * are, an always-visible "Ask Stella", the network; bottom tabs on phones. */
import type { ReactNode } from "react";
import { loadProfile } from "../core/profile";
import { appPath, navigate, type RouteName } from "../router";
import { useSession } from "../session";
import { Icon, Logo, short } from "./kit";
import { useLoading } from "./hooks";

const NAV: { to: string; name: RouteName; label: string; icon: string }[] = [
  { to: "/", name: "home", label: "Home", icon: "home" },
  { to: "/new", name: "new", label: "Stella", icon: "spark" },
  { to: "/borrow", name: "borrow", label: "Borrow", icon: "passport" },
  { to: "/bring", name: "bring", label: "Bring USDC", icon: "bridge" },
  { to: "/assets", name: "assets", label: "Assets", icon: "assets" },
  { to: "/facts", name: "facts", label: "Facts you can check", icon: "facts" },
];
const TITLES: Partial<Record<RouteName, string>> = { home: "Home", new: "Stella", vault: "Basket", passport: "Collateral Passport", bring: "Bring USDC", borrow: "Borrow",
  assets: "Assets", facts: "Facts", account: "Account" };

function Link({ to, current, children, label, className }: { to: string; current: boolean; children: ReactNode; label?: string; className?: string }) {
  return (
    <a href={appPath(to)} aria-current={current ? "page" : undefined} aria-label={label} data-tip={label} className={className}
       onClick={(e) => { if (e.metaKey || e.ctrlKey) return; e.preventDefault(); navigate(to); }}>{children}</a>
  );
}

export function Shell({ route, children }: { route: RouteName; children: ReactNode }) {
  const { identity } = useSession();
  const address = identity?.kind === "passkey" ? identity.account.address : identity?.signer.address ?? "";
  const name = loadProfile(address)?.name?.trim();
  const current = (n: RouteName) => n === route || (n === "home" && route === "vault") || (n === "borrow" && route === "passport");
  const busy = useLoading();
  return (
    <div className="c-shell v2">
      <div className={`c-loadline${busy ? " on" : ""}`} role="progressbar" aria-label="Loading" aria-hidden={!busy} />
      <aside className="c-rail2">
        <a href={appPath("/")} className="c-rail-logo" aria-label="Constella home" onClick={(e) => { e.preventDefault(); navigate("/"); }}><Logo label={false} /></a>
        <nav className="c-rail-group" aria-label="Main">
          {NAV.map((n) => <Link key={n.to} to={n.to} current={current(n.name)} label={n.label}><Icon name={n.icon} /></Link>)}
        </nav>
        <Link to="/account" current={route === "account"} label="Account" className="c-rail-me"><span>{(name || address).slice(0, 1).toUpperCase()}</span></Link>
      </aside>
      <main className="c-main v2">
        <header className="c-top">
          <div className="c-crumb"><span className="c-crumb-logo"><Logo /></span><span className="sep">/</span><b>{TITLES[route] ?? ""}</b></div>
          <div className="c-top-right">
            {route !== "new" && <button className="c-ask" onClick={() => navigate("/new")} data-act="ask-stella"><span className="c-orb" style={{ width: 20, height: 20 }} />Ask Stella</button>}
            <span className="c-netchip"><i />Stellar testnet</span>
            <Link to="/account" current={false} label="Account" className="c-top-me"><span>{(name || address).slice(0, 1).toUpperCase()}</span><em>{name || short(address, 4)}</em></Link>
          </div>
        </header>
        {children}
      </main>
      <nav className="c-tabs" aria-label="Main">
        {NAV.slice(0, 4).map((n) => <Link key={n.to} to={n.to} current={current(n.name)}><Icon name={n.icon} />{n.label.split(" ")[0]}</Link>)}
        <Link to="/account" current={route === "account"}><Icon name="account" />Account</Link>
      </nav>
    </div>
  );
}

export function Page({ title, sub, actions, children }: { title: string; sub?: ReactNode; actions?: ReactNode; children?: ReactNode }) {
  return (
    <div className="c-page v2">
      <header className="c-hello c-head2 c-rise"><div><h1>{title}</h1>{sub && <p>{sub}</p>}</div>{actions}</header>
      {children}
    </div>
  );
}
