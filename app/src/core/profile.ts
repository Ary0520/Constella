/**
 * The onboarding profile (owner, 2 Dec 2026): asked once when an account is made,
 * kept on this device only (localStorage, per account). It prepares Stella:
 * the country is the jurisdiction the engine checks eligibility against, the
 * experience sets how plainly she talks, the goal is her first topic.
 */
export interface Profile {
  name: string;
  who: "individual" | "company";
  country: string; // ISO 3166-1 alpha-2
  experience: "new" | "some" | "expert";
  goal: "runway" | "savings" | "reserve" | "exploring";
}

const KEY = (account: string) => `constella-profile:${account}`;

// Sanctioned jurisdictions (CU, IR, KP) are refused by the engine and are not offered.
export const COUNTRIES = [
  ["IN", "India"], ["DE", "Germany"], ["GB", "United Kingdom"], ["US", "United States"], ["FR", "France"],
  ["NL", "Netherlands"], ["ES", "Spain"], ["IT", "Italy"], ["IE", "Ireland"], ["CH", "Switzerland"],
  ["SG", "Singapore"], ["AE", "United Arab Emirates"], ["CA", "Canada"], ["AU", "Australia"], ["BR", "Brazil"],
  ["MX", "Mexico"], ["AR", "Argentina"], ["NG", "Nigeria"], ["KE", "Kenya"], ["ZA", "South Africa"],
  ["JP", "Japan"], ["KR", "South Korea"], ["HK", "Hong Kong"], ["PH", "Philippines"], ["ID", "Indonesia"],
].map(([code, name]) => ({ code, name }));

export function loadProfile(account: string): Profile | null {
  try {
    const p = JSON.parse(localStorage.getItem(KEY(account)) ?? "null");
    return p && typeof p.country === "string" && typeof p.who === "string" && typeof p.goal === "string" && typeof p.experience === "string" ? p : null;
  } catch { return null; }
}

export function saveProfile(account: string, p: Profile): void {
  try { localStorage.setItem(KEY(account), JSON.stringify(p)); } catch { /* private mode: Stella just asks again */ }
}

/** Professional / institutional classes come through a licensed partner (feature availability); the app is retail. */
export const investorClass = (_p: Profile) => "retail";

const GOAL: Record<Profile["goal"], string> = {
  runway: "keeping your runway safe", savings: "savings you won't touch for a while", reserve: "a reserve you might need any time", exploring: "finding a setup that fits you",
};

export function stellaOpening(p: Profile): string {
  const hi = p.name.trim() ? `Hi ${p.name.trim()}` : "Hi";
  return `${hi}, I'm Stella. You said this is about ${GOAL[p.goal]}. Tell me a bit more in your own words: what is the money for, and when might you need it?`;
}
