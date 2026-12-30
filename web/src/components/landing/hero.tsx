import { Link } from '@tanstack/react-router';
import { useRef, useState } from 'react';
import { FlyingMosquito } from '@/components/logo';
import { installs } from './data';
import { begin, reducedMotion, useFrames } from './motion';
import { Choice, CopyButton } from './ui';

/** Requests per millisecond at 192,715 a second. The flight path has one wingbeat for each. */
const BEATS = 193;
const INTRO = 1900;

/** x and y as a share of the stage, and the depth: below 0 is behind the headline. */
type Point = readonly [x: number, y: number, z: number];

const WIDE: readonly Point[] = [
  [-0.12, 0.5, -1],
  [0.06, 0.6, -1],
  [0.26, 0.67, -1],
  [0.46, 0.67, -1],
  [0.61, 0.52, 1],
  [0.63, 0.27, 1],
  [0.53, 0.11, 1],
  [0.42, 0.24, -1],
  [0.43, 0.5, -1],
  [0.56, 0.65, 1],
  [0.69, 0.6, 1],
  [0.8, 0.48, 1],
];
/** y as a share of the room above the copy */
const NARROW: readonly Point[] = [
  [-0.15, 0.84, -1],
  [0.08, 0.9, -1],
  [0.3, 0.86, -1],
  [0.5, 0.68, 1],
  [0.52, 0.4, 1],
  [0.37, 0.24, 1],
  [0.2, 0.4, -1],
  [0.24, 0.68, -1],
  [0.44, 0.78, 1],
  [0.64, 0.63, 1],
];

/** Catmull-Rom through the points, then evenly spaced along the curve. */
function flight(points: readonly Point[], count: number): Point[] {
  const dense: Point[] = [];
  const mix = (a: number, b: number, c: number, d: number, t: number) =>
    0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t * t * t);
  for (let i = 0; i < points.length - 1; i++) {
    const p = [points[Math.max(i - 1, 0)], points[i], points[i + 1], points[Math.min(i + 2, points.length - 1)]];
    for (let step = 0; step < 48; step++) {
      const at = (axis: 0 | 1 | 2) => mix(p[0][axis], p[1][axis], p[2][axis], p[3][axis], step / 48);
      dense.push([at(0), at(1), at(2)]);
    }
  }
  const lengths = [0];
  for (let i = 1; i < dense.length; i++) {
    lengths.push(lengths[i - 1] + Math.hypot(dense[i][0] - dense[i - 1][0], dense[i][1] - dense[i - 1][1]));
  }
  const total = lengths[lengths.length - 1];
  const even: Point[] = [];
  let j = 0;
  for (let i = 0; i < count; i++) {
    while (j < dense.length - 1 && lengths[j] < (total * i) / (count - 1)) j++;
    even.push(dense[j]);
  }
  return even;
}

export function Hero() {
  const stage = useRef<HTMLDivElement>(null);
  const back = useRef<HTMLCanvasElement>(null);
  const front = useRef<HTMLCanvasElement>(null);
  const mosquito = useRef<HTMLDivElement>(null);
  const copy = useRef<HTMLDivElement>(null);
  const counter = useRef<HTMLSpanElement>(null);
  const state = useRef({ start: 0, last: 0, x: 0, y: 0, vx: 0, vy: 0, pointer: null as null | [number, number] });

  useFrames(stage, (now) => {
    if (!stage.current || !back.current || !front.current || !mosquito.current || !counter.current || !copy.current)
      return;
    const still = reducedMotion();
    const s = state.current;
    if (!s.start) s.start = now;
    const width = stage.current.clientWidth;
    const height = stage.current.clientHeight;
    const wide = width >= 1024;
    const room = wide ? height : copy.current.offsetTop;
    const points = wide ? WIDE : NARROW;
    const end = points[points.length - 1];

    // it hovers, and dodges the pointer
    const home = still ? [0, 0] : [Math.sin(now / 1300) * 10, Math.sin(now / 900) * 12];
    let [tx, ty] = home;
    if (s.pointer && !still) {
      const dx = end[0] * width + s.x - s.pointer[0];
      const dy = end[1] * room + s.y - s.pointer[1];
      const distance = Math.hypot(dx, dy) || 1;
      const reach = 240;
      if (distance < reach) {
        tx += (dx / distance) * (reach - distance) * 1.3;
        ty += (dy / distance) * (reach - distance) * 1.3;
      }
    }
    const dt = Math.min((now - s.last) / 1000, 0.032);
    s.last = now;
    s.vx += ((tx - s.x) * 70 - s.vx * 11) * dt;
    s.vy += ((ty - s.y) * 70 - s.vy * 11) * dt;
    s.x += s.vx * dt;
    s.y += s.vy * dt;

    const placed = points.map(([x, y, z], i): Point => {
      const pull = Math.max(0, 1 - (points.length - 1 - i) / 2.5);
      return [x * width + s.x * pull, y * room + s.y * pull, z];
    });
    const path = flight(placed, BEATS);
    const passed = still ? 1 : Math.min((now - s.start) / INTRO, 1);
    const shown = Math.max(2, Math.round(BEATS * (1 - (1 - passed) ** 2.4)));

    const layers = [begin(back.current, width, height), begin(front.current, width, height)];
    const scale = wide ? Math.min(width / 1440, 1.25) : Math.min(width / 640, 1);
    for (const layer of layers) {
      if (!layer) return;
      layer.strokeStyle = '#ea580c';
      layer.lineCap = 'round';
    }
    const roll = still ? 0 : now / 420;
    for (let i = 1; i < shown; i++) {
      const [x, y, z] = path[i];
      const [px, py] = path[i - 1];
      const [nx, ny] = path[Math.min(i + 1, BEATS - 1)];
      const tangent = Math.atan2(ny - py, nx - px);
      const far = i / BEATS;
      const span = (12 + 62 * far ** 1.3) * scale;
      const half = span * (0.55 + 0.45 * Math.sin(i * 0.36 - roll)) * 0.72;
      const lean = tangent + Math.PI / 2 - 0.28;
      const layer = layers[z < 0 ? 0 : 1];
      if (!layer) return;
      layer.globalAlpha = 0.45 + 0.55 * far;
      layer.lineWidth = (0.9 + 1.5 * far) * scale + 0.3;
      layer.beginPath();
      layer.moveTo(x - Math.cos(lean) * half, y - Math.sin(lean) * half);
      layer.lineTo(x + Math.cos(lean) * half, y + Math.sin(lean) * half);
      layer.stroke();
    }

    const [hx, hy] = path[shown - 1];
    const tilt = still ? 0 : Math.max(-24, Math.min(24, s.vx * 0.03));
    mosquito.current.style.transform = `translate(${hx}px, ${hy}px) rotate(${tilt}deg)`;
    mosquito.current.style.opacity = '1';
    counter.current.textContent = String(passed === 1 ? BEATS : shown);
  });

  return (
    <section
      ref={stage}
      onPointerMove={(event) => {
        const box = event.currentTarget.getBoundingClientRect();
        state.current.pointer = [event.clientX - box.left, event.clientY - box.top];
      }}
      onPointerLeave={() => (state.current.pointer = null)}
      className="relative isolate flex flex-col overflow-hidden lg:min-h-[calc(100svh-3.5rem)]"
    >
      <canvas ref={back} aria-hidden="true" className="pointer-events-none absolute inset-0 -z-10 size-full" />
      <div className="mk-page pt-8 lg:pt-[5svh]">
        <h1 className="mk-display text-[23vw] leading-[0.8] tracking-[-0.06em] lg:text-[min(14.6vw,35svh,15.5rem)]">
          Out for
          <br />
          Blood.
        </h1>
      </div>
      <canvas ref={front} aria-hidden="true" className="pointer-events-none absolute inset-0 size-full" />
      <div ref={mosquito} aria-hidden="true" className="pointer-events-none absolute left-0 top-0 opacity-0">
        <FlyingMosquito className="-ml-[17vw] -mt-[18.5vw] w-[50vw] lg:-ml-[118px] lg:-mt-[128px] lg:w-[min(25vw,350px)]" />
      </div>

      <div
        ref={copy}
        className="mk-page relative mt-[56vw] grid gap-8 pb-10 lg:mt-auto lg:grid-cols-[1.15fr_1fr] lg:items-end lg:gap-16 lg:pt-10"
      >
        <p className="max-w-[34ch] text-pretty text-xl font-medium leading-snug sm:text-2xl">
          Moskito is the backend framework for the Blood language. It is small, it is absurdly fast, and it can explain
          every route it serves, to you or to your coding agent.
        </p>
        <p className="max-w-[50ch] text-balance text-sm leading-relaxed text-fd-muted-foreground lg:justify-self-end">
          <span ref={counter} className="font-bold tabular-nums text-fd-foreground">
            {BEATS}
          </span>{' '}
          wingbeats in that trail. On one Linux core, with <code className="font-mono text-[0.92em]">workers: 0</code>,
          Moskito answers a request for each of them every millisecond.{' '}
          <a href="#race" className="mk-link font-semibold text-fd-foreground">
            See the race
          </a>
        </p>
      </div>
      <InstallDock />
    </section>
  );
}

/** One line, one button. What it copies depends on who installs. */
export function InstallDock() {
  const [id, setId] = useState<(typeof installs)[number]['id']>('you');
  const install = installs.find((item) => item.id === id) ?? installs[0];

  return (
    <div className="relative border-y border-fd-border bg-fd-background">
      <div className="mk-page grid items-center gap-x-6 lg:grid-cols-[auto_1fr_auto]">
        <Choice
          label="Install Moskito"
          value={id}
          onChange={setId}
          options={installs.map((item) => ({ value: item.id, label: item.label }))}
          className="overflow-x-auto py-3 [scrollbar-width:none]"
        />
        <div className="flex min-w-0 items-center gap-3 max-lg:border-t max-lg:py-3 lg:col-span-2">
          <code title={install.note} className="min-w-0 flex-1 truncate font-mono text-[13px]">
            <span className="text-brand-text">{id === 'agent' ? '> ' : '$ '}</span>
            {install.code}
          </code>
          <CopyButton
            text={install.code}
            label={id === 'agent' ? 'Copy prompt' : 'Copy'}
            className="bg-brand px-5 py-3 text-sm text-ink hover:bg-brand-hover lg:-my-px lg:py-4"
          />
          <Link
            to="/docs/$"
            params={{ _splat: 'quickstart' }}
            className="mk-link shrink-0 pl-2 text-sm font-semibold max-sm:hidden"
          >
            Quickstart
          </Link>
        </div>
      </div>
    </div>
  );
}
