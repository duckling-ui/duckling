import DOMPurify from "dompurify";
import { marked } from "marked";

// Configure marked for GFM (GitHub Flavored Markdown) with tables
marked.setOptions({
  gfm: true,
  breaks: true,
});

const escapeHtml = (text: string): string =>
  text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");

/**
 * Render markdown to HTML that is safe to inject into the page.
 *
 * Converted documents are untrusted input: a PDF or web page can carry
 * `javascript:` links or raw HTML that survives conversion. The output of
 * `marked` is therefore always passed through DOMPurify before use.
 */
export const renderMarkdown = (md: string): string => {
  try {
    const html = marked.parse(md, { async: false });
    return DOMPurify.sanitize(html, { USE_PROFILES: { html: true } });
  } catch (error) {
    console.error("Error parsing markdown:", error);
    return `<pre>${escapeHtml(md)}</pre>`;
  }
};
