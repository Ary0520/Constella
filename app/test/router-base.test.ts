/** One domain (owner, 4 Dec): the landing page at "/", the product under "/app". */
import { describe, expect, it } from "vitest";
import { APP_BASE, appPath, inviteLink, matchRoute } from "../src/router";

const V = "CBDFNYGHHU5EOIXUVEKRDKOMO3S5ZVPMOOIAVB5GUCAWPU5CHPTXU34V";

describe("routes under /app", () => {
  it("matches every screen under the base", () => {
    expect(APP_BASE).toBe("/app");
    expect(matchRoute("/app").name).toBe("home");
    expect(matchRoute("/app/").name).toBe("home");
    expect(matchRoute("/app/new").name).toBe("new");
    expect(matchRoute(`/app/vault/${V}`)).toEqual({ name: "vault", params: { id: V } });
    expect(matchRoute("/app/facts").name).toBe("facts");
    expect(matchRoute("/app/nope").name).toBe("notfound");
  });
  it("does not treat a lookalike prefix as the app", () => {
    expect(matchRoute("/apple/new").name).toBe("notfound");
  });
  it("prefixes app paths once, keeps queries", () => {
    expect(appPath("/")).toBe("/app");
    expect(appPath("/new?q=runway")).toBe("/app/new?q=runway");
    expect(appPath(`/vault/${V}`)).toBe(`/app/vault/${V}`);
    expect(appPath("/app/new")).toBe("/app/new");
    expect(appPath("?pair=ABCD1234")).toBe("/app?pair=ABCD1234");
  });
  it("invitation links point into the app", () => {
    expect(inviteLink("https://x.example", "recover", "ABCD1234")).toBe("https://x.example/app?recover=ABCD1234");
  });
});
