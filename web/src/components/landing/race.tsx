import { Link } from '@tanstack/react-router';
import { useEffect, useRef, useState, type CSSProperties } from 'react';
import { cn } from '@/lib/cn';
import { platforms, servers, weights, type Server } from './data';
import { begin, reducedMotion, useFrames } from './motion';
import { Choice, Strokes } from './ui';

const LAP = 1_000_000;
const byId = Object.fromEntries(servers.map((server) => [server.id, server])) as Record<string, Server>;
const count = (value: number) => Math.round(value).toLocaleString('en-US');
const times = (value: number) => `${value.toFixed(value < 1.1 ? 2 : 1)}×`;

const views = [
  { value: 'speed', label: 'Speed' },
  { value: 'work', label: 'Work' },
  { value: 'weight', label: 'Weight' },
] as const;
type View = (typeof views)[number]['value'];

const heads: Record<View, { title: string; about: string }> = {
  speed: {
    title: 'First to a million.',
    about:
      'One lap is a million requests. The clock is real, and so are the speeds: we measured every one of them on a single core.',
  },
  work: {
    title: 'Half the work.',
    about:
      'One stroke is 100 CPU instructions spent on a single request. Axum needs about twice as many. Go’s own server, about seven times.',
  },
  weight: {
    title: 'Travels light.',
    about: 'Each square is a server you could ship, drawn to scale by file size. Everything it needs is inside.',
  },
};

export function Race() {
  const [view, setView] = useState<View>('speed');
  const [platform, setPlatform] = useState(platforms[0].id);
  const [load, setLoad] = useState<0 | 1>(0);
  const at = platforms.find((item) => item.id === platform) ?? platforms[0];
  const head = heads[view];

  return (
    <section id="race" className="mk-track scroll-mt-14 overflow-hidden pb-12 pt-12 lg:pb-16 lg:pt-12">
      <div className="mk-page">
        <h2 className="mk-display text-[12.5vw] lg:text-[min(8.2vw,7.5rem)]">{head.title}</h2>
        <p className="mt-5 max-w-[110ch] text-pretty font-medium leading-snug lg:text-lg">{head.about}</p>
        <div className="mt-6 flex flex-wrap items-center gap-x-6 gap-y-3 border-y-2 border-ink py-1.5">
          <Choice label="Compare" options={views} value={view} onChange={setView} className="-ml-px" />
          {view === 'speed' && (
            <Choice
              label="Platform"
              options={platforms.map((item) => ({ value: item.id, label: item.label }))}
              value={platform}
              onChange={setPlatform}
              className="sm:ml-auto"
            />
          )}
          {view !== 'weight' && (
            <Choice
              label="Open connections"
              options={[
                { value: 0, label: '64' },
                { value: 1, label: '1,000 connections' },
              ]}
              value={load}
              onChange={setLoad}
              className={view === 'work' ? 'sm:ml-auto' : ''}
            />
          )}
        </div>
      </div>

      {view === 'speed' && (
        <Speed
          key={`${platform}${load}`}
          results={[...at.results].sort((a, b) => b.rate[load] - a.rate[load])}
          load={load}
        />
      )}
      {view === 'work' && <Work load={load} />}
      {view === 'weight' && <Weight />}

      <div className="mk-page mt-8 grid gap-x-16 gap-y-6 text-sm leading-relaxed lg:grid-cols-2">
        <p className="max-w-[72ch] text-pretty">
          {view === 'speed' && (
            <>
              <strong>Two Moskitos?</strong> With <code className="font-mono text-[0.92em]">workers: 0</code>, handlers
              run right on the I/O thread, which is only for handlers that never wait. By default they run on 16
              workers, so one slow query never holds up anybody else. That costs speed, and it is on the track too.
            </>
          )}
          {view === 'work' && (
            <>
              <strong>Missing somebody?</strong> This is Moskito with{' '}
              <code className="font-mono text-[0.92em]">workers: 0</code>. We did not count instructions for the default
              16 workers, Fastify or Express.
            </>
          )}
          {view === 'weight' && (
            <>
              <strong>Missing somebody?</strong> Bun, Hyper (run on Bun on Linux), Fastify and Express run on a runtime
              you install first, so there is no Linux standalone binary to draw. Elysia 2 AoT bundles Bun inside its
              executable. The Worker is a CRUD app.
            </>
          )}
        </p>
        <p className="max-w-[72ch] text-pretty">
          {view === 'weight' ? (
            <>
              Release builds of the benchmark server on Linux x86_64. A full app with both the SQLite and PostgreSQL
              drivers inside is 7.9 MB.{' '}
            </>
          ) : (
            <>
              One typed JSON route, <code className="font-mono text-[0.92em]">GET /posts/{'{id}'}</code>, one server
              core, median of five {view === 'speed' ? 'interleaved rounds' : 'runs'}, logging and databases off.{' '}
              {view === 'speed' ? at.machine : platforms[0].machine}. In a real app, your queries will cost more than
              any server here.{' '}
            </>
          )}
          <Link
            to="/docs/$"
            params={{ _splat: 'benchmarks' }}
            className="font-bold underline decoration-2 underline-offset-4"
          >
            Method and full tables
          </Link>
        </p>
      </div>
    </section>
  );
}

type Results = (typeof platforms)[number]['results'];

/**
 * A hairpin: every lane starts at the top left and finishes at the bottom left. The names stand at
 * the start and the times at the finish, so both columns share the lanes' height.
 */
function Speed({ results, load }: { results: Results; load: 0 | 1 }) {
  const [rival, setRival] = useState('axum');
  // the whole field, or the moment Moskito finishes
  const [phase, setPhase] = useState<'photo' | 'running' | 'done'>('photo');
  const stage = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const clock = useRef<HTMLSpanElement>(null);
  const verdict = useRef<HTMLSpanElement>(null);
  const finishes = useRef<(HTMLSpanElement | null)[]>([]);
  const started = useRef<number | null>(null);

  const rate = (index: number) => results[index].rate[load];
  const chosen = results.findIndex((item) => item.id === rival);
  const photo = LAP / rate(0);
  const last = LAP / Math.min(...results.map((item) => item.rate[load]));

  const start = () => {
    started.current = null;
    setPhase('running');
  };

  // the flag drops when the track is in view
  useEffect(() => {
    if (!stage.current || reducedMotion()) return;
    const seen = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return;
        start();
        seen.disconnect();
      },
      { threshold: 0.35 },
    );
    seen.observe(stage.current);
    return () => seen.disconnect();
  }, []);

  useFrames(stage, (now) => {
    if (!stage.current || !canvas.current) return;
    let time = phase === 'done' ? last : photo;
    if (phase === 'running') {
      started.current ??= now;
      time = Math.min((now - started.current) / 1000, last);
      if (time === last) setPhase('done');
    }
    const wide = isWide();
    if (clock.current) clock.current.textContent = time.toFixed(2);
    results.forEach((_, i) => {
      const element = finishes.current[i];
      if (!element) return;
      const seconds = LAP / rate(i);
      const home = time >= seconds;
      element.textContent = home ? seconds.toFixed(2) + (wide ? ' s' : '') : wide ? count(rate(i) * time) : '';
      element.style.fontWeight = home ? '800' : '500';
    });
    if (verdict.current) {
      const left = LAP - rate(chosen) * time;
      const name = byId[rival].short;
      verdict.current.textContent =
        time < photo
          ? 'Go.'
          : left > 0
            ? `Moskito is home. ${name} has ${count(left)} to go.`
            : `${name} is in, ${(LAP / rate(chosen) - photo).toFixed(2)} s behind.`;
    }
    drawTrack(canvas.current, stage.current, results, load, chosen, time);
  });

  return (
    <>
      <div
        ref={stage}
        className="relative mt-5 max-lg:mb-28 [--infield:152px] [--lane:24px] lg:[--infield:186px] lg:[--lane:23px]"
      >
        <canvas ref={canvas} aria-hidden="true" className="pointer-events-none absolute inset-0 size-full" />
        <div className="mk-page relative">
          <fieldset>
            <legend className="sr-only">Pick a rival to compare with Moskito</legend>
            {results.map((item, i) => {
              const server = byId[item.id];
              const label = (
                <>
                  <span className={cn('truncate', item.id === rival && 'underline decoration-2 underline-offset-4')}>
                    <span className="max-lg:hidden">{server.name}</span>
                    <span className="lg:hidden">{server.short}</span>
                  </span>
                  <span className="tabular-nums max-lg:hidden">
                    {count(item.rate[load])}
                    <span className="sr-only"> requests per second</span>
                  </span>
                </>
              );
              const row = cn(
                'relative flex h-(--lane) w-[92px] items-center justify-between gap-3 text-[13px] font-stretch-[88%] lg:w-[264px] lg:text-sm',
                server.ours || item.id === rival ? 'font-extrabold' : 'font-medium',
              );
              return i === 0 ? (
                <p key={item.id} className={row}>
                  {label}
                </p>
              ) : (
                <label
                  key={item.id}
                  className={cn(
                    row,
                    'cursor-pointer hover:font-extrabold has-focus-visible:outline-2 has-focus-visible:-outline-offset-2',
                  )}
                >
                  <input
                    type="radio"
                    name="rival"
                    checked={item.id === rival}
                    onChange={() => setRival(item.id)}
                    className="absolute inset-0 cursor-pointer appearance-none outline-none"
                  />
                  {label}
                </label>
              );
            })}
          </fieldset>

          <div className="flex h-(--infield) items-center gap-x-10 lg:gap-x-14">
            <p className="mk-display text-[15.5vw] leading-none tabular-nums tracking-[-0.06em] lg:text-[8.75rem]">
              <span ref={clock}>{photo.toFixed(2)}</span>
              <span className="sr-only"> seconds</span>
            </p>
            <div className="max-lg:absolute max-lg:inset-x-4 max-lg:top-full max-lg:pt-4 lg:max-w-[22rem]">
              <p className="hidden text-5xl font-extrabold font-stretch-expanded tracking-tighter lg:block">
                {times(rate(0) / rate(chosen))}
              </p>
              <p className="font-semibold leading-snug lg:mt-1 lg:text-base">
                <span className="lg:hidden">
                  {times(rate(0) / rate(chosen))} the requests of {byId[rival].short}.{' '}
                </span>
                <span ref={verdict} aria-hidden="true">
                  Moskito is home.
                </span>
              </p>
              <button
                type="button"
                onClick={() => (phase === 'running' ? setPhase('done') : start())}
                className="mt-2 cursor-pointer font-bold underline decoration-2 underline-offset-4 lg:mt-3 lg:text-base"
              >
                {phase === 'running' ? 'Skip to the end' : phase === 'done' ? 'Run it again' : 'Start the race'}
              </button>
            </div>
          </div>

          <div aria-hidden="true">
            {results
              .map((item, i) => (
                <p
                  key={item.id}
                  className="flex h-(--lane) w-[84px] items-center justify-between gap-1 whitespace-nowrap text-[12px] font-stretch-[75%] tabular-nums lg:gap-3 lg:font-stretch-[88%] lg:w-[264px] lg:text-sm"
                >
                  <span>{byId[item.id].short}</span>
                  <span
                    ref={(element) => {
                      finishes.current[i] = element;
                    }}
                  >
                    {count(rate(i) * photo)}
                  </span>
                </p>
              ))
              .reverse()}
          </div>
        </div>
      </div>

      <details className="mk-page mt-8 group">
        <summary className="w-fit cursor-pointer font-bold underline decoration-2 underline-offset-4">
          Every number as a table
        </summary>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full min-w-[620px] text-left text-sm tabular-nums">
            <thead>
              <tr className="border-b-2 border-ink [&>th]:py-2 [&>th]:pr-4 [&>th]:align-bottom [&>th:not(:first-child)]:text-right">
                <th scope="col">Server</th>
                <th scope="col">Req/s, 64 connections</th>
                <th scope="col">Req/s, 1,000 connections</th>
                <th scope="col">Slowest 1%, 1,000 connections</th>
                <th scope="col">CPU per request</th>
              </tr>
            </thead>
            <tbody>
              {results.map((item) => (
                <tr
                  key={item.id}
                  className={cn(
                    'border-b [&>*]:py-1.5 [&>*]:pr-4 [&>td]:text-right',
                    byId[item.id].ours && 'font-extrabold',
                  )}
                >
                  <th scope="row" className="font-[inherit]">
                    {byId[item.id].name}
                    {item.id === 'pool' && ' (default)'}
                  </th>
                  <td>{count(item.rate[0])}</td>
                  <td>{count(item.rate[1])}</td>
                  <td>{item.p99}</td>
                  <td>{item.cpu}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </>
  );
}

const isWide = () => window.matchMedia('(min-width: 64rem)').matches;

const INK = '#0c0a09';
const BONE = '#fffdfa';

function drawTrack(
  canvas: HTMLCanvasElement,
  stage: HTMLElement,
  results: Results,
  load: 0 | 1,
  chosen: number,
  time: number,
) {
  const width = stage.clientWidth;
  const height = stage.clientHeight;
  const g = begin(canvas, width, height);
  if (!g) return;
  const wide = isWide();
  const lane = wide ? 23 : 24;
  const lanes = results.length;
  const middle = height / 2;
  const page = Math.min(width, 1400);
  const from = (width - page) / 2 + 16 + (wide ? 288 : 106);
  // the bend runs off the right edge a little on phones, where there is no room for it
  const bend = Math.min((width + page) / 2 - 16, width - 12) - (wide ? middle : middle * 0.62);
  const straight = Math.max(bend - from, 20);

  /** Position and direction at a share of the lap. */
  const place = (radius: number, share: number): [number, number, number] => {
    const total = 2 * straight + (wide ? Math.PI * radius : arc(radius));
    const way = share * total;
    if (way < straight) return [from + way, middle - radius, 0];
    if (way > total - straight) return [from + (total - way), middle + radius, Math.PI];
    const angle = ((way - straight) / (total - 2 * straight)) * Math.PI - Math.PI / 2;
    const squeeze = wide ? 1 : 0.62;
    return [
      bend + Math.cos(angle) * radius * squeeze,
      middle + Math.sin(angle) * radius,
      Math.atan2(Math.cos(angle), -Math.sin(angle) * squeeze),
    ];
  };

  g.lineCap = 'butt';
  // the lines between lanes
  g.strokeStyle = INK;
  g.globalAlpha = 0.28;
  g.lineWidth = 1;
  g.beginPath();
  for (let i = 0; i <= lanes; i++) {
    const radius = middle - i * lane;
    for (let step = 0; step <= 200; step++) {
      const [x, y] = place(radius, step / 200);
      if (step === 0) g.moveTo(x, y);
      else g.lineTo(x, y);
    }
  }
  g.stroke();

  // quarter marks, then start and finish
  g.globalAlpha = 0.5;
  for (const share of [0.25, 0.5, 0.75]) {
    g.beginPath();
    for (let i = 0; i < lanes; i++) {
      const [x, y, angle] = place(middle - (i + 0.5) * lane, share);
      const [nx, ny] = [-Math.sin(angle) * lane * 0.5, Math.cos(angle) * lane * 0.5];
      g.moveTo(x - nx, y - ny);
      g.lineTo(x + nx, y + ny);
    }
    g.stroke();
  }
  g.globalAlpha = 1;
  g.fillStyle = INK;
  g.fillRect(from - 2, 0, 2, lanes * lane);
  const square = lane / 3;
  for (let row = 0; row < lanes * 3; row++) {
    g.fillRect(from - (row % 2 ? square : 2 * square), height - (row + 1) * square, square, square);
  }

  const every = wide ? 2000 : 4000;
  results.forEach((item, i) => {
    const ours = byId[item.id].ours;
    const picked = i === chosen;
    const radius = middle - (i + 0.5) * lane;
    const done = Math.min(item.rate[load] * time, LAP);
    g.strokeStyle = ours ? BONE : INK;
    g.globalAlpha = ours ? (i === 0 ? 1 : 0.8) : picked ? 1 : 0.62;
    g.lineWidth = (i === 0 || picked ? 1.5 : 1.1) * (wide ? 1.5 : 1);
    g.beginPath();
    for (let request = every; request <= done; request += every) {
      const [x, y, angle] = place(radius, request / LAP);
      const beat = 0.62 + 0.38 * Math.sin((request / every) * (wide ? 0.42 : 0.5));
      const half = lane * (i === 0 ? 0.47 : picked ? 0.42 : 0.32) * beat;
      g.moveTo(x + Math.sin(angle) * half, y - Math.cos(angle) * half);
      g.lineTo(x - Math.sin(angle) * half, y + Math.cos(angle) * half);
    }
    g.stroke();

    const [x, y, angle] = place(radius, done / LAP);
    g.globalAlpha = 1;
    g.save();
    g.translate(x, y);
    g.rotate(angle);
    if (ours)
      drawMosquito(g, (wide ? 0.115 : 0.085) * (i === 0 ? 1.25 : 0.8), angle > Math.PI / 2 || angle < -Math.PI / 2);
    else {
      g.fillStyle = INK;
      g.fillRect(-2, -lane * 0.4, picked ? 7 : 4, lane * 0.8);
    }
    g.restore();
  });
}

/** Half an ellipse as tall as the lane and 0.62 as deep, by Ramanujan. */
function arc(radius: number) {
  const a = radius;
  const b = radius * 0.62;
  return (Math.PI * (3 * (a + b) - Math.sqrt((3 * a + b) * (a + 3 * b)))) / 2;
}

let parts: Path2D[] | undefined;

/** The mark in flight, its head at the origin. `flip` keeps its wings up on the way back. */
function drawMosquito(g: CanvasRenderingContext2D, scale: number, flip: boolean) {
  parts ??= [
    'M240 130 C300 134 380 180 436 262 C438 268 434 271 428 270 C350 254 270 212 232 168Z',
    'M149 164 L163 176 L36 322 Z',
    'M214 112 C236 56 330 8 410 6 C434 6 438 26 420 42 C372 86 284 116 214 112Z',
    'M232 118 C290 80 390 66 452 84 C470 90 468 106 450 112 C380 134 286 140 232 118Z',
  ].map((path) => new Path2D(path));
  const [tail, beak, wing, far] = parts;
  // the drawing faces left and down, a flier faces along the lane
  g.scale(-scale, flip ? -scale : scale);
  g.rotate(-0.42);
  g.translate(-200, -150);
  g.fillStyle = BONE;
  g.strokeStyle = INK;
  g.lineWidth = 9;
  g.fill(far);
  g.stroke(far);
  g.fillStyle = INK;
  g.fill(tail);
  g.fill(beak);
  g.beginPath();
  g.ellipse(216, 142, 48, 40, -0.3, 0, Math.PI * 2);
  g.arc(164, 158, 34, 0, Math.PI * 2);
  g.fill();
  g.fillStyle = BONE;
  g.fill(wing);
  g.stroke(wing);
  g.beginPath();
  g.arc(155, 152, 15, 0, Math.PI * 2);
  g.fill();
}

function Work({ load }: { load: 0 | 1 }) {
  const field = servers.filter((server) => server.instructions);
  const columns = 24;
  const tallest = Math.ceil(513 / columns) * 14 + 34;

  return (
    <div className="mk-page mt-10 grid grid-cols-4 items-end gap-x-2 gap-y-8 sm:grid-cols-8 sm:gap-x-4 lg:gap-x-8">
      {field.map((server) => {
        const value = server.instructions?.[load] ?? 0;
        const total = Math.round(value / 100);
        const rows = Math.ceil(total / columns);
        return (
          <div key={server.id}>
            <svg
              viewBox={`0 ${-tallest} ${columns * 7} ${tallest}`}
              className="mk-strokes max-w-[210px]"
              aria-hidden="true"
            >
              {/* from the ground up */}
              <Strokes
                transform="scale(1 -1)"
                to={total}
                columns={columns}
                width={server.ours ? 3 : 1.9}
                stroke={server.ours ? BONE : INK}
              />
              <text
                x="0"
                y={-rows * 14 - 5}
                fill="currentColor"
                className="hidden text-[30px] font-extrabold tracking-tighter sm:block"
              >
                {count(value)}
              </text>
            </svg>
            <p className="mt-3 border-t-2 border-ink pt-2 text-[11px] font-semibold leading-tight font-stretch-[80%] sm:text-base">
              <span className="block font-extrabold tabular-nums sm:hidden">{count(value)}</span>
              <span className="sr-only">{count(value)} instructions, </span>
              {server.short}
            </p>
          </div>
        );
      })}
    </div>
  );
}

function Weight() {
  return (
    <div className="mk-page mt-10">
      <div className="flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between lg:gap-6">
        {weights.map((item) => {
          return (
            <div key={item.id} className="flex items-end gap-4 lg:flex-col lg:items-start lg:gap-3">
              {/* the side is the square root, so that the areas are to scale */}
              <div
                style={{ '--root': Math.sqrt(item.mb) } as CSSProperties}
                className={cn(
                  'aspect-square w-[calc(var(--root)*1.6rem)] shrink-0 lg:order-2 lg:w-[calc(var(--root)*min(3.1vw,2.9rem))]',
                  item.ours ? 'bg-bone' : 'bg-ink',
                )}
              />
              <p className="text-sm font-medium leading-tight lg:order-1">
                <span className="block text-2xl font-extrabold tracking-tighter font-stretch-expanded">
                  {item.value}
                </span>
                <span className="block font-bold">{item.name}</span>
                {item.about && <span className="block max-w-[18ch]">{item.about}</span>}
              </p>
            </div>
          );
        })}
      </div>
    </div>
  );
}
