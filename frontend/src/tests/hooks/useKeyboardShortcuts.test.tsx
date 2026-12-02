import { describe, it, expect, beforeEach, vi } from 'vitest';
import { act, fireEvent, renderHook } from '@testing-library/react';
import {
  SHORTCUTS_STORAGE_KEY,
  isTypingTarget,
  useKeyboardShortcuts,
} from '../../hooks/useKeyboardShortcuts';

describe('useKeyboardShortcuts', () => {
  beforeEach(() => {
    window.localStorage.clear();
    document.body.innerHTML = '';
  });

  it('runs the matching shortcut, case-insensitively', () => {
    const run = vi.fn();
    renderHook(() => useKeyboardShortcuts([{ key: 's', run }]));

    fireEvent.keyDown(document.body, { key: 's' });
    fireEvent.keyDown(document.body, { key: 'S' });
    fireEvent.keyDown(document.body, { key: 'x' });

    expect(run).toHaveBeenCalledTimes(2);
  });

  it('does not fire while the user is typing', () => {
    const run = vi.fn();
    renderHook(() => useKeyboardShortcuts([{ key: 's', run }]));
    const input = document.createElement('input');
    const textarea = document.createElement('textarea');
    document.body.append(input, textarea);

    fireEvent.keyDown(input, { key: 's' });
    fireEvent.keyDown(textarea, { key: 's' });

    expect(run).not.toHaveBeenCalled();
  });

  it('does not fire with a modifier key held', () => {
    const run = vi.fn();
    renderHook(() => useKeyboardShortcuts([{ key: 's', run }]));

    fireEvent.keyDown(document.body, { key: 's', ctrlKey: true });
    fireEvent.keyDown(document.body, { key: 's', metaKey: true });
    fireEvent.keyDown(document.body, { key: 's', altKey: true });

    expect(run).not.toHaveBeenCalled();
  });

  it('does not fire while blocked (a modal is open)', () => {
    const run = vi.fn();
    renderHook(() => useKeyboardShortcuts([{ key: 's', run }], { blocked: true }));

    fireEvent.keyDown(document.body, { key: 's' });

    expect(run).not.toHaveBeenCalled();
  });

  it('respects the `when` condition', () => {
    const run = vi.fn();
    renderHook(() => useKeyboardShortcuts([{ key: 'n', run, when: () => false }]));

    fireEvent.keyDown(document.body, { key: 'n' });

    expect(run).not.toHaveBeenCalled();
  });

  it('can be turned off, remembers it, and keeps the help key working', () => {
    const run = vi.fn();
    const help = vi.fn();
    const { result } = renderHook(() =>
      useKeyboardShortcuts(
        [
          { key: 's', run },
          { key: '?', run: help },
        ],
        { alwaysKey: '?' },
      ),
    );
    expect(result.current.enabled).toBe(true);

    act(() => result.current.setEnabled(false));
    fireEvent.keyDown(document.body, { key: 's' });
    fireEvent.keyDown(document.body, { key: '?' });

    expect(run).not.toHaveBeenCalled();
    expect(help).toHaveBeenCalledTimes(1);
    expect(window.localStorage.getItem(SHORTCUTS_STORAGE_KEY)).toBe('off');

    act(() => result.current.setEnabled(true));
    fireEvent.keyDown(document.body, { key: 's' });
    expect(run).toHaveBeenCalledTimes(1);
  });

  it('starts disabled when the saved preference is off', () => {
    window.localStorage.setItem(SHORTCUTS_STORAGE_KEY, 'off');
    const { result } = renderHook(() => useKeyboardShortcuts([]));
    expect(result.current.enabled).toBe(false);
  });
});

describe('isTypingTarget', () => {
  it('treats text fields as typing targets but not buttons or checkboxes', () => {
    const text = document.createElement('input');
    const checkbox = Object.assign(document.createElement('input'), { type: 'checkbox' });
    expect(isTypingTarget(text)).toBe(true);
    expect(isTypingTarget(document.createElement('textarea'))).toBe(true);
    expect(isTypingTarget(document.createElement('select'))).toBe(true);
    expect(isTypingTarget(checkbox)).toBe(false);
    expect(isTypingTarget(document.createElement('button'))).toBe(false);
    expect(isTypingTarget(null)).toBe(false);
  });
});
