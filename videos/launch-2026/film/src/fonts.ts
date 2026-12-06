import { loadFont as jakarta } from "@remotion/google-fonts/PlusJakartaSans";
import { loadFont as geistMono } from "@remotion/google-fonts/GeistMono";
export const sans = jakarta("normal", { weights: ["300", "400", "500", "600"], subsets: ["latin"] });
export const mono = geistMono("normal", { weights: ["400", "500"], subsets: ["latin"] });
export const SANS = sans.fontFamily, MONO = mono.fontFamily;
export const fontsReady = () => Promise.all([sans.waitUntilDone(), mono.waitUntilDone()]);
