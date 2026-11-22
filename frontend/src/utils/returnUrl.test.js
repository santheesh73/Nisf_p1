import { describe, expect, it } from "vitest";
import { buildLoginUrl, getSafeNext, readNext } from "./returnUrl";

describe("return URL helpers", () => {
  it("accepts same-origin absolute paths", () => {
    expect(getSafeNext("/history?limit=5#top")).toBe("/history?limit=5#top");
  });

  it.each(["https://evil.example", "//evil.example", "/\\evil.example", "history", "", null, undefined, 42])(
    "rejects unsafe target %s",
    (value) => expect(getSafeNext(value)).toBeNull(),
  );

  it("never bounces back to the auth pages", () => {
    expect(getSafeNext("/login")).toBeNull();
    expect(getSafeNext("/register?next=/x")).toBeNull();
  });

  it("builds and reads the login URL", () => {
    const url = buildLoginUrl({ pathname: "/jobs/abc/result", search: "?tab=2", hash: "" });
    expect(url).toBe("/login?next=%2Fjobs%2Fabc%2Fresult%3Ftab%3D2");
    expect(readNext(url.split("?").slice(1).join("?"))).toBe("/jobs/abc/result?tab=2");
    expect(buildLoginUrl({ pathname: "/login", search: "", hash: "" })).toBe("/login");
  });
});
