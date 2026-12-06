// One place for every value a client revision touches.
import { Easing, interpolate, spring } from "remotion";
export const FPS = 60;
export const W = 1920, H = 1080;
export const C = {
  paper: "#FBFAFD", lav: "#EDE9FB", lav2: "#D9D1F7", iris: "#6A5CE0", ink: "#14121C",
  mute: "#6E6A80", tint: "#BBB0EF", glass: "rgba(255,255,255,.55)",
};
export const COPY = {
  line1: "Keep a quarter ready.",
  line2: "Let the rest earn.",
  rules: ["≥ 25% ready any day", "25% US Treasuries", "≤ 15% lending", "48 h notice to change"],
  rim: " ≥ 25% READY ANY DAY · 25% US TREASURIES · ≤ 15% LENDING · 48 H NOTICE TO CHANGE ·",
  strike: "Signed once. Enforced by code.",
  sleeves: [
    { name: "US dollar cash", sub: "USDC · ready any day", pct: 60, logo: "logos/usdc.svg" },
    { name: "US Treasuries", sub: "Etherfuse USTRY", pct: 25, logo: "logos/ustry.png" },
    { name: "Lending", sub: "Blend", pct: 15, logo: "logos/blend.svg" },
  ],
  bridge: "Bring dollars from Base. Here in under a minute.",
  payoff: ["Your money.", "Your rules.", "Enforced."],
  cta: "Live on Stellar testnet",
  url: "constella-app-rho.vercel.app",
  fine: "Testnet · not audited yet · not financial advice",
};
// Scene frame ranges (sum = 1800). Overlaps are handled inside scenes.
export const S = {
  type: [0, 240], listen: [240, 540], strike: [540, 900], inside: [900, 1260], bridge: [1260, 1530], payoff: [1530, 1800],
} as const;
export const STRIKE_F = 672; // die hits on a beat (11.2 s)
export const clamp = (x: number, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const easeIO = Easing.bezier(0.65, 0, 0.35, 1);
export const easeOut = Easing.bezier(0.16, 1, 0.3, 1);
export const easeIn = Easing.bezier(0.7, 0, 0.84, 0);
export const ramp = (f: number, a: number, b: number, ease = easeIO) =>
  interpolate(f, [a, b], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: ease });
export const pop = (f: number, start: number, damping = 14) =>
  spring({ frame: f - start, fps: FPS, config: { damping, stiffness: 140, mass: 1 } });
// deterministic noise for "nothing ever fully stops"
export const drift = (f: number, seed = 0, amp = 1) =>
  amp * (Math.sin(f * 0.013 + seed) * 0.6 + Math.sin(f * 0.031 + seed * 2.1) * 0.4);
