// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { useToast } from "./toast";

beforeEach(() => void vi.useFakeTimers());
afterEach(() => void vi.useRealTimers());

test("un message disparaît seul", () => {
  const { result } = renderHook(() => useToast(3200));
  act(() => result.current[1]("Agent créé."));
  act(() => void vi.advanceTimersByTime(3100));
  expect(result.current[0]).toBe("Agent créé.");
  act(() => void vi.advanceTimersByTime(200));
  expect(result.current[0]).toBeNull();
});

test("l'ancien minuteur n'efface pas un message arrivé au même instant", () => {
  const { result } = renderHook(() => useToast(3200));
  act(() => result.current[1]("Agent créé."));
  // Le nouveau message est demandé, puis l'ancien minuteur se déclenche avant l'affichage.
  act(() => {
    result.current[1]("Agent supprimé.");
    vi.advanceTimersByTime(3200);
  });
  expect(result.current[0]).toBe("Agent supprimé.");
  act(() => void vi.advanceTimersByTime(3200));
  expect(result.current[0]).toBeNull();
});
