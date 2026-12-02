import { useId, useRef } from "react";
import { useTranslation } from "react-i18next";
import { useSlideOver } from "../hooks/useSlideOver";

export interface ShortcutDescription {
  /** Keys to show, e.g. ["S"] or ["Esc"]. */
  keys: string[];
  /** Translated description of the action. */
  label: string;
}

interface ShortcutsDialogProps {
  isOpen: boolean;
  onClose: () => void;
  shortcuts: ShortcutDescription[];
  enabled: boolean;
  onEnabledChange: (enabled: boolean) => void;
}

/** Modal listing the keyboard shortcuts, with a switch to turn them off. */
export default function ShortcutsDialog({
  isOpen,
  onClose,
  shortcuts,
  enabled,
  onEnabledChange,
}: ShortcutsDialogProps) {
  const { t } = useTranslation();
  const panelRef = useRef<HTMLDivElement>(null);
  const titleId = useId();
  const descriptionId = useId();
  const switchLabelId = useId();
  useSlideOver({ isOpen, onClose, panelRef });

  if (!isOpen) return null;

  return (
    <>
      <div
        className="fixed inset-0 bg-black/60 backdrop-blur-sm z-40"
        onClick={onClose}
        aria-hidden="true"
      />
      <div className="fixed inset-0 z-50 flex items-center justify-center p-4 pointer-events-none">
        <div
          ref={panelRef}
          role="dialog"
          aria-modal="true"
          aria-labelledby={titleId}
          aria-describedby={descriptionId}
          data-testid="shortcuts-dialog"
          className="pointer-events-auto w-full max-w-lg max-h-[calc(100vh-2rem)] overflow-y-auto bg-dark-900 border border-dark-700 rounded-2xl shadow-2xl"
        >
          <div className="flex items-center justify-between px-6 py-4 border-b border-dark-700">
            <h2 id={titleId} className="text-lg font-semibold text-dark-100">
              {t("shortcuts.title")}
            </h2>
            <button
              type="button"
              onClick={onClose}
              className="p-2 hover:bg-dark-800 rounded-lg transition-colors text-dark-400 hover:text-dark-200"
              aria-label={t("actions.close")}
            >
              <svg
                className="w-5 h-5"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                aria-hidden="true"
              >
                <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
          </div>

          <div className="px-6 py-4 space-y-4">
            <p id={descriptionId} className="text-sm text-dark-400">
              {t("shortcuts.description")}
            </p>

            <div className="flex items-center justify-between gap-4 p-3 bg-dark-800 rounded-lg">
              <span id={switchLabelId} className="text-sm text-dark-200">
                {t("shortcuts.enable")}
              </span>
              <button
                type="button"
                role="switch"
                aria-checked={enabled}
                aria-labelledby={switchLabelId}
                onClick={() => onEnabledChange(!enabled)}
                data-testid="shortcuts-enabled-switch"
                className={`relative w-11 h-6 shrink-0 rounded-full border transition-colors ${
                  enabled
                    ? "bg-primary-500 border-primary-600"
                    : "bg-dark-800 border-control"
                }`}
              >
                <span
                  aria-hidden="true"
                  className={`absolute top-0.5 w-4 h-4 rounded-full shadow-sm transition-all ${
                    enabled ? "left-6 bg-ink" : "left-1 bg-dark-300"
                  }`}
                />
              </button>
            </div>

            <table className="w-full text-sm">
              <caption className="sr-only">{t("shortcuts.title")}</caption>
              <thead>
                <tr className="text-left text-dark-400">
                  <th scope="col" className="py-2 pr-4 font-medium">
                    {t("shortcuts.columnKey")}
                  </th>
                  <th scope="col" className="py-2 font-medium">
                    {t("shortcuts.columnAction")}
                  </th>
                </tr>
              </thead>
              <tbody>
                {shortcuts.map((shortcut) => (
                  <tr key={shortcut.label} className="border-t border-dark-700">
                    <td className="py-2 pr-4 whitespace-nowrap">
                      {shortcut.keys.map((key) => (
                        <kbd
                          key={key}
                          className="inline-block min-w-[1.75rem] px-1.5 py-0.5 mr-1 text-center font-mono text-xs text-dark-100 bg-dark-800 border border-control rounded"
                        >
                          {key}
                        </kbd>
                      ))}
                    </td>
                    <td className="py-2 text-dark-200">{shortcut.label}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </>
  );
}
