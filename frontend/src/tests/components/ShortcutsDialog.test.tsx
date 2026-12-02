import { describe, it, expect, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import axe from 'axe-core';
import ShortcutsDialog from '../../components/ShortcutsDialog';
import ThemeToggle from '../../components/ThemeToggle';

const shortcuts = [
  { keys: ['?'], label: 'Show keyboard shortcuts' },
  { keys: ['S'], label: 'Open settings' },
];

describe('ShortcutsDialog', () => {
  it('renders nothing when closed', () => {
    render(
      <ShortcutsDialog isOpen={false} onClose={vi.fn()} shortcuts={shortcuts} enabled onEnabledChange={vi.fn()} />,
    );
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('is a labelled modal dialog listing each shortcut', () => {
    render(<ShortcutsDialog isOpen onClose={vi.fn()} shortcuts={shortcuts} enabled onEnabledChange={vi.fn()} />);

    const dialog = screen.getByRole('dialog');
    expect(dialog).toHaveAttribute('aria-modal', 'true');
    expect(dialog).toHaveAccessibleName();
    expect(screen.getByText('Open settings')).toBeInTheDocument();
    expect(screen.getAllByRole('row')).toHaveLength(shortcuts.length + 1);
  });

  // Focus moving into the dialog depends on layout, which jsdom does not
  // compute; it is verified in the in-browser audit.
  it('closes on Escape', () => {
    const onClose = vi.fn();
    render(<ShortcutsDialog isOpen onClose={onClose} shortcuts={shortcuts} enabled onEnabledChange={vi.fn()} />);

    fireEvent.keyDown(document, { key: 'Escape' });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('exposes the on/off switch state and reports changes', () => {
    const onEnabledChange = vi.fn();
    render(<ShortcutsDialog isOpen onClose={vi.fn()} shortcuts={shortcuts} enabled onEnabledChange={onEnabledChange} />);

    const toggle = screen.getByRole('switch');
    expect(toggle).toHaveAttribute('aria-checked', 'true');
    expect(toggle).toHaveAccessibleName();
    fireEvent.click(toggle);
    expect(onEnabledChange).toHaveBeenCalledWith(false);
  });

  it('has no axe violations', async () => {
    const { container } = render(
      <ShortcutsDialog isOpen onClose={vi.fn()} shortcuts={shortcuts} enabled onEnabledChange={vi.fn()} />,
    );
    // Colour contrast needs real layout; it is covered by the in-browser audit.
    const results = await axe.run(container, { rules: { 'color-contrast': { enabled: false }, region: { enabled: false } } });
    expect(results.violations).toEqual([]);
  });
});

describe('ThemeToggle', () => {
  it('names the action it will perform and calls onToggle', () => {
    const onToggle = vi.fn();
    const { rerender } = render(<ThemeToggle theme="dark" onToggle={onToggle} />);

    const button = screen.getByRole('button');
    expect(button).toHaveAccessibleName(/light/i);
    fireEvent.click(button);
    expect(onToggle).toHaveBeenCalledTimes(1);

    rerender(<ThemeToggle theme="light" onToggle={onToggle} />);
    expect(screen.getByRole('button')).toHaveAccessibleName(/dark/i);
  });
});
