import { Elysia, t } from 'elysia';

export const app = new Elysia()
  .get('/posts/:id', { params: t.Object({ id: t.Integer() }) },
    ({ params }) => ({ id: params.id, title: 'Hello from the benchmark', published: true }));

// The AoT plugin imports this file at build time.
if (import.meta.main) app.listen({ port: Number(process.argv.at(-1)), hostname: '127.0.0.1' });
