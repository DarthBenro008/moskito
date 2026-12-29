import { llms, loader } from 'fumadocs-core/source';
import { defineDocs } from 'fumadocs-mdx/macro';
import { absoluteUrl, docsRoute } from './shared';

const docs = defineDocs({
  dir: 'content/docs',
});

export const docsClient = docs.client();

export const source = loader(docs.toFumadocsSource(), {
  baseUrl: docsRoute,
});

/** Drops what only the site reads: the ids of headings and the wrappers of steps. */
const plain = (markdown: string) =>
  markdown
    .replace(/^(#{1,6} .*?) \[#[^\]\s]+\]$/gm, '$1')
    .replace(/^[ \t]*<\/?Steps?>[ \t]*\n/gm, '')
    .trim();

export const docsLlms = llms(source, {
  renderPage: async (page) =>
    [
      `# ${page.data.title}`,
      page.data.description && `> ${page.data.description}`,
      `Source: ${absoluteUrl(page.url)}`,
      plain(await page.data.getText('processed')),
    ]
      .filter(Boolean)
      .join('\n\n') + '\n',
});
