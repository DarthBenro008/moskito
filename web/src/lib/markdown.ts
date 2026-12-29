import type { Folder, Node } from 'fumadocs-core/page-tree';
import { docsLlms, source } from './source';
import { absoluteUrl, appName, githubUrl, tagline } from './shared';

/** The Markdown version of the landing page: what Moskito is, how to start, and every docs page. */
function llmsIndex() {
  const sections = new Map<string, string[]>();
  let current = 'Docs';
  const add = (section: string, node: Node) => {
    if (node.type === 'separator') return;
    if (node.type === 'folder') {
      for (const child of [node.index, ...node.children]) if (child) add(section, child);
      return;
    }
    const page = source.getNodePage(node);
    if (!page) return;
    const about = page.data.description ? `: ${page.data.description}` : '';
    const lines = sections.get(section) ?? [];
    lines.push(`- [${page.data.title}](${absoluteUrl(page.url)}.md)${about}`);
    sections.set(section, lines);
  };
  for (const node of source.getPageTree().children) {
    if (node.type === 'separator') current = nameOf(node) ?? 'Docs';
    else add(node.type === 'folder' ? (nameOf(node) ?? current) : current, node);
  }

  return `# ${appName}

> ${tagline} Name a few fields and you get a typed API with a database, migrations and tests, in one native binary.

- Status: alpha, for Blood 0.0.25. Do not use it for data you cannot lose. MIT license.
- Server: \`moskito.serve(8080, .{})?\` runs handlers on 16 workers. Pass \`.{ workers: 0 }\` only when handlers never block.
- Engine: a native HTTP server for Linux and macOS (it has not run on Windows yet). No TLS, so put a proxy in front.
- Data: SQLite by default, or PostgreSQL. A server refuses to start while migrations are pending.
- Every CLI command except \`dev\` takes \`--json\`, with stable codes and exit statuses.

## Quick install

Needs [Blood](https://github.com/anomalyco/blood#get-started) and clang.

\`\`\`sh
curl -fsSL https://raw.githubusercontent.com/DarthBenro008/moskito/main/install.sh | sh
moskito new my-app && cd my-app
moskito generate resource posts title:string body:text published:bool
moskito check && moskito test
moskito dev                # in another terminal: moskito call GET /posts
\`\`\`

${Array.from(sections, ([name, lines]) => `## ${name}\n\n${lines.join('\n')}`).join('\n\n')}

## More

- [Full documentation in one file](${absoluteUrl('/llms-full.txt')}): Every page below one another, as Markdown
- [Source code](${githubUrl}): MIT license, with examples and evals

Any docs page is Markdown at its URL plus \`.md\` or \`.txt\`, or with the header \`Accept: text/markdown\`.
`;
}

const nameOf = (node: Folder | Extract<Node, { type: 'separator' }>) =>
  typeof node.name === 'string' && node.name ? node.name : undefined;

/** Answers `/llms.txt`, `/llms-full.txt`, and the `.md` and `.txt` file of every page. */
export async function serveMarkdown(pathname: string): Promise<Response> {
  const path = pathname.replace(/\/+$/, '') || '/';
  const headers = {
    'Content-Type': `${path.endsWith('.txt') ? 'text/plain' : 'text/markdown'}; charset=utf-8`,
  };
  if (['/', '/index.md', '/llms.txt'].includes(path)) return new Response(llmsIndex(), { headers });

  const found =
    (await docsLlms.serve(path)) ?? (await docsLlms.serve(path.replace(/\.txt$/, '').replace(/(\.md)?$/, '.md')));
  if (found) return new Response(await found.text(), { headers });
  return new Response(`# Not found\n\nEvery page is listed in ${absoluteUrl('/llms.txt')}\n`, { status: 404, headers });
}
