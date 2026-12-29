import { createMiddleware, createCsrfMiddleware, createStart } from '@tanstack/react-start';
import { isMarkdownPreferred } from 'fumadocs-core/negotiation';
import { docsRoute, githubUrl } from '@/lib/shared';

const gitRedirectMiddleware = createMiddleware().server(async ({ next, request }) => {
  const url = new URL(request.url);
  if (url.hostname === 'git.moskito.dev') {
    const path = url.pathname === '/' ? '' : url.pathname;
    return Response.redirect(`${githubUrl}${path}${url.search}`, 302);
  }
  return next();
});

const csrfMiddleware = createCsrfMiddleware({
  filter: (ctx) => ctx.handlerType === 'serverFn',
});

/**
 * `/` and `/docs/*` have two representations. `Accept: text/markdown` gets Markdown, without a
 * redirect that a plain `curl` would not follow. Everyone else gets the prerendered HTML.
 * `run_worker_first` in `wrangler.jsonc` sends these paths here before the static files.
 */
const llmMiddleware = createMiddleware().server(async ({ next, request }) => {
  const { pathname } = new URL(request.url);
  const isPage = pathname === '/' || pathname === docsRoute || pathname.startsWith(`${docsRoute}/`);
  if (!isPage || !['GET', 'HEAD'].includes(request.method)) return next();

  const negotiable = !/\.(md|txt)\/?$/.test(pathname);
  if (negotiable && isMarkdownPreferred(request)) {
    const { serveMarkdown } = await import('@/lib/markdown');
    const markdown = await serveMarkdown(pathname === '/' ? '/' : `${pathname.replace(/\/+$/, '')}.md`);
    markdown.headers.set('Vary', 'Accept');
    return markdown;
  }

  // nothing is prerendered in development, or while prerendering
  const { env } = await import('cloudflare:workers');
  const asset = await env.ASSETS.fetch(request);
  if (asset.status === 404) return next();

  const response = new Response(asset.body, asset);
  if (negotiable) response.headers.set('Vary', 'Accept');
  return response;
});

export const startInstance = createStart(() => {
  return {
    requestMiddleware: [gitRedirectMiddleware, csrfMiddleware, llmMiddleware],
  };
});
