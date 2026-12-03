import { it, expect } from "vitest";
import { mutationKeys } from "./queryClient";

it("invalidates memory changes without turning search into a mutation loop", () => {
  expect(mutationKeys("/memory/v1/search", "owner")).toEqual([]);
  expect(mutationKeys("/memory/v1/memories/id", "owner")).toContainEqual(["memory", "owner"]);
});
