# Moskito site

The landing page and documentation of [Moskito](../README.md), built with [Fumadocs](https://fumadocs.dev) on TanStack Start.

```sh
bun install
bun run dev           # http://localhost:3000
bun run types:check
bun run build         # Worker in dist/server, static files in dist/client
bun run preview       # the build, in the Workers runtime
bun run deploy        # build, then deploy to Cloudflare Workers
```

Set `VITE_SITE_URL` at build time when the site is not at `https://moskito.benro.dev`. Canonical links, the sitemap, `robots.txt` and `llms.txt` use it.

| Path | Holds |
| --- | --- |
| `content/docs/` | The pages, as MDX |
| `src/components/landing/` | The landing page. Its numbers and samples are in `data.ts` |
| `src/lib/shared.ts` | Name, URLs and the SEO tags of a page |
| `src/lib/markdown.ts` | `llms.txt` and the Markdown version of every page |

## Markdown for agents

- `/llms.txt` is a summary and an index, `/llms-full.txt` all pages in one file.
- Any docs page is Markdown at `<page>.md` and `<page>.txt`, or with `Accept: text/markdown`. On `/` that header returns `llms.txt`.

`src/start.ts` answers the header. `run_worker_first` in `wrangler.jsonc` sends `/` and `/docs/*` to it before the static files. Without that rule, the header gets HTML. A new route with both versions needs both.

## Deploying

The site is the Worker `moskito-web` at <https://moskito.benro.dev>, set up in `wrangler.jsonc`. Set `CLOUDFLARE_ACCOUNT_ID` if your login has several accounts.

`@cloudflare/vite-plugin` stays on 1.x, since 2.x does not read `wrangler.jsonc`.
