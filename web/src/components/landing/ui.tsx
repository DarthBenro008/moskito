import { useEffect, useId, useState, type ComponentProps, type ReactNode } from 'react';
import { cn } from '@/lib/cn';

export function CopyButton({ text, label = 'Copy', className }: { text: string; label?: string; className?: string }) {
  const [state, setState] = useState<'idle' | 'copied' | 'failed'>('idle');

  useEffect(() => {
    if (state === 'idle') return;
    const timer = setTimeout(() => setState('idle'), 1800);
    return () => clearTimeout(timer);
  }, [state]);

  return (
    <button
      type="button"
      onClick={() =>
        // `clipboard` is missing on pages without TLS
        Promise.resolve()
          .then(() => navigator.clipboard.writeText(text))
          .then(
            () => setState('copied'),
            () => setState('failed'),
          )
      }
      className={cn('shrink-0 cursor-pointer font-semibold transition-colors', className)}
    >
      <span aria-live="polite">{state === 'copied' ? 'Copied' : state === 'failed' ? 'Select to copy' : label}</span>
    </button>
  );
}

/** A row of radio buttons that reads as one switch. */
export function Choice<T extends string | number>({
  label,
  options,
  value,
  onChange,
  className,
}: {
  label: string;
  options: readonly { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
  className?: string;
}) {
  const name = useId();
  return (
    <fieldset className={cn('flex', className)}>
      <legend className="sr-only">{label}</legend>
      {options.map((option) => (
        <label
          key={option.value}
          className="relative cursor-pointer whitespace-nowrap px-3 py-2 text-sm font-semibold transition-colors has-checked:bg-fd-foreground has-checked:text-fd-background has-focus-visible:outline-2 has-focus-visible:outline-offset-2"
        >
          <input
            type="radio"
            name={name}
            checked={option.value === value}
            onChange={() => onChange(option.value)}
            className="absolute inset-0 cursor-pointer appearance-none outline-none"
          />
          {option.label}
        </label>
      ))}
    </fieldset>
  );
}

/** Strokes `from` to `to` of a field, `columns` to a row, 7 apart and 14 below each other. A row is one dashed line. */
export function Strokes({
  from = 0,
  to,
  columns,
  width,
  ...props
}: { from?: number; to: number; columns: number; width: number } & ComponentProps<'path'>) {
  let path = '';
  for (let at = from; at < to;) {
    const row = Math.floor(at / columns);
    const end = Math.min(to, (row + 1) * columns);
    path += `M${(at - row * columns) * 7} ${row * 14 + 5.5}h${(end - at - 1) * 7 + width}`;
    at = end;
  }
  return <path d={path} strokeWidth="11" strokeDasharray={`${width} ${7 - width}`} {...props} />;
}

// Comments, strings, attributes, keywords, then types and namespaces. Enough for the samples on this page.
const BLOOD =
  /(\/\/.*)|((?:sql)?"[^"]*")|(@[\w.]+)|\b(service|layer|impl|for|fn|let|else|fail|fails|needs|match|try|provide)\b|\b([A-Z]\w*|[iu]\d+|str|bool)\b/g;
const COLORS = [
  'text-fd-muted-foreground',
  'text-(--mk-string)',
  'text-(--mk-attribute)',
  'text-brand-text',
  'text-(--mk-type)',
];

export function BloodCode({ code }: { code: string }) {
  const out: ReactNode[] = [];
  let end = 0;
  for (const match of code.matchAll(BLOOD)) {
    out.push(code.slice(end, match.index));
    out.push(
      <span key={match.index} className={COLORS[match.slice(1).findIndex(Boolean)]}>
        {match[0]}
      </span>,
    );
    end = match.index + match[0].length;
  }
  return (
    <>
      {out}
      {code.slice(end)}
    </>
  );
}
