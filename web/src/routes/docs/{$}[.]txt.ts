import { createFileRoute } from '@tanstack/react-router';
import { serveMarkdown } from '@/lib/markdown';

export const Route = createFileRoute('/docs/{$}.txt')({
  server: {
    handlers: {
      GET: ({ request }) => serveMarkdown(new URL(request.url).pathname),
    },
  },
});
