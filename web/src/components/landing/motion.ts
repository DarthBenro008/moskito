import { useEffect, useRef, type RefObject } from 'react';

export const reducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;

/** Sizes the canvas for the screen and clears it. Returns its context in CSS pixels. */
export function begin(canvas: HTMLCanvasElement, width: number, height: number) {
  const ratio = Math.min(window.devicePixelRatio || 1, 2);
  const w = Math.round(width * ratio);
  const h = Math.round(height * ratio);
  if (canvas.width !== w || canvas.height !== h) {
    canvas.width = w;
    canvas.height = h;
  }
  const context = canvas.getContext('2d');
  context?.setTransform(ratio, 0, 0, ratio, 0, 0);
  context?.clearRect(0, 0, width, height);
  return context;
}

/** Calls `draw` on every frame while `ref` is on screen. */
export function useFrames(ref: RefObject<HTMLElement | null>, draw: (now: number) => void) {
  const latest = useRef(draw);
  useEffect(() => {
    latest.current = draw;
  });

  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    let frame = 0;
    const tick = (now: number) => {
      latest.current(now);
      frame = requestAnimationFrame(tick);
    };
    // one frame ahead of time, so that it never scrolls in empty
    const first = requestAnimationFrame((now) => latest.current(now));
    const seen = new IntersectionObserver(([entry]) => {
      cancelAnimationFrame(frame);
      if (entry.isIntersecting) frame = requestAnimationFrame(tick);
    });
    seen.observe(element);
    return () => {
      seen.disconnect();
      cancelAnimationFrame(first);
      cancelAnimationFrame(frame);
    };
  }, [ref]);
}
