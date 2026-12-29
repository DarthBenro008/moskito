import { createFileRoute } from '@tanstack/react-router';
import { absoluteUrl, docsRoute } from '@/lib/shared';
import { source } from '@/lib/source';

const escapeXml = (text: string) => text.replace(/&/g, '&amp;').replace(/</g, '&lt;');

export const Route = createFileRoute('/sitemap.xml')({
  server: {
    handlers: {
      GET: () => {
        const paths = ['/', ...source.getPages().map((page) => page.url)];
        const urls = paths.map((path) => {
          const priority = path === '/' ? '1.0' : path === docsRoute ? '0.9' : '0.7';
          return `  <url><loc>${escapeXml(absoluteUrl(path))}</loc><changefreq>weekly</changefreq><priority>${priority}</priority></url>`;
        });
        return new Response(
          `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls.join('\n')}\n</urlset>\n`,
          { headers: { 'Content-Type': 'application/xml; charset=utf-8' } },
        );
      },
    },
  },
});
