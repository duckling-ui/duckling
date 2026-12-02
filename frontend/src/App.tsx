/*
 * The MIT License (MIT)
 *
 * Copyright (c) 2022-present David G. Simmons
 *
 * Permission is hereby granted, free of charge, to any person obtaining a copy
 * of this software and associated documentation files (the "Software"), to deal
 * in the Software without restriction, including without limitation the rights
 * to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
 * copies of the Software, and to permit persons to whom the Software is
 * furnished to do so, subject to the following conditions:
 *
 * The above copyright notice and this permission notice shall be included in all
 * copies or substantial portions of the Software.
 *
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 * IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 * FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 * AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 * LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 * OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 * SOFTWARE.
 */

import { useState, useCallback, useMemo } from "react";
import { useTranslation } from "react-i18next";
import { motion, AnimatePresence } from "framer-motion";
import { useConversion } from "./hooks/useConversion";
import DropZone from "./components/DropZone";
import ConversionProgress from "./components/ConversionProgress";
import ExportOptions from "./components/ExportOptions";
import SettingsPanel from "./components/SettingsPanel";
import HistoryPanel from "./components/HistoryPanel";
import StatsPanel from "./components/StatsPanel";
import DocsPanel from "./components/DocsPanel";
import { ScrollableRegion } from "./components/ScrollableRegion";
import ThemeToggle from "./components/ThemeToggle";
import ShortcutsDialog from "./components/ShortcutsDialog";
import { useTheme } from "./hooks/useTheme";
import { useKeyboardShortcuts } from "./hooks/useKeyboardShortcuts";
import type { Shortcut } from "./hooks/useKeyboardShortcuts";
import type { HistoryEntry, ConversionResult } from "./types";

// App version from package.json
const APP_VERSION = "0.2.0";

export default function App() {
  const { t, i18n } = useTranslation();
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [statsOpen, setStatsOpen] = useState(false);
  const [docsOpen, setDocsOpen] = useState(false);
  const [shortcutsOpen, setShortcutsOpen] = useState(false);
  const { theme, toggleTheme } = useTheme();

  const {
    state,
    currentJob,
    result,
    error,
    progress,
    statusMessage,
    conversionSource,
    isUploading,
    isUploadingMultipleFiles,
    uploadFiles,
    startUrlConversion,
    downloadFormat,
    reset,
    loadResult,
    batchMode,
    batchJobs,
    batchProgress,
    selectBatchResult,
  } = useConversion({
    onComplete: (result: ConversionResult) => {
      console.log("Conversion complete:", result);
    },
    onError: (error: string) => {
      console.error("Conversion error:", error);
    },
  });

  const handleFilesAcceptedUnified = useCallback(
    (files: File[], options?: { page_range?: [number, number] }) => {
      uploadFiles(files, undefined, options);
    },
    [uploadFiles],
  );

  /** URL tab: hand off URL conversion to useConversion state machine. */
  const handleUrlsSubmittedUnified = useCallback(
    (urls: string[], options?: { page_range?: [number, number] }) => {
      startUrlConversion(urls, undefined, options);
    },
    [startUrlConversion],
  );

  const handleHistorySelect = useCallback(
    async (entry: HistoryEntry) => {
      setHistoryOpen(false);

      // Only load if the conversion was completed
      if (entry.status === "completed" && entry.id) {
        try {
          await loadResult(entry.id);
        } catch (error) {
          console.error("Failed to load document from history:", error);
        }
      }
    },
    [loadResult],
  );

  // Switch the upload area to one of its tabs and move focus there.
  const focusInputMode = useCallback((mode: "files" | "urls") => {
    const tab = document.getElementById(`dropzone-tab-${mode}`);
    if (!(tab instanceof HTMLButtonElement) || tab.disabled) return;
    tab.click();
    tab.focus();
    if (mode === "urls") {
      // The URL field is rendered after the tab switch.
      window.requestAnimationFrame(() => {
        document
          .querySelector<HTMLTextAreaElement>("#dropzone-panel-urls textarea")
          ?.focus();
      });
    }
  }, []);

  const shortcuts = useMemo<Shortcut[]>(
    () => [
      { key: "?", run: () => setShortcutsOpen(true) },
      { key: "s", run: () => setSettingsOpen(true) },
      { key: "h", run: () => setHistoryOpen(true) },
      { key: "t", run: () => setStatsOpen(true) },
      { key: "d", run: () => setDocsOpen(true) },
      { key: "m", run: toggleTheme },
      { key: "u", run: () => focusInputMode("files"), when: () => state === "idle" },
      { key: "l", run: () => focusInputMode("urls"), when: () => state === "idle" },
      {
        key: "n",
        run: reset,
        when: () => state === "complete" || state === "error",
      },
    ],
    [focusInputMode, reset, state, toggleTheme],
  );

  // Shortcuts are suspended while any modal panel is open (Escape still closes it).
  const anyPanelOpen =
    settingsOpen || historyOpen || statsOpen || docsOpen || shortcutsOpen;
  const { enabled: shortcutsEnabled, setEnabled: setShortcutsEnabled } =
    useKeyboardShortcuts(shortcuts, { blocked: anyPanelOpen, alwaysKey: "?" });

  const shortcutDescriptions = useMemo(
    () => [
      { keys: ["?"], label: t("shortcuts.showHelp") },
      { keys: ["S"], label: t("shortcuts.openSettings") },
      { keys: ["H"], label: t("shortcuts.openHistory") },
      { keys: ["T"], label: t("shortcuts.openStats") },
      { keys: ["D"], label: t("shortcuts.openDocs") },
      { keys: ["M"], label: t("shortcuts.toggleTheme") },
      { keys: ["U"], label: t("shortcuts.focusUpload") },
      { keys: ["L"], label: t("shortcuts.focusUrls") },
      { keys: ["N"], label: t("shortcuts.newConversion") },
      { keys: ["Esc"], label: t("shortcuts.closePanel") },
    ],
    [t],
  );

  return (
    <div className="min-h-screen flex flex-col" data-testid="app-root">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:px-4 focus:py-2 focus:rounded-lg focus:bg-primary-500 focus:text-ink focus:font-medium"
      >
        {t("app.skipToContent")}
      </a>
      {/* Header */}
      <header
        className="sticky top-0 z-30 bg-dark-950/80 backdrop-blur-xl border-b border-dark-800"
        data-testid="app-header"
      >
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          {/* Wraps onto a second row on narrow screens so nothing needs
              horizontal scrolling (WCAG 1.4.10 Reflow). */}
          <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1 min-h-16 py-2">
            {/* Logo */}
            <div className="flex items-center gap-3">
              <img
                src="/duckling.png"
                alt="Duckling Logo"
                className="w-10 h-10 rounded-lg"
              />
              <div>
                <div className="flex items-center gap-2">
                  <h1 className="text-lg font-bold text-dark-100">
                    {t("app.name")}
                  </h1>
                  <span className="px-1.5 py-0.5 text-[10px] font-medium bg-primary-500/20 text-primary-400 rounded">
                    v{APP_VERSION}
                  </span>
                </div>
                <p className="hidden sm:block text-xs text-dark-500">
                  {t("app.tagline")}
                </p>
              </div>
            </div>

            {/* Actions */}
            <div className="flex flex-wrap items-center justify-end gap-1 sm:gap-2 ml-auto">
              {/* Language switcher */}
              <label className="sr-only" htmlFor="language-select">
                {t("language.label")}
              </label>
              <div className="relative">
                <select
                  id="language-select"
                  value={
                    i18n.language?.toLowerCase().startsWith("es")
                      ? "es"
                      : i18n.language?.toLowerCase().startsWith("fr")
                        ? "fr"
                        : i18n.language?.toLowerCase().startsWith("de")
                          ? "de"
                          : "en"
                  }
                  onChange={(e) => void i18n.changeLanguage(e.target.value)}
                  className="bg-dark-800 text-dark-200 text-sm rounded-lg px-2 py-1.5 pr-8 border border-control hover:border-dark-300 focus:outline-none focus:ring-2 focus:ring-primary-400 appearance-none cursor-pointer"
                  aria-label={t("language.label")}
                >
                  <option value="en">🇺🇸 {t("language.en")}</option>
                  <option value="es">🇪🇸 {t("language.es")}</option>
                  <option value="fr">🇫🇷 {t("language.fr")}</option>
                  <option value="de">🇩🇪 {t("language.de")}</option>
                </select>
              </div>

              <button
                type="button"
                onClick={() => setStatsOpen(true)}
                className="p-2.5 hover:bg-dark-800 rounded-lg transition-colors group"
                title={t("actions.stats")}
                aria-label={t("actions.stats")}
                aria-keyshortcuts="t"
              >
                <svg
                  className="w-5 h-5 text-dark-400 group-hover:text-dark-200"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  aria-hidden="true"
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    d="M3 13h2v-2H3v2zm0 4h2v-2H3v2zm0-8h2V7H3v2zm4 4h14v-2H7v2zm0 4h14v-2H7v2zM7 7v2h14V7H7z"
                  />
                </svg>
              </button>
              <button
                type="button"
                onClick={() => setDocsOpen(true)}
                className="p-2.5 hover:bg-dark-800 rounded-lg transition-colors group"
                title={t("actions.documentation")}
                aria-label={t("actions.documentation")}
                aria-keyshortcuts="d"
              >
                <svg
                  className="w-5 h-5 text-dark-400 group-hover:text-dark-200"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  aria-hidden="true"
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    d="M12 6.042A8.967 8.967 0 006 3.75c-1.052 0-2.062.18-3 .512v14.25A8.987 8.987 0 016 18c2.305 0 4.408.867 6 2.292m0-14.25a8.966 8.966 0 016-2.292c1.052 0 2.062.18 3 .512v14.25A8.987 8.987 0 0018 18a8.967 8.967 0 00-6 2.292m0-14.25v14.25"
                  />
                </svg>
              </button>
              <button
                type="button"
                onClick={() => setHistoryOpen(true)}
                className="p-2.5 hover:bg-dark-800 rounded-lg transition-colors group"
                title={t("actions.history")}
                aria-label={t("actions.history")}
                aria-keyshortcuts="h"
                data-testid="open-history"
              >
                <svg
                  className="w-5 h-5 text-dark-400 group-hover:text-dark-200"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  aria-hidden="true"
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    d="M12 6v6h4.5m4.5 0a9 9 0 11-18 0 9 9 0 0118 0z"
                  />
                </svg>
              </button>
              <button
                type="button"
                onClick={() => setSettingsOpen(true)}
                className="p-2.5 hover:bg-dark-800 rounded-lg transition-colors group"
                title={t("actions.settings")}
                aria-label={t("actions.settings")}
                aria-keyshortcuts="s"
                data-testid="open-settings"
              >
                <svg
                  className="w-5 h-5 text-dark-400 group-hover:text-dark-200"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  aria-hidden="true"
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    d="M9.594 3.94c.09-.542.56-.94 1.11-.94h2.593c.55 0 1.02.398 1.11.94l.213 1.281c.063.374.313.686.645.87.074.04.147.083.22.127.324.196.72.257 1.075.124l1.217-.456a1.125 1.125 0 011.37.49l1.296 2.247a1.125 1.125 0 01-.26 1.431l-1.003.827c-.293.24-.438.613-.431.992a6.759 6.759 0 010 .255c-.007.378.138.75.43.99l1.005.828c.424.35.534.954.26 1.43l-1.298 2.247a1.125 1.125 0 01-1.369.491l-1.217-.456c-.355-.133-.75-.072-1.076.124a6.57 6.57 0 01-.22.128c-.331.183-.581.495-.644.869l-.213 1.28c-.09.543-.56.941-1.11.941h-2.594c-.55 0-1.02-.398-1.11-.94l-.213-1.281c-.062-.374-.312-.686-.644-.87a6.52 6.52 0 01-.22-.127c-.325-.196-.72-.257-1.076-.124l-1.217.456a1.125 1.125 0 01-1.369-.49l-1.297-2.247a1.125 1.125 0 01.26-1.431l1.004-.827c.292-.24.437-.613.43-.992a6.932 6.932 0 010-.255c.007-.378-.138-.75-.43-.99l-1.004-.828a1.125 1.125 0 01-.26-1.43l1.297-2.247a1.125 1.125 0 011.37-.491l1.216.456c.356.133.751.072 1.076-.124.072-.044.146-.087.22-.128.332-.183.582-.495.644-.869l.214-1.281z"
                  />
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"
                  />
                </svg>
              </button>
              <ThemeToggle theme={theme} onToggle={toggleTheme} />
              <button
                type="button"
                onClick={() => setShortcutsOpen(true)}
                className="p-2.5 hover:bg-dark-800 rounded-lg transition-colors group"
                title={t("shortcuts.title")}
                aria-label={t("shortcuts.title")}
                aria-keyshortcuts="?"
                data-testid="shortcuts-button"
              >
                <svg
                  className="w-5 h-5 text-dark-400 group-hover:text-dark-200"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  aria-hidden="true"
                >
                  <rect x="2.5" y="6" width="19" height="12" rx="2" />
                  <path
                    strokeLinecap="round"
                    d="M6.5 10h.01M10 10h.01M13.5 10h.01M17 10h.01M6.5 13.5h.01M17 13.5h.01M9.5 14h5"
                  />
                </svg>
              </button>
            </div>
          </div>
        </div>
      </header>

      {/* Main content */}
      {/* Always present so screen readers announce when a conversion finishes. */}
      <div className="sr-only" role="status" aria-live="polite">
        {state === "complete" ? t("export.completeTitle") : ""}
      </div>

      <main
        id="main-content"
        tabIndex={-1}
        className="flex-1 flex items-start justify-center pt-4 pb-4 px-4 sm:px-6 lg:px-8 focus:outline-none"
      >
        <div className="w-full max-w-5xl">
          <AnimatePresence mode="wait">
            {/* Idle state - show dropzone */}
            {state === "idle" && (
              <motion.div
                key="idle"
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -20 }}
                className="space-y-4"
              >
                <div className="text-center">
                  <motion.h2
                    className="text-3xl sm:text-4xl font-bold text-dark-100 mb-2"
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: 0.1 }}
                  >
                    {t("home.headline")}
                  </motion.h2>
                  <motion.p
                    className="text-dark-400 text-base max-w-xl mx-auto"
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: 0.2 }}
                  >
                    {t("home.subheadline")}
                  </motion.p>
                </div>
                <motion.div
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: 0.3 }}
                >
                  <DropZone
                    onFilesAccepted={handleFilesAcceptedUnified}
                    onUrlsSubmitted={handleUrlsSubmittedUnified}
                    isUploading={isUploading}
                  />
                </motion.div>

                {/* Feature highlights */}
                <motion.div
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: 0.4 }}
                  className="grid grid-cols-2 md:grid-cols-4 gap-3 mt-6"
                >
                  {[
                    {
                      icon: "👁️",
                      label: t("features.ocr"),
                      desc: t("features.ocrDesc"),
                    },
                    {
                      icon: "📊",
                      label: t("features.tables"),
                      desc: t("features.tablesDesc"),
                    },
                    {
                      icon: "🖼️",
                      label: t("features.images"),
                      desc: t("features.imagesDesc"),
                    },
                    {
                      icon: "🧩",
                      label: t("features.rag"),
                      desc: t("features.ragDesc"),
                    },
                  ].map((feature) => (
                    <div
                      key={feature.label}
                      className="glass rounded-xl p-3 text-center"
                    >
                      <span className="text-xl">{feature.icon}</span>
                      <p className="font-medium text-dark-200 mt-1.5 text-sm">
                        {feature.label}
                      </p>
                      <p className="text-xs text-dark-500 mt-0.5">
                        {feature.desc}
                      </p>
                    </div>
                  ))}
                </motion.div>
              </motion.div>
            )}

            {/* In-progress state (uploading + processing share one view to avoid visual reset) */}
            {(state === "uploading" || state === "processing") && (
              <motion.div
                key="in-progress"
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -20 }}
              >
                {state === "processing" && batchMode && batchJobs.length > 1 ? (
                  <BatchProgress
                    jobs={batchJobs}
                    progress={progress}
                    batchProgress={batchProgress}
                    statusMessage={statusMessage}
                  />
                ) : (
                  <ConversionProgress
                    progress={state === "uploading" ? 5 : progress}
                    message={
                      state === "uploading"
                        ? statusMessage ||
                          (isUploadingMultipleFiles
                            ? t("conversion.uploadingMultiple")
                            : t("conversion.uploadingSingle"))
                        : statusMessage
                    }
                    filename={currentJob?.filename}
                    source={conversionSource}
                  />
                )}
              </motion.div>
            )}

            {/* Complete state */}
            {state === "complete" && result && (
              <motion.div
                key="complete"
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -20 }}
              >
                {batchMode && batchJobs.length > 1 ? (
                  <BatchResults
                    jobs={batchJobs}
                    selectedResult={result}
                    onSelectResult={selectBatchResult}
                    onDownload={downloadFormat}
                    onNewConversion={reset}
                  />
                ) : (
                  <ExportOptions
                    key={result.job_id}
                    jobId={result.job_id}
                    formatsAvailable={
                      result.formats_available ||
                      result.result?.formats_available || ["markdown"]
                    }
                    preview={result.result?.markdown_preview}
                    onDownload={downloadFormat}
                    onNewConversion={reset}
                    confidence={result.confidence}
                    imagesCount={
                      result.images_count || result.result?.images_count || 0
                    }
                    tablesCount={
                      result.tables_count || result.result?.tables_count || 0
                    }
                    chunksCount={
                      result.chunks_count || result.result?.chunks_count || 0
                    }
                  />
                )}
              </motion.div>
            )}

            {/* Error state */}
            {state === "error" && (
              <motion.div
                key="error"
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -20 }}
                className="text-center"
              >
                <div
                  className="glass rounded-2xl p-8 max-w-md mx-auto"
                  role="alert"
                >
                  <div className="w-16 h-16 mx-auto mb-4 rounded-full bg-red-500/20 flex items-center justify-center">
                    <svg
                      className="w-8 h-8 text-red-400"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="2"
                      aria-hidden="true"
                    >
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"
                      />
                    </svg>
                  </div>
                  <h2 className="text-xl font-bold text-dark-100 mb-2">
                    {t("conversion.failedTitle")}
                  </h2>
                  <p className="text-dark-400 mb-6">
                    {error || "An unexpected error occurred"}
                  </p>
                  <button
                    onClick={reset}
                    className="px-6 py-3 bg-primary-500 hover:bg-primary-600 text-ink font-semibold rounded-xl transition-colors duration-200"
                  >
                    {t("conversion.failedCta")}
                  </button>
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </main>

      {/* Footer */}
      <footer className="py-4 text-center text-dark-500 text-sm">
        <p>
          {t("app.poweredBy")}{" "}
          <a
            href="https://github.com/docling-project/docling"
            target="_blank"
            rel="noopener noreferrer"
            className="text-primary-400 hover:text-primary-300 transition-colors"
            aria-label={t("app.doclingLinkAria")}
          >
            Docling
          </a>
        </p>
      </footer>

      {/* Panels */}
      <SettingsPanel
        isOpen={settingsOpen}
        onClose={() => setSettingsOpen(false)}
      />
      <HistoryPanel
        isOpen={historyOpen}
        onClose={() => setHistoryOpen(false)}
        onSelectEntry={handleHistorySelect}
        onOpenStats={() => {
          setHistoryOpen(false);
          setStatsOpen(true);
        }}
      />
      <StatsPanel isOpen={statsOpen} onClose={() => setStatsOpen(false)} />
      <DocsPanel isOpen={docsOpen} onClose={() => setDocsOpen(false)} />
      <ShortcutsDialog
        isOpen={shortcutsOpen}
        onClose={() => setShortcutsOpen(false)}
        shortcuts={shortcutDescriptions}
        enabled={shortcutsEnabled}
        onEnabledChange={setShortcutsEnabled}
      />
    </div>
  );
}

// Batch Progress Component
interface BatchProgressProps {
  jobs: Array<{
    job: { filename: string; job_id?: string };
    status: string;
    progress: number;
    error?: string;
  }>;
  progress: number;
  batchProgress: { completed: number; total: number };
  statusMessage: string;
}

function BatchProgress({
  jobs,
  progress,
  batchProgress,
  statusMessage,
}: BatchProgressProps) {
  const { t } = useTranslation();
  const progressValue = Math.min(100, Math.max(0, Math.round(progress)));

  return (
    <div className="glass rounded-2xl p-8 max-w-2xl mx-auto">
      <div className="text-center mb-6">
        <h3 className="text-xl font-bold text-dark-100 mb-2">
          {t("conversion.processingFilesTitle")}
        </h3>
        <p className="text-dark-400" aria-live="polite">
          {statusMessage}
        </p>
      </div>

      {/* Overall progress */}
      <div className="mb-6">
        <div className="flex justify-between text-sm text-dark-400 mb-2">
          <span>{t("conversion.overallProgress")}</span>
          <span>
            {t("conversion.filesCount", {
              completed: batchProgress.completed,
              total: batchProgress.total,
            })}
          </span>
        </div>
        <div
          role="progressbar"
          aria-valuenow={progressValue}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-label={t("conversion.overallProgress")}
          className="h-3 bg-dark-700 rounded-full overflow-hidden"
        >
          <motion.div
            className="h-full bg-gradient-to-r from-primary-500 to-primary-400"
            aria-hidden="true"
            initial={{ width: 0 }}
            animate={{ width: `${progress}%` }}
            transition={{ duration: 0.3 }}
          />
        </div>
      </div>

      {/* Individual file progress */}
      <ScrollableRegion
        aria-label={t("conversion.batchFileProgressList")}
        className="space-y-3 max-h-64 overflow-y-auto"
      >
        {jobs.map((job, index) => (
          <div
            key={index}
            className={`p-3 rounded-lg ${
              job.status === "completed"
                ? "bg-green-500/10"
                : job.status === "failed" || job.status === "rejected"
                  ? "bg-red-500/10"
                  : "bg-dark-800/50"
            }`}
          >
            <div className="flex items-center gap-3">
              <div
                className={`w-6 h-6 rounded-full flex items-center justify-center ${
                  job.status === "completed"
                    ? "bg-green-500"
                    : job.status === "failed" || job.status === "rejected"
                      ? "bg-red-500"
                      : "bg-dark-600"
                }`}
              >
                {job.status === "completed" ? (
                  <svg
                    className="w-4 h-4 text-white"
                    viewBox="0 0 20 20"
                    fill="currentColor"
                  >
                    <path
                      fillRule="evenodd"
                      d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z"
                      clipRule="evenodd"
                    />
                  </svg>
                ) : job.status === "failed" || job.status === "rejected" ? (
                  <svg
                    className="w-4 h-4 text-white"
                    viewBox="0 0 20 20"
                    fill="currentColor"
                  >
                    <path
                      fillRule="evenodd"
                      d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z"
                      clipRule="evenodd"
                    />
                  </svg>
                ) : (
                  <div className="w-3 h-3 border-2 border-primary-500 border-t-transparent rounded-full animate-spin" />
                )}
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-dark-200 truncate">
                  {job.job.filename}
                </p>
                {job.error && (
                  <p className="text-xs text-red-400 truncate">{job.error}</p>
                )}
              </div>
              <span className="text-xs text-dark-500">{job.progress}%</span>
            </div>
            {job.status === "processing" && (
              <div className="mt-2 h-1 bg-dark-700 rounded-full overflow-hidden">
                <motion.div
                  className="h-full bg-primary-500"
                  initial={{ width: 0 }}
                  animate={{ width: `${job.progress}%` }}
                />
              </div>
            )}
          </div>
        ))}
      </ScrollableRegion>
    </div>
  );
}

// Batch Results Component
interface BatchResultsProps {
  jobs: Array<{
    job: { filename: string; job_id?: string };
    status: string;
    result?: ConversionResult;
    error?: string;
  }>;
  selectedResult: ConversionResult;
  onSelectResult: (index: number) => void;
  onDownload: (format: string) => void;
  onNewConversion: () => void;
}

function BatchResults({
  jobs,
  selectedResult,
  onSelectResult,
  onDownload,
  onNewConversion,
}: BatchResultsProps) {
  const { t } = useTranslation();
  const [selectedIndex, setSelectedIndex] = useState(0);

  const handleSelect = (index: number) => {
    setSelectedIndex(index);
    onSelectResult(index);
  };

  const successfulJobs = jobs.filter((j) => j.status === "completed");
  const failedJobs = jobs.filter(
    (j) => j.status === "failed" || j.status === "rejected",
  );

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      className="w-full max-w-5xl mx-auto"
    >
      {/* Summary header */}
      <div className="text-center mb-8">
        <motion.div
          initial={{ scale: 0 }}
          animate={{ scale: 1 }}
          transition={{ type: "spring", stiffness: 200, damping: 15 }}
          className="w-16 h-16 mx-auto mb-4 rounded-full bg-primary-500/20 flex items-center justify-center"
        >
          <svg
            className="w-8 h-8 text-primary-400"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              d="M5 13l4 4L19 7"
            />
          </svg>
        </motion.div>
        <h2 className="text-2xl font-bold text-dark-100 mb-2">
          {t("conversion.batchCompleteTitle")}
        </h2>
        <p className="text-dark-400">
          <span className="text-green-400">
            {t("conversion.batchSucceeded", { count: successfulJobs.length })}
          </span>
          {failedJobs.length > 0 && (
            <>
              {", "}
              <span className="text-red-400">
                {t("conversion.batchFailed", { count: failedJobs.length })}
              </span>
            </>
          )}
        </p>
      </div>

      <div className="grid lg:grid-cols-3 gap-6">
        {/* File list */}
        <div className="glass rounded-2xl p-4">
          <h3 className="text-lg font-semibold text-dark-100 mb-4">
            {t("conversion.convertedFilesTitle")}
          </h3>
          <ScrollableRegion
            aria-label={t("conversion.batchResultsFileList")}
            className="space-y-2 max-h-96 overflow-y-auto"
          >
            {jobs.map((job, index) => (
              <button
                key={index}
                onClick={() =>
                  job.status === "completed" && handleSelect(index)
                }
                disabled={job.status !== "completed"}
                className={`w-full p-3 rounded-lg text-left transition-colors ${
                  job.status === "completed"
                    ? selectedIndex === index
                      ? "bg-primary-500/20 border border-primary-500/50"
                      : "bg-dark-800/50 hover:bg-dark-700/50"
                    : "bg-dark-800/30 opacity-50 cursor-not-allowed"
                }`}
              >
                <div className="flex items-center gap-3">
                  <div
                    className={`w-8 h-8 rounded-lg flex items-center justify-center ${
                      job.status === "completed"
                        ? "bg-green-500/20 text-green-400"
                        : "bg-red-500/20 text-red-400"
                    }`}
                  >
                    {job.status === "completed" ? (
                      <svg
                        className="w-4 h-4"
                        viewBox="0 0 20 20"
                        fill="currentColor"
                      >
                        <path
                          fillRule="evenodd"
                          d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z"
                          clipRule="evenodd"
                        />
                      </svg>
                    ) : (
                      <svg
                        className="w-4 h-4"
                        viewBox="0 0 20 20"
                        fill="currentColor"
                      >
                        <path
                          fillRule="evenodd"
                          d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z"
                          clipRule="evenodd"
                        />
                      </svg>
                    )}
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium text-dark-200 truncate">
                      {job.job.filename}
                    </p>
                    {job.error && (
                      <p className="text-xs text-red-400 truncate">
                        {job.error}
                      </p>
                    )}
                    {job.result?.confidence && (
                      <p className="text-xs text-dark-500">
                        Confidence: {(job.result.confidence * 100).toFixed(1)}%
                      </p>
                    )}
                  </div>
                </div>
              </button>
            ))}
          </ScrollableRegion>
        </div>

        {/* Selected file details */}
        <div className="lg:col-span-2 glass rounded-2xl p-6">
          {selectedResult ? (
            <>
              <h3 className="text-lg font-semibold text-dark-100 mb-4">
                {jobs[selectedIndex]?.job.filename}
              </h3>

              {/* Export formats */}
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 mb-6">
                {(selectedResult.formats_available || []).map((format) => (
                  <button
                    key={format}
                    onClick={() => onDownload(format)}
                    className="p-3 bg-dark-800/50 hover:bg-dark-700/50 rounded-lg text-sm font-medium text-dark-200 transition-colors flex items-center gap-2"
                  >
                    <svg
                      className="w-4 h-4 text-dark-400"
                      viewBox="0 0 20 20"
                      fill="currentColor"
                    >
                      <path
                        fillRule="evenodd"
                        d="M3 17a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm3.293-7.707a1 1 0 011.414 0L9 10.586V3a1 1 0 112 0v7.586l1.293-1.293a1 1 0 111.414 1.414l-3 3a1 1 0 01-1.414 0l-3-3a1 1 0 010-1.414z"
                        clipRule="evenodd"
                      />
                    </svg>
                    {format.toUpperCase()}
                  </button>
                ))}
              </div>

              {/* Preview */}
              {selectedResult.result?.markdown_preview && (
                <ScrollableRegion
                  aria-label={t("conversion.batchResultsPreview")}
                  className="bg-dark-950 rounded-xl p-4 max-h-64 overflow-y-auto"
                >
                  <pre className="text-sm text-dark-300 font-mono whitespace-pre-wrap break-words">
                    {selectedResult.result.markdown_preview.slice(0, 1000)}
                    {selectedResult.result.markdown_preview.length > 1000 &&
                      "..."}
                  </pre>
                </ScrollableRegion>
              )}
            </>
          ) : (
            <div className="text-center py-12 text-dark-500">
              Select a file to view details
            </div>
          )}
        </div>
      </div>

      {/* Actions */}
      <div className="mt-6 flex justify-center">
        <button
          onClick={onNewConversion}
          className="px-6 py-3 bg-dark-800 hover:bg-dark-700 text-dark-200 font-medium rounded-xl transition-colors"
        >
          Convert More Documents
        </button>
      </div>
    </motion.div>
  );
}
