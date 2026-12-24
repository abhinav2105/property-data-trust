import { useState } from "react";

const KEY = "reviewer-name";

/** The reviewer's name, remembered in this browser. */
export function useReviewer(): [string, (name: string) => void] {
  const [name, setName] = useState(() => {
    try {
      return localStorage.getItem(KEY) ?? "";
    } catch {
      return "";
    }
  });
  function rename(next: string) {
    setName(next);
    try {
      localStorage.setItem(KEY, next);
    } catch {
      // The name just won't be remembered next time.
    }
  }
  return [name, rename];
}
