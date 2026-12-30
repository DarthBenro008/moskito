import { aot } from 'elysia/plugin/aot/bun';

await Bun.build({
  entrypoints: ['elysia.ts'],
  compile: { outfile: 'dist/bench-elysia', aot: true, trim: true },
  minify: { whitespace: true, syntax: true },
  target: 'bun',
  plugins: [aot('elysia.ts', { target: 'bun' })],
});
process.exit(0);
