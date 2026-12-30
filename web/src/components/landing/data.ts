import { githubUrl } from '@/lib/shared';

const raw = 'https://raw.githubusercontent.com/DarthBenro008/moskito/main/install.sh';

export const agentPrompt = `Install Moskito, a backend framework for the Blood language, and start a project with me.
1. Check that \`blood\` and \`clang\` are installed. If not, follow https://github.com/anomalyco/blood#get-started. Ask me before installing system packages.
2. Run: curl -fsSL ${raw} | sh
3. Run \`moskito new my-app\`, go into it, read AGENTS.md, then run \`moskito doctor\` and fix what it reports.
4. Ask me what I want to build. Create the data with \`moskito generate resource\`, write the rest, and finish with \`moskito check && moskito test\`.
5. Start it with \`moskito dev\` and show me one working request with \`moskito call\`.`;

export const installs = [
  { id: 'you', label: 'For you', code: `curl -fsSL ${raw} | sh`, note: 'Needs Blood and clang first.' },
  {
    id: 'agent',
    label: 'For your agent',
    code: agentPrompt,
    note: 'Copies a five-step prompt for any agent with a shell.',
  },
  {
    id: 'app',
    label: 'For a Blood app',
    code: `blood pkg add ${githubUrl}.git --branch main --path packages/moskito --caps Clock,Fs,Net,Process,Random,Scheduler`,
    note: 'Adds the package to an app you already have.',
  },
] as const;

/** From content/docs/benchmarks.mdx. Pairs are at 64 and at 1,000 connections. */
export interface Server {
  id: string;
  name: string;
  /** on narrow screens and at the finish line */
  short: string;
  ours?: boolean;
  /** user instructions per request, Linux only */
  instructions?: readonly [number, number];
}

export const servers: readonly Server[] = [
  { id: 'moskito', name: 'Moskito, workers: 0', short: 'Moskito', ours: true, instructions: [6017, 6412] },
  { id: 'bun', name: 'Bun 1.5', short: 'Bun', instructions: [10611, 10521] },
  { id: 'blood', name: 'Blood http.serve', short: 'Blood', instructions: [8502, 8196] },
  { id: 'axum', name: 'Rust Axum 0.8', short: 'Axum', instructions: [12880, 12977] },
  { id: 'hyper', name: 'Hyper (Bun 1.5)', short: 'Hyper', instructions: [11402, 11242] },
  { id: 'elysia', name: 'Elysia 2 AoT (Bun 1.5)', short: 'Elysia 2', instructions: [12286, 12317] },
  { id: 'pool', name: 'Moskito, 16 workers', short: 'Moskito ×16', ours: true },
  { id: 'fiber', name: 'Go Fiber (fasthttp)', short: 'Fiber', instructions: [14901, 15215] },
  { id: 'fastify', name: 'Fastify 5', short: 'Fastify' },
  { id: 'go', name: 'Go net/http', short: 'Go', instructions: [44871, 51251] },
  { id: 'express', name: 'Express 5', short: 'Express' },
];

interface Result {
  id: string;
  rate: readonly [number, number];
  /** at 1,000 connections */
  p99: string;
  /** at 64 connections */
  cpu: string;
}

export const platforms: readonly { id: string; label: string; machine: string; results: readonly Result[] }[] = [
  {
    id: 'linux',
    label: 'Linux',
    machine: 'AMD EPYC 9355P, Linux 6.12, shared 4-core VM',
    results: [
      { id: 'moskito', rate: [192715, 122424], p99: '12.3 ms', cpu: '4.9 µs' },
      { id: 'bun', rate: [164137, 123546], p99: '12.6 ms', cpu: '6.1 µs' },
      { id: 'blood', rate: [159724, 137759], p99: '14.1 ms', cpu: '5.7 µs' },
      { id: 'axum', rate: [141059, 84081], p99: '14.9 ms', cpu: '7.0 µs' },
      { id: 'hyper', rate: [140660, 97137], p99: '15.8 ms', cpu: '7.1 µs' },
      { id: 'elysia', rate: [132842, 101934], p99: '14.6 ms', cpu: '7.5 µs' },
      { id: 'pool', rate: [102721, 85688], p99: '15.9 ms', cpu: '9.6 µs' },
      { id: 'fiber', rate: [99282, 71555], p99: '19.5 ms', cpu: '10.0 µs' },
      { id: 'fastify', rate: [84500, 52231], p99: '1,230 ms', cpu: '11.9 µs' },
      { id: 'go', rate: [70260, 47252], p99: '30.8 ms', cpu: '14.1 µs' },
      { id: 'express', rate: [42193, 30728], p99: '1,090 ms', cpu: '23.5 µs' },
    ],
  },
  {
    id: 'macos',
    label: 'macOS',
    machine: 'Apple M5 Pro, alongside desktop workloads',
    results: [
      { id: 'moskito', rate: [190326, 173142], p99: '9.4 ms', cpu: '4.8 µs' },
      { id: 'blood', rate: [187055, 170601], p99: '7.7 ms', cpu: '4.9 µs' },
      { id: 'axum', rate: [163396, 138450], p99: '8.7 ms', cpu: '5.7 µs' },
      { id: 'fiber', rate: [162865, 133558], p99: '9.5 ms', cpu: '5.7 µs' },
      { id: 'bun', rate: [159737, 138670], p99: '9.3 ms', cpu: '5.8 µs' },
      { id: 'elysia', rate: [154698, 136792], p99: '8.9 ms', cpu: '5.9 µs' },
      { id: 'hyper', rate: [147478, 126994], p99: '9.9 ms', cpu: '6.2 µs' },
      { id: 'pool', rate: [125289, 108344], p99: '17.3 ms', cpu: '17.1 µs' },
      { id: 'go', rate: [112683, 86405], p99: '15.8 ms', cpu: '8.2 µs' },
      { id: 'fastify', rate: [95948, 79463], p99: '844 ms', cpu: '9.8 µs' },
      { id: 'express', rate: [68216, 58174], p99: '1,030 ms', cpu: '14.2 µs' },
    ],
  },
];

/** Release builds of the benchmark server on Linux x86_64, in MB. The Worker is a CRUD app. */
export const weights: readonly {
  id: string;
  name: string;
  mb: number;
  value: string;
  about?: string;
  ours?: boolean;
}[] = [
  { id: 'worker', name: 'Moskito on Workers', mb: 0.147, value: '147 KB', about: 'a CRUD app, gzipped', ours: true },
  {
    id: 'moskito',
    name: 'Moskito',
    mb: 1.03,
    value: '1.03 MB',
    about: 'with Blood http.serve inside, too',
    ours: true,
  },
  { id: 'axum', name: 'Rust Axum', mb: 1.09, value: '1.09 MB' },
  { id: 'go', name: 'Go net/http', mb: 9.85, value: '9.85 MB' },
  { id: 'fiber', name: 'Go Fiber', mb: 11.03, value: '11.0 MB' },
  { id: 'elysia', name: 'Elysia 2 AoT', mb: 78.18, value: '78.2 MB', about: 'Bun 1.5 standalone' },
];

/** From ../evals/README.md, median tokens in thousands. */
export const evals = [
  { task: 'Build a CRUD API', plain: 4050, moskito: 500, was: '4.05M', now: '500k', saved: '88%' },
  { task: 'Add an action and a filter', plain: 1190, moskito: 459, was: '1.19M', now: '459k', saved: '61%' },
  { task: 'Add a field', plain: 815, moskito: 408, was: '815k', now: '408k', saved: '50%' },
] as const;

const contract = `@derive(http.Api)
service Posts {
    @moskito.effects(reads: "posts")
    @http.get(path: "/{id}")
    fn get(id: i64) -> Posts.Output fails { std.NotFound, Database }

    @moskito.effects(writes: "posts")
    @http.post(path: "/", status: 201)
    @http.body(input)
    fn create(input: Posts.Input) -> Posts.Output fails { Database }
}`;

/** What you can ask an app. `lines` are the lines of `source` that hold the answer, from 1. */
export const questions: readonly {
  id: string;
  question: string;
  answer: string;
  command?: string;
  source: string;
  lines: readonly number[];
}[] = [
  {
    id: 'explain',
    question: 'What does this route do?',
    answer: 'Types, errors, side effects, source line and test. One command, no spelunking.',
    command: `$ moskito explain posts.create
posts.create  POST /posts  201
  input   app.Posts.Input
  output  app.Posts.Output
  errors  app.Database.Conflict(409), app.Database.Unavailable(503), app.Database.Failed(500)
  effects writes posts (declared)
  source  app/posts.blood:30
  handler app.Posts.Sql app/posts.blood:60
  test    app.posts CRUD app/posts_tests.blood:8
…`,
    source: contract,
    lines: [7, 8, 9, 10],
  },
  {
    id: 'call',
    question: 'Will it work on my data?',
    answer: 'Try it on a throwaway copy of your SQLite database. The real one never finds out.',
    command: `$ moskito call --copy 'POST /posts {"title":"Hi","body":"First","published":true}' 'GET /posts/1'
POST /posts {"title":"Hi","body":"First","published":true}
  201 {"id":1,"title":"Hi","body":"First","published":true}
GET /posts/1
  200 {"id":1,"title":"Hi","body":"First","published":true}`,
    source: `layer Posts.Sql: Posts needs { sql.Db, moskito.web.Log, moskito.web.RequestId, std.sys.Clock } {
    fn create(input: Posts.Input) -> Posts.Output fails { Database } {
        stored(try Posts.insert(input))?.public()
    }
}`,
    lines: [2, 3, 4],
  },
  {
    id: 'review',
    question: 'What does this patch break?',
    answer: 'Pipe in a diff. It checks your clients and your stored data, and applies nothing.',
    command: `$ git diff main | moskito review -
API
BREAKING  POST /posts  body.rating required field added
ok        GET /posts  200 response[].rating field added
…

Database
…
Risk: safe

Clients break. Nothing was changed.`,
    source: contract,
    lines: [9, 10],
  },
  {
    id: 'errors',
    question: 'Can an error slip through?',
    answer: 'No. Every failure is in the signature and maps to a status. Leave one out and it does not compile.',
    source: `    fn create(input: Posts.Input) -> Posts.Output fails { Database }

/// An error type becomes a status. An undeclared failure does not compile.
impl http.Status for Database {
    fn status(e: Self) -> u16 { match e { .Conflict => 409, .Unavailable => 503, .Failed => 500 } }
}`,
    lines: [1, 4, 5, 6],
  },
  {
    id: 'sql',
    question: 'Is that SQL safe?',
    answer: 'It looks like string pasting. It is a bound parameter, and the row it returns is typed.',
    source: `    fn get(id: i64) -> Posts.Output fails { std.NotFound, Database } {
        // $id is a bound parameter, not string pasting
        let found = stored(try sql"SELECT id, title, body, published FROM posts WHERE id = $id".query_opt<Posts.Row>())?
        let .Some(row) = found else { fail std.NotFound {} }
        row.public()
    }`,
    lines: [2, 3],
  },
  {
    id: 'migrate',
    question: 'What if I forget to migrate?',
    answer: 'It refuses to start. Better now than at the first query.',
    source: `fn serve(port: u16) needs { std.sys.Host, sql.Db, std.tasks.Tasks } fails { std.sys.IoError, http.RouteConflict, sql.Error, moskito.db.NotCurrent } {
    // Refuses to start while a migration is pending
    moskito.db.ensure_current(migrations(sql.Db.dialect()))?
    provide {
        moskito.web.Log.Stderr, moskito.web.Ids, Posts.Sql, Posts.Http.App,
        moskito.StrictParams(Posts.Http.contract()), moskito.web.Stack(.{})
    } { moskito.serve(port, .{})? }
}`,
    lines: [2, 3],
  },
];
