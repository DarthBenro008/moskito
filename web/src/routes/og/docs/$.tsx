import { createFileRoute } from '@tanstack/react-router';
import { ImageResponse } from 'takumi-js/response';
import { OgCard } from '@/lib/og';
import { source } from '@/lib/source';

export const Route = createFileRoute('/og/docs/$')({
  server: {
    handlers: {
      GET: ({ params }) => {
        const slugs = (params._splat?.split('/') ?? []).filter((v) => v.length > 0).slice(0, -1);
        const page = source.getPage(slugs);
        if (!page) return new Response(undefined, { status: 404 });

        return new ImageResponse(<OgCard title={page.data.title} description={page.data.description} />, {
          width: 1200,
          height: 630,
          format: 'webp',
          headers: { 'Cache-Control': 'public, max-age=3600, s-maxage=86400' },
        });
      },
    },
  },
});
