import { createFileRoute } from '@tanstack/react-router';
import { absoluteUrl } from '@/lib/shared';

const bots = ['*', 'Googlebot', 'Bingbot', 'GPTBot', 'OAI-SearchBot', 'ClaudeBot', 'Anthropic-AI', 'PerplexityBot'];

export const Route = createFileRoute('/robots.txt')({
  server: {
    handlers: {
      GET: () =>
        new Response(
          `# Markdown for language models: ${absoluteUrl('/llms.txt')}
# All documentation in one file: ${absoluteUrl('/llms-full.txt')}

${bots.map((bot) => `User-agent: ${bot}`).join('\n')}
Allow: /
Disallow: /api/

Sitemap: ${absoluteUrl('/sitemap.xml')}
`,
          { headers: { 'Content-Type': 'text/plain; charset=utf-8' } },
        ),
    },
  },
});
