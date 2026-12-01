import { describe, it, expect } from 'vitest';
import { renderMarkdown } from '../../utils/renderMarkdown';

describe('renderMarkdown', () => {
  it('renders ordinary markdown', () => {
    const html = renderMarkdown('# Title\n\nSome **bold** text and a [link](https://example.com).');
    expect(html).toContain('<h1>Title</h1>');
    expect(html).toContain('<strong>bold</strong>');
    expect(html).toContain('href="https://example.com"');
  });

  it('renders GFM tables', () => {
    const html = renderMarkdown('| a | b |\n|---|---|\n| 1 | 2 |');
    expect(html).toContain('<table>');
    expect(html).toContain('<td>1</td>');
  });

  it('removes javascript: links', () => {
    const html = renderMarkdown('[click](javascript:alert(document.domain))');
    expect(html).not.toMatch(/javascript:/i);
    expect(html).toContain('click');
  });

  it('removes script tags and event handlers', () => {
    const html = renderMarkdown('Hello <img src=x onerror=alert(1)> <script>alert(2)</script> world');
    expect(html).not.toMatch(/onerror/i);
    expect(html).not.toMatch(/<script/i);
  });

  it('removes iframes and inline SVG scripts', () => {
    const html = renderMarkdown('<iframe src="https://evil.example"></iframe><svg><script>alert(1)</script></svg>');
    expect(html).not.toMatch(/<iframe/i);
    expect(html).not.toMatch(/<script/i);
  });
});
