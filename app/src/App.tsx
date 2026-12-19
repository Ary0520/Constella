import { linkIntent, useRoute } from "./router";
import { Invitation } from "./screens/Invitation";
import { Account } from "./screens/Account";
import { Assets, Passport } from "./screens/Vision";
import { SessionProvider, useSession } from "./session";
import { Page, Shell } from "./ui/Shell";
import { Welcome } from "./screens/Welcome";
import { Logo } from "./ui/kit";
import { Portfolio } from "./screens/Portfolio";
import { Vault } from "./screens/Vault";
import { Stella } from "./screens/Stella";
import { Onboarding } from "./screens/Onboarding";
import { loadProfile } from "./core/profile";
import { userAddress } from "./screens/Portfolio";
import { useState } from "react";
import { Borrow } from "./screens/Borrow";
import { Bring } from "./screens/Bring";
import { Facts } from "./screens/Facts";

function Screens() {
  const route = useRoute();
  const { identity } = useSession();
  // A new account (no profile on this device) gets the onboarding questions + Stella preparation.
  const [dismissed, setDismissed] = useState(false);
  const onboard = !!identity && !dismissed && !loadProfile(userAddress(identity));
  const setOnboard = (v: boolean) => setDismissed(!v);
  const intent = linkIntent(location.search);
  if (intent) return <Invitation intent={intent} />;
  if (!identity && route.name === "facts") {
    return <main className="c-main" style={{ padding: "24px 16px 64px" }}><div className="c-page"><a href="/"><Logo /></a></div><Facts /></main>;
  }
  if (!identity) return <Welcome />;

  const body = (() => {
    switch (route.name) {
      case "home": return <Portfolio />;
      case "new": return <Stella />;
      case "vault": return <Vault id={route.params.id} />;
      case "assets": return <Assets />;
      case "passport": return <Passport />;
      case "account": return <Account />;
      case "bring": return <Bring />;
      case "borrow": return <Borrow />;
      case "facts": return <Facts />;
      default: return <Page title="Not found" sub="This page does not exist." />;
    }
  })();
  return <>{onboard && <Onboarding onDone={() => setOnboard(false)} />}<Shell route={route.name}>{body}</Shell></>;
}

export function App() {
  return (
    <SessionProvider fallback={(err) => (
      <main className="c-welcome"><div className="c-sky" style={{ display: "grid", placeItems: "center" }}>
        <div style={{ textAlign: "center" }}><Logo /><p className="muted" style={{ marginTop: 12 }}>{err ?? "Loading…"}</p></div>
      </div></main>
    )}>
      <Screens />
    </SessionProvider>
  );
}
