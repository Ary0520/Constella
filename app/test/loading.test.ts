/** The global "reading the network" signal behind the top-bar loading line. */
import { describe, expect, it } from "vitest";
import { loading } from "../src/ui/hooks";

describe("loading signal", () => {
  it("is on while any read is pending and tells subscribers", () => {
    const seen: boolean[] = [];
    const off = loading.subscribe((v) => seen.push(v));
    const a = loading.start(), b = loading.start();
    expect(loading.active()).toBe(true);
    a(); expect(loading.active()).toBe(true);
    b(); expect(loading.active()).toBe(false);
    b(); expect(loading.active()).toBe(false); // ending twice never goes negative
    off();
    expect(seen).toEqual([true, false]);
  });
});
