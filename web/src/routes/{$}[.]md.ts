import { createFileRoute } from '@tanstack/react-router';
import { serveMarkdown } from '@/lib/markdown';

export const Route = createFileRoute('/{$}.md')({
  server: {
    handlers: {
      GET: ({ request }) => serveMarkdown(new URL(request.url).pathname),
    },
  },
});
