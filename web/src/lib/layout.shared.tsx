import type { BaseLayoutProps } from 'fumadocs-ui/layouts/shared';
import { MoskitoLogo } from '@/components/logo';
import { appName, docsRoute, githubUrl } from './shared';

export function baseOptions(): BaseLayoutProps {
  return {
    nav: {
      title: (
        <>
          <MoskitoLogo />
          <span className="text-base font-semibold tracking-tight">{appName}</span>
        </>
      ),
    },
    links: [
      { text: 'Docs', url: docsRoute, active: 'url' },
      { text: 'Benchmarks', url: `${docsRoute}/benchmarks`, active: 'url' },
      { text: 'llms.txt', url: '/llms.txt', external: true, active: 'none' },
    ],
    githubUrl,
  };
}
