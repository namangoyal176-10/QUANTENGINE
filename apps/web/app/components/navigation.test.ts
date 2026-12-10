import { expect, test } from "vitest";

import { authPath, dashboardPath, terminalDestination, workspaceMode } from "./navigation";

test("auth links preserve a known destination and mode", () => {
  expect(authPath("login", "/terminal/pretrade", "beginner"))
    .toBe("/login?next=%2Fterminal%2Fpretrade&mode=beginner");
  expect(dashboardPath("professional")).toBe("/terminal/professional");
  expect(terminalDestination("/terminal/prediction")).toBe("/terminal/prediction");
  expect(workspaceMode("expert")).toBeUndefined();
});

test("untrusted return paths cannot leave the terminal", () => {
  for (const path of ["//example.com", "https://example.com/terminal", "/terminal//markets", "/terminal/../login", "/terminal/markets?next=https://example.com", "/terminal/unknown"]) {
    expect(terminalDestination(path)).toBeUndefined();
  }
});
