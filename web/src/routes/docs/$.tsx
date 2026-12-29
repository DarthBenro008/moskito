import { createFileRoute, notFound } from '@tanstack/react-router';
import { createServerFn } from '@tanstack/react-start';
import { docsClient, source } from '@/lib/source';
import {
  DocsBody,
  DocsDescription,
  DocsPage,
  DocsTitle,
  MarkdownCopyButton,
  ViewOptionsPopover,
} from 'fumadocs-ui/layouts/docs/page';
import { buttonVariants } from 'fumadocs-ui/components/ui/button';
import {
  absoluteUrl,
  appName,
  docsRoute,
  getPageImageUrl,
  gitConfig,
  githubUrl,
  jsonLd,
  seoMeta,
  siteDescription,
} from '@/lib/shared';
import { Suspense, use } from 'react';
import { useMDXComponents } from '@/components/mdx';

export const Route = createFileRoute('/docs/$')({
  component: Page,
  loader: async ({ params }) => {
    const slugs = params._splat?.split('/') ?? [];
    const data = await serverLoader({ data: slugs });
    await docsClient.getPage(data.path)?.preload();
    return data;
  },
  head: ({ loaderData: page }) => {
    if (!page) return {};
    const description = page.description ?? siteDescription;
    const url = absoluteUrl(page.url);
    return {
      meta: [
        ...seoMeta({
          title: `${page.title} | ${appName}`,
          description,
          path: page.url,
          image: page.imageUrl,
          type: 'article',
        }),
        jsonLd({
          '@type': 'TechArticle',
          headline: page.title,
          description,
          url,
          mainEntityOfPage: url,
          image: absoluteUrl(page.imageUrl),
          inLanguage: 'en',
          isPartOf: { '@type': 'WebSite', name: appName, url: absoluteUrl('/') },
          about: { '@type': 'SoftwareApplication', name: appName, applicationCategory: 'DeveloperApplication' },
        }),
        jsonLd({
          '@type': 'BreadcrumbList',
          itemListElement: page.breadcrumbs.map((item, i) => ({
            '@type': 'ListItem',
            position: i + 1,
            name: item.name,
            item: absoluteUrl(item.url),
          })),
        }),
      ],
      links: [
        { rel: 'canonical', href: url },
        { rel: 'alternate', type: 'text/markdown', href: page.markdownUrl, title: `${page.title} as Markdown` },
      ],
    };
  },
});

const serverLoader = createServerFn({
  method: 'GET',
})
  .validator((slugs: string[]) => slugs)
  .handler(async ({ data: slugs }) => {
    const page = source.getPage(slugs);
    if (!page) throw notFound();

    // folders without a page of their own have nothing to link to
    const parents = slugs
      .slice(0, -1)
      .map((_, i) => source.getPage(slugs.slice(0, i + 1)))
      .filter((parent) => parent !== undefined);

    return {
      path: page.path,
      url: page.url,
      breadcrumbs: [
        { name: appName, url: '/' },
        { name: 'Docs', url: docsRoute },
        ...[...parents, page].filter((p) => p.url !== docsRoute).map((p) => ({ name: p.data.title, url: p.url })),
      ],
      title: page.data.title,
      description: page.data.description,
      markdownUrl: `${page.url}.md`,
      imageUrl: getPageImageUrl(page).url,
    };
  });

function Content({
  path,
  title,
  description,
  markdownUrl,
}: {
  path: string;
  title: string;
  description?: string;
  markdownUrl: string;
}) {
  const page = docsClient.getPage(path);
  if (!page) throw new Error(`unknown page: ${path}`);

  const { toc } = use(page.load());
  const MDX = page.body;

  return (
    <DocsPage toc={toc}>
      <DocsTitle>{title}</DocsTitle>
      <DocsDescription>{description}</DocsDescription>
      <div className="flex flex-row flex-wrap gap-2 items-center border-b -mt-4 pb-6">
        <MarkdownCopyButton markdownUrl={markdownUrl} />
        <ViewOptionsPopover
          markdownUrl={markdownUrl}
          githubUrl={`${githubUrl}/blob/${gitConfig.branch}/web/content/docs/${encodeURI(path)}`}
        />
        <a href={markdownUrl} className={buttonVariants({ color: 'secondary', size: 'sm' })}>
          Raw .md
        </a>
      </div>
      <DocsBody>
        <MDX components={useMDXComponents()} />
      </DocsBody>
    </DocsPage>
  );
}

function Page() {
  const data = Route.useLoaderData();

  return (
    <Suspense>
      <Content {...data} />
    </Suspense>
  );
}
