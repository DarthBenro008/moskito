import { createFileRoute } from '@tanstack/react-router';
import { HomeLayout } from 'fumadocs-ui/layouts/home';
import { Ask } from '@/components/landing/ask';
import { Hero } from '@/components/landing/hero';
import { Race } from '@/components/landing/race';
import { Agents, Batteries, Footer, Start, Targets } from '@/components/landing/sections';
import { baseOptions } from '@/lib/layout.shared';
import { absoluteUrl, appName, docsRoute, githubUrl, jsonLd, seoMeta, siteDescription } from '@/lib/shared';

const home = absoluteUrl('/');

export const Route = createFileRoute('/')({
  component: Home,
  head: () => ({
    meta: [
      ...seoMeta({
        title: 'Moskito: the fast backend framework for Blood',
        description: siteDescription,
        path: '/',
      }),
      {
        name: 'keywords',
        content:
          'Moskito, Blood language, backend framework, web framework, typed API, HTTP server, Cloudflare Workers, Durable Objects, SQLite, PostgreSQL, migrations, coding agents, llms.txt',
      },
      jsonLd({
        '@type': 'SoftwareApplication',
        name: appName,
        description: siteDescription,
        url: home,
        image: absoluteUrl('/social.png'),
        applicationCategory: 'DeveloperApplication',
        operatingSystem: 'Linux, macOS',
        license: `${githubUrl}/blob/main/LICENSE`,
        sameAs: [githubUrl],
        softwareHelp: absoluteUrl(docsRoute),
        offers: { '@type': 'Offer', price: '0', priceCurrency: 'USD' },
      }),
      jsonLd({
        '@type': 'WebSite',
        name: appName,
        url: home,
        description: siteDescription,
        inLanguage: 'en',
      }),
    ],
    links: [{ rel: 'canonical', href: home }],
  }),
});

function Home() {
  return (
    <HomeLayout {...baseOptions()}>
      <Hero />
      <Race />
      <Ask />
      <Agents />
      <Targets />
      <Batteries />
      <Start />
      <Footer />
    </HomeLayout>
  );
}
