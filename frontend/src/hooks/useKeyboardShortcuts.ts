import { useCallback, useEffect, useState } from "react";

export const SHORTCUTS_STORAGE_KEY = "duckling.shortcuts";

export interface Shortcut {
  /** The key as reported by KeyboardEvent.key, lower case (e.g. "s", "?"). */
  key: string;
  /** What the shortcut does. */
  run: () => void;
  /** Return false to make the shortcut a no-op in the current state. */
  when?: () => boolean;
}

const readEnabled = (): boolean => {
  try {
    return window.localStorage.getItem(SHORTCUTS_STORAGE_KEY) !== "off";
  } catch {
    return true;
  }
};

/** True when the event target is somewhere the user types text. */
export const isTypingTarget = (target: EventTarget | null): boolean => {
  if (!(target instanceof HTMLElement)) return false;
  if (target.isContentEditable) return true;
  const tag = target.tagName;
  if (tag === "TEXTAREA" || tag === "SELECT") return true;
  if (tag === "INPUT") {
    const type = (target as HTMLInputElement).type;
    return !["button", "checkbox", "radio", "range", "submit", "reset", "file"].includes(type);
  }
  return false;
};

/**
 * Global single-key shortcuts.
 *
 * Follows WCAG 2.1 SC 2.1.4 (Character Key Shortcuts): shortcuts can be turned
 * off, and the choice is remembered. They never fire while the user is typing
 * in a field, while a modifier key is held (so browser and assistive-technology
 * shortcuts keep working), or while `blocked` is true (a modal dialog is open).
 *
 * `alwaysKey` names one shortcut (the help dialog) that stays available when
 * shortcuts are turned off, so the setting can be found again from the keyboard.
 */
export function useKeyboardShortcuts(
  shortcuts: Shortcut[],
  { blocked = false, alwaysKey }: { blocked?: boolean; alwaysKey?: string } = {},
): { enabled: boolean; setEnabled: (enabled: boolean) => void } {
  const [enabled, setEnabledState] = useState<boolean>(readEnabled);

  const setEnabled = useCallback((next: boolean) => {
    try {
      window.localStorage.setItem(SHORTCUTS_STORAGE_KEY, next ? "on" : "off");
    } catch {
      // Storage unavailable: the choice lasts for this page only.
    }
    setEnabledState(next);
  }, []);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (blocked || event.defaultPrevented || event.repeat) return;
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      if (isTypingTarget(event.target)) return;

      const key = event.key.length === 1 ? event.key.toLowerCase() : event.key;
      if (!enabled && key !== alwaysKey) return;

      const shortcut = shortcuts.find((s) => s.key === key);
      if (!shortcut) return;
      if (shortcut.when && !shortcut.when()) return;

      event.preventDefault();
      shortcut.run();
    };

    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [shortcuts, blocked, enabled, alwaysKey]);

  return { enabled, setEnabled };
}
