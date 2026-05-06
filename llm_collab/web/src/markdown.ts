import { marked } from "marked";
import katex from "katex";
import "katex/dist/katex.min.css";

/**
 * Render markdown + LaTeX text to HTML.
 * Supports: $...$ (inline math), $$...$$ (block math),
 *           \(...\) (inline math), \[...\] (block math)
 */
export function renderMarkdown(text: string): string {
  // ── Phase 1: Extract LaTeX formulas and replace with placeholders ──
  const latexCache: string[] = [];

  // Block math: $$...$$ and \[...\]
  let processed = text.replace(
    /(\$\$|\\\[)([\s\S]*?)(\$\$|\\\])/g,
    (_full: string, _open: string, formula: string, _close: string) => {
      try {
        const html = katex.renderToString(formula.trim(), {
          displayMode: true,
          throwOnError: false,
        });
        latexCache.push(html);
        return `\x00LATEX${latexCache.length - 1}\x00`;
      } catch {
        return _full;
      }
    },
  );

  // Inline math: $...$ (but not $$) and \(...\)
  processed = processed.replace(
    /(\\\(|\$)(.+?)(\\\)|\$)/g,
    (_full: string, _open: string, formula: string, _close: string) => {
      try {
        const html = katex.renderToString(formula.trim(), {
          displayMode: false,
          throwOnError: false,
        });
        latexCache.push(html);
        return `\x00LATEX${latexCache.length - 1}\x00`;
      } catch {
        return _full;
      }
    },
  );

  // ── Phase 2: Render markdown to HTML ──
  let html = marked.parse(processed, {
    breaks: true,
    gfm: true,
  }) as string;

  // ── Phase 3: Restore LaTeX HTML ──
  html = html.replace(/\x00LATEX(\d+)\x00/g, (_full, idx) => {
    const i = parseInt(idx, 10);
    return latexCache[i] ?? "";
  });

  return html;
}
