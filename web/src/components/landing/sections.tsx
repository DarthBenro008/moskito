import { Link } from '@tanstack/react-router';
import { MoskitoLogo, Mosquito } from '@/components/logo';
import { cn } from '@/lib/cn';
import { absoluteUrl, githubUrl, tagline } from '@/lib/shared';
import { agentPrompt, evals } from './data';
import { InstallDock } from './hero';
import { CopyButton, Strokes } from './ui';

const h2 = 'mk-display text-[12vw] lg:text-[min(7.4vw,7rem)]';
const lead = 'max-w-[46ch] text-pretty text-lg leading-snug text-fd-muted-foreground';

const files = [
  { show: '/llms.txt', href: '/llms.txt', copy: absoluteUrl('/llms.txt'), about: 'The short version, and an index' },
  {
    show: '/llms-full.txt',
    href: '/llms-full.txt',
    copy: absoluteUrl('/llms-full.txt'),
    about: 'Every page in one file',
  },
  {
    show: '/docs/quickstart.md',
    href: '/docs/quickstart.md',
    copy: absoluteUrl('/docs/quickstart.md'),
    about: 'Any page, plus .md',
  },
  {
    show: 'Accept: text/markdown',
    copy: `curl -H "Accept: text/markdown" ${absoluteUrl('/docs')}`,
    about: 'Any docs URL, asked nicely',
  },
];

/** A stroke for every thousand tokens. */
function Tokens({
  plain,
  moskito,
  columns,
  className,
}: {
  plain: number;
  moskito: number;
  columns: number;
  className: string;
}) {
  const rows = Math.ceil(plain / columns);
  return (
    <svg viewBox={`0 0 ${columns * 7} ${rows * 14 - 3}`} className={`mk-strokes ${className}`} aria-hidden="true">
      <Strokes from={moskito} to={plain} columns={columns} width={1.5} stroke="currentColor" opacity=".34" />
      <Strokes to={moskito} columns={columns} width={3.4} stroke="#ea580c" />
    </svg>
  );
}

export function Agents() {
  return (
    <section className="border-t py-20 lg:py-32">
      <div className="mk-page">
        <h2 className="mk-display text-[12vw] lg:text-[min(7.1vw,6.7rem)]">Your agent reads less.</h2>
        <div className="mt-6 lg:ml-[17.5rem]">
          <p className={lead}>
            Same task, same model, same hidden tests. One stroke is a thousand tokens.{' '}
            <span className="font-semibold text-brand-text">Orange</span> is what Moskito used. The rest is what plain
            Blood used on top.
          </p>
        </div>

        <div className="mt-14 space-y-12 lg:mt-20">
          {evals.map((row) => (
            <div key={row.task} className="grid gap-x-10 gap-y-4 lg:grid-cols-[15rem_1fr]">
              <div>
                <p className="text-6xl font-extrabold leading-none tracking-tighter font-stretch-expanded">
                  {row.saved}
                </p>
                <p className="mt-2 font-semibold">fewer tokens to {row.task[0].toLowerCase() + row.task.slice(1)}</p>
                <p className="text-sm tabular-nums text-fd-muted-foreground">
                  {row.now} instead of {row.was}
                </p>
              </div>
              <div>
                <Tokens plain={row.plain} moskito={row.moskito} columns={150} className="max-lg:hidden" />
                <Tokens plain={row.plain} moskito={row.moskito} columns={75} className="lg:hidden" />
              </div>
            </div>
          ))}
        </div>

        <p className="mt-10 max-w-[80ch] text-pretty text-sm leading-relaxed text-fd-muted-foreground lg:ml-[17.5rem]">
          Claude Haiku 5.5, median of five runs each, all 50 runs passed. Fixing bugs and reviewing patches showed no
          clear difference, so there is no picture of that.{' '}
          <a href={`${githubUrl}/blob/main/evals/README.md`} className="mk-link font-semibold text-fd-foreground">
            Method and raw results
          </a>
        </p>

        <div className="mt-20 grid gap-x-10 gap-y-6 lg:mt-28 lg:grid-cols-[15rem_1fr]">
          <h3 className="text-balance text-2xl font-bold leading-tight tracking-tight">
            This site speaks Markdown, too.
          </h3>
          <ul className="border-b">
            {files.map((file) => (
              <li key={file.show} className="flex items-center gap-4 border-t py-3">
                <div className="min-w-0 flex-1 items-baseline gap-6 sm:grid sm:grid-cols-[minmax(0,1.2fr)_1fr]">
                  {file.href ? (
                    <a
                      href={file.href}
                      className="block truncate font-mono text-base font-medium hover:text-brand-text lg:text-xl"
                    >
                      {file.show}
                    </a>
                  ) : (
                    <code className="block truncate font-mono text-base font-medium lg:text-xl">{file.show}</code>
                  )}
                  <p className="text-sm text-fd-muted-foreground">{file.about}</p>
                </div>
                <CopyButton
                  text={file.copy}
                  label={file.href ? 'Copy URL' : 'Copy curl'}
                  className="py-2 text-sm hover:text-brand-text"
                />
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  );
}

const targets = [
  {
    id: 'metal',
    name: 'Metal',
    line: 'One native binary.',
    about:
      'Copy it to a machine and run it. SQLite or PostgreSQL, streaming, background jobs, clean shutdown. Put a proxy in front for TLS.',
    command: 'moskito dev',
    to: 'guides/http-engine',
    link: 'How the native engine works',
  },
  {
    id: 'edge',
    name: 'Edge',
    line: '147 KB on Cloudflare Workers.',
    about:
      'The same services as WebAssembly, with their data in Durable Object SQLite. A whole CRUD app is 353 KB, or 147 KB gzipped.',
    command: 'moskito generate cloudflare',
    to: 'guides/cloudflare-workers',
    link: 'How to run on Workers',
  },
] as const;

export function Targets() {
  return (
    <section className="mk-flip">
      <div className="mk-page pb-10 pt-20 lg:pb-14 lg:pt-32">
        <div className="grid gap-x-16 gap-y-5 lg:grid-cols-[auto_1fr] lg:items-end">
          <h2 className={`${h2} lg:whitespace-nowrap`}>Write it once.</h2>
          <p className={lead}>
            Routes, types, SQL and migrations stay the same. Where they run is a decision you can make on the last day.
          </p>
        </div>
      </div>
      <div className="border-t border-fd-border lg:grid lg:h-[30rem] lg:grid-cols-2">
        {targets.map((target) => (
          <div
            key={target.id}
            className={cn(
              'flex min-w-0 flex-col justify-between gap-10 px-4 py-8 lg:py-10',
              // the first starts where the page does
              target.id === 'edge'
                ? 'mk-track lg:px-10'
                : 'lg:pl-[max(1rem,calc((100vw-var(--fd-layout-width))/2+1rem))] lg:pr-10',
            )}
          >
            <p
              className="mk-display text-[26vw] leading-[0.8] tracking-[-0.06em] lg:text-[min(11.5vw,11.5rem)]"
              aria-hidden="true"
            >
              {target.name}
            </p>
            <div className="lg:w-[30rem] lg:max-w-full">
              <h3 className="text-2xl font-extrabold tracking-tight">
                <span className="sr-only">{target.name}: </span>
                {target.line}
              </h3>
              <p className="mt-2 text-pretty leading-snug">{target.about}</p>
              <div className="mt-5 flex flex-wrap items-baseline gap-x-8 gap-y-3">
                <code className="font-mono text-sm font-semibold">$ {target.command}</code>
                <Link
                  to="/docs/$"
                  params={{ _splat: target.to }}
                  className="font-semibold underline decoration-2 underline-offset-4"
                >
                  {target.link}
                </Link>
              </div>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}

const parts = [
  {
    name: 'Migrations',
    about:
      'See the SQL, what it does and how risky it is, before it runs. Anything destructive waits for your approval.',
    pack: 'moskito.db',
    to: 'guides/database-and-migrations',
  },
  {
    name: 'Login',
    about: 'Add the guard and every route needs a login until you mark it public. Forgetting is the safe option.',
    pack: 'moskito.web',
    to: 'guides/web-and-auth',
  },
  {
    name: 'Logs and headers',
    about: 'Request IDs, JSON logs, CORS and security headers, in one layer.',
    pack: 'moskito.web',
    to: 'guides/web-and-auth',
  },
  {
    name: 'Background jobs',
    about:
      'Typed jobs on bounded queues that drain on shutdown. They live in memory, so keep the crown jewels in your database.',
    pack: 'moskito.work',
    to: 'guides/background-work',
  },
  {
    name: 'Streaming',
    about: 'Large bodies and server-sent events, straight from the engine.',
    pack: 'moskito',
    to: 'guides/http-engine',
  },
  {
    name: 'Typed routes',
    about: 'Bad JSON gets a 422 and a bad path a 400 before your code runs. OpenAPI falls out of the types.',
    pack: 'moskito',
    to: 'guides/routes-and-contracts',
  },
] as const;

export function Batteries() {
  return (
    <section className="py-20 lg:py-32">
      <div className="mk-page grid gap-x-16 gap-y-12 lg:grid-cols-[5fr_6fr]">
        <div className="self-start lg:sticky lg:top-24">
          <h2 className="mk-display text-[12vw] lg:text-[min(6.2vw,5.6rem)]">Batteries, not baggage.</h2>
          <p className={`${lead} mt-6`}>
            It is all here, in separate packages. What you do not import is not in your binary.
          </p>
        </div>
        <ul className="border-b">
          {parts.map((part) => (
            <li key={part.name} className="border-t">
              <Link
                to="/docs/$"
                params={{ _splat: part.to }}
                className="group block py-6 transition-[padding,color,background-color] duration-200 hover:bg-brand hover:px-5 hover:text-ink motion-reduce:transition-none"
              >
                <span className="flex flex-wrap items-baseline justify-between gap-x-6">
                  <span className="text-3xl font-extrabold tracking-tighter font-stretch-expanded lg:text-4xl">
                    {part.name}
                  </span>
                  <span className="font-mono text-[13px] font-medium text-brand-text group-hover:text-ink">
                    {part.pack}
                  </span>
                </span>
                <span className="mt-2 block max-w-[56ch] text-pretty leading-snug text-fd-muted-foreground group-hover:text-ink">
                  {part.about}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

export function Start() {
  return (
    <section className="overflow-hidden">
      <div className="mk-page grid gap-x-16 gap-y-10 lg:grid-cols-[1.1fr_1fr] lg:items-end">
        <div className="lg:pb-16">
          <h2 className={h2}>Let it bite.</h2>
          <p className={`${lead} mt-6`}>
            Paste this into your coding agent. It installs Moskito, checks the machine and asks you what to build.
          </p>
          <pre
            tabIndex={0}
            aria-label="Prompt for your coding agent"
            className="mt-8 max-h-80 overflow-y-auto whitespace-pre-wrap border-t pt-5 font-mono text-[12px] leading-[1.75] text-fd-muted-foreground [overflow-wrap:anywhere] lg:max-h-none"
          >
            {agentPrompt}
          </pre>
          <CopyButton
            text={agentPrompt}
            label="Copy the prompt"
            className="mt-6 bg-brand px-6 py-4 text-ink hover:bg-brand-hover"
          />
        </div>
        <div>
          <p className="max-w-[40ch] text-pretty leading-relaxed text-fd-muted-foreground max-lg:mb-10 lg:mb-16">
            <strong className="text-fd-foreground">It is an alpha.</strong> The API will change, and Blood itself is
            young. Build experiments with it, and do not feed it data you cannot lose. MIT licensed, so the source is
            yours to{' '}
            <a href={githubUrl} className="mk-link font-semibold text-fd-foreground">
              read on GitHub
            </a>
            .
          </p>
          {/* it stands on the dock */}
          <Mosquito className="-mb-px ml-auto w-[min(100%,560px)]" />
        </div>
      </div>
      <InstallDock />
    </section>
  );
}

export function Footer() {
  const link = 'transition-colors hover:text-fd-foreground';
  return (
    <footer className="mk-page flex flex-wrap items-center justify-between gap-x-10 gap-y-5 py-8 text-sm text-fd-muted-foreground">
      <p className="flex items-center gap-3">
        <MoskitoLogo />
        {tagline}
      </p>
      <nav aria-label="Footer" className="flex flex-wrap gap-x-6 gap-y-2">
        <Link to="/docs/$" params={{ _splat: '' }} className={link}>
          Docs
        </Link>
        <Link to="/docs/$" params={{ _splat: 'benchmarks' }} className={link}>
          Benchmarks
        </Link>
        <a href="/llms.txt" className={link}>
          llms.txt
        </a>
        <a href={githubUrl} className={link}>
          GitHub
        </a>
        <a href={`${githubUrl}/blob/main/LICENSE`} className={link}>
          MIT License
        </a>
      </nav>
    </footer>
  );
}
