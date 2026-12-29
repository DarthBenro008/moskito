import { useState } from 'react';
import { cn } from '@/lib/cn';
import { questions } from './data';
import { BloodCode } from './ui';

/** Questions on the left, and the answer with the lines of source that it comes from on the right. */
export function Ask() {
  const [open, setOpen] = useState(questions[0].id);

  return (
    <section className="py-20 lg:py-32">
      <div className="mk-page">
        <div className="grid gap-x-16 gap-y-5 lg:grid-cols-[1.5fr_1fr] lg:items-end">
          <h2 className="mk-display text-[12vw] lg:text-[min(7.4vw,7rem)]">Go on, question it.</h2>
          <p className="max-w-[44ch] text-pretty text-lg leading-snug text-fd-muted-foreground">
            A Moskito service declares its routes, its side effects and every way it can fail. So the answers come from
            the code, for you and for your agent. Add <code className="font-mono text-[0.85em]">--json</code> and they
            are data.
          </p>
        </div>

        <div className="mt-12 lg:mt-16 lg:grid lg:grid-cols-[5fr_8fr] lg:grid-rows-[repeat(6,auto)_1fr]">
          {questions.map((item, i) => {
            const active = item.id === open;
            return (
              <div key={item.id} className="contents">
                <button
                  type="button"
                  id={`ask-${item.id}`}
                  aria-expanded={active}
                  aria-controls={`answer-${item.id}`}
                  onClick={() => setOpen(item.id)}
                  className={cn(
                    'block w-full cursor-pointer border-t py-4 pr-4 text-left text-2xl font-bold tracking-tight transition-[padding,color,background-color] duration-200 lg:col-start-1 lg:text-[1.75rem] lg:leading-tight',
                    active ? 'bg-brand pl-4 text-ink' : 'text-fd-muted-foreground hover:pl-2 hover:text-fd-foreground',
                  )}
                  style={{ gridRow: i + 1 }}
                >
                  {item.question}
                </button>
                <div
                  id={`answer-${item.id}`}
                  role="region"
                  aria-labelledby={`ask-${item.id}`}
                  hidden={!active}
                  className="min-w-0 border-brand max-lg:border-t-0 max-lg:border-2 lg:col-start-2 lg:row-start-1 lg:row-end-8 lg:min-h-[43rem] lg:border-2"
                >
                  <div className="mk-answer flex h-full flex-col">
                    <p className="text-pretty p-5 text-xl font-semibold leading-snug tracking-tight lg:p-8 lg:text-[1.75rem]">
                      {item.answer}
                    </p>
                    {item.command && <Answer text={item.command} />}
                    <Source code={item.source} lines={item.lines} />
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}

const pre = 'overflow-x-auto font-mono text-[12px] leading-[1.75] lg:text-[13px]';

function Answer({ text }: { text: string }) {
  const [command, ...output] = text.split('\n');
  return (
    <pre tabIndex={0} aria-label="Command and its output" className={`${pre} px-5 pb-6 lg:px-8`}>
      <span className="font-semibold">{command}</span>
      {output.map((line, i) => (
        <span
          key={i}
          className={cn(
            'block min-h-[1.75em]',
            line.startsWith('BREAKING') || line.startsWith('Clients break')
              ? 'font-semibold text-brand-text'
              : 'text-fd-muted-foreground',
          )}
        >
          {line}
        </span>
      ))}
    </pre>
  );
}

function Source({ code, lines }: { code: string; lines: readonly number[] }) {
  return (
    <pre tabIndex={0} aria-label="The source it comes from" className={`${pre} mt-auto border-t bg-fd-muted/60 py-5`}>
      <code className="block w-max min-w-full">
        {code.split('\n').map((line, i) => {
          const marked = lines.includes(i + 1);
          return (
            <span key={i} className={cn('block min-h-[1.75em] px-5 lg:px-8', marked ? 'bg-brand/14' : 'opacity-70')}>
              <BloodCode code={line} />
            </span>
          );
        })}
      </code>
    </pre>
  );
}
