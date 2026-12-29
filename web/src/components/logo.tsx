import type { ComponentProps } from 'react';

/** The mark of `/icon.svg`. */
export function MoskitoLogo(props: ComponentProps<'svg'>) {
  return (
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="24" height="24" aria-hidden="true" {...props}>
      <rect width="64" height="64" rx="14" fill="#ea580c" />
      <path fill="#fdf6ee" d="M29 26C31 14 44 7 55 7C60 7 60 13 56 17C49 24 39 28 29 26Z" />
      <g fill="none" stroke="#1a1411" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M27 37L24 46L18 56" />
        <path d="M33 36L45 43L42 56" />
      </g>
      <path fill="#1a1411" d="M31 28C42 28 53 37 58 50C46 49 35 42 29 35Z" />
      <circle cx="29" cy="31" r="8" fill="#1a1411" />
      <path fill="#1a1411" d="M14 32L21 37L5 54Z" />
      <circle cx="18" cy="32" r="9" fill="#1a1411" stroke="#ea580c" strokeWidth="2" />
      <circle cx="17" cy="30.5" r="3.8" fill="#fdf6ee" />
      <circle cx="16" cy="31.5" r="1.8" fill="#1a1411" />
    </svg>
  );
}

/** The mosquito of the banner, on its feet: they end on the bottom edge of the view box. */
export function Mosquito(props: ComponentProps<'svg'>) {
  return (
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="24 0 464 324" aria-hidden="true" {...props}>
      <path
        fill="var(--mk-wing, #ea580c)"
        opacity=".45"
        d="M232 118 C290 80 390 66 452 84 C470 90 468 106 450 112 C380 134 286 140 232 118Z"
      />
      <g fill="none" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="7.5">
        <path d="M202 170 L182 232 L144 308 L122 314" />
        <path d="M224 172 L286 232 L258 314 L238 322" />
        <path d="M242 158 L372 120 L448 290 L476 320" />
      </g>
      <path fill="var(--mk-wing, #ea580c)" d={WING} />
      <Body />
    </svg>
  );
}

/** The same mosquito in the air, facing right. The wings are a blur of strokes. */
export function FlyingMosquito(props: ComponentProps<'svg'>) {
  return (
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="20 -110 470 480" aria-hidden="true" {...props}>
      <g transform="matrix(-1 0 0 1 510 0)">
        <g fill="none" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="7">
          <path d="M202 170 L206 236 L168 296 L160 330" />
          <path d="M224 172 L262 244 L238 318 L250 350" />
          <path d="M242 158 L330 206 L356 290 L398 326" />
        </g>
        <g className="mk-wingbeat" style={{ transformOrigin: '226px 116px' }}>
          {[-34, -22, -11, 0, 11, 21, 30].map((angle, i) => (
            <path
              key={angle}
              transform={`rotate(${angle} 226 116)`}
              fill={i === 3 ? '#ea580c' : 'none'}
              stroke="#ea580c"
              strokeWidth="2.5"
              opacity={i === 3 ? 1 : 0.9 - Math.abs(i - 3) * 0.2}
              d={WING}
            />
          ))}
        </g>
        <Body />
      </g>
    </svg>
  );
}

const WING = 'M214 112 C236 56 330 8 410 6 C434 6 438 26 420 42 C372 86 284 116 214 112Z';

function Body() {
  return (
    <>
      <g fill="none" stroke="currentColor" strokeLinecap="round" strokeWidth="5">
        <path d="M160 134 C152 96 126 70 88 62" />
        <path d="M176 132 C180 94 170 66 146 44" />
      </g>
      <path fill="currentColor" d="M149 164 L163 176 L36 322 Z" />
      <path
        fill="currentColor"
        d="M240 130 C300 134 380 180 436 262 C438 268 434 271 428 270 C350 254 270 212 232 168Z"
      />
      <g stroke="#ea580c" strokeWidth="7">
        <path d="M302 142 L276 206" />
        <path d="M340 164 L316 232" />
        <path d="M376 196 L356 252" />
      </g>
      <ellipse cx="216" cy="142" rx="46" ry="37" transform="rotate(-18 216 142)" fill="currentColor" />
      <circle cx="164" cy="158" r="31" fill="currentColor" stroke="var(--color-fd-background)" strokeWidth="7" />
      <circle cx="155" cy="152" r="14" fill="#ea580c" />
      <circle cx="151" cy="156" r="7" fill="var(--color-fd-background)" />
    </>
  );
}
