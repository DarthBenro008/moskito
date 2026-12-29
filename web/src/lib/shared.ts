import { createGetUrl } from 'fumadocs-core/source';
import type { ComponentProps } from 'react';

export const appName = 'Moskito';
export const tagline = 'The backend framework for Blood. Small, fast, and able to explain itself.';
export const siteDescription =
  'Moskito is an open source backend framework for the Blood language. One codebase becomes a small native binary or a Cloudflare Worker, with typed routes, migrations and a CLI that lets people and coding agents verify every change.';
export const siteUrl = (import.meta.env.VITE_SITE_URL || 'https://moskito.benro.dev').replace(/\/+$/, '');

export const docsRoute = '/docs';
export const docsImageRoute = '/og/docs';

export const gitConfig = {
  user: 'DarthBenro008',
  repo: 'moskito',
  branch: 'main',
};
export const githubUrl = `https://github.com/${gitConfig.user}/${gitConfig.repo}`;

export const absoluteUrl = (path: string) => `${siteUrl}${path === '/' ? '' : path}`;

const getImageUrl = createGetUrl(docsImageRoute);

export function getPageImageUrl(page: { slugs: string[]; locale?: string }) {
  const segments = [...page.slugs, 'image.webp'];

  return { segments, url: getImageUrl(segments, page.locale) };
}

/** Title, description, Open Graph and Twitter tags of one page. `image` is a path on this site. */
export function seoMeta(page: {
  title: string;
  description: string;
  path: string;
  image?: string;
  type?: 'website' | 'article';
}) {
  const image = absoluteUrl(page.image ?? '/social.png');
  return [
    { title: page.title },
    { name: 'description', content: page.description },
    { property: 'og:site_name', content: appName },
    { property: 'og:type', content: page.type ?? 'website' },
    { property: 'og:title', content: page.title },
    { property: 'og:description', content: page.description },
    { property: 'og:url', content: absoluteUrl(page.path) },
    { property: 'og:image', content: image },
    { property: 'og:image:width', content: '1200' },
    { property: 'og:image:height', content: '630' },
    { property: 'og:image:alt', content: page.title },
    { name: 'twitter:card', content: 'summary_large_image' },
    { name: 'twitter:title', content: page.title },
    { name: 'twitter:description', content: page.description },
    { name: 'twitter:image', content: image },
  ];
}

/** A JSON-LD script for `head().meta`. TanStack Router renders and escapes it, but its types do not know it. */
export const jsonLd = (data: { '@type': string; [key: string]: unknown }) =>
  ({ 'script:ld+json': { '@context': 'https://schema.org', ...data } }) as ComponentProps<'meta'>;
