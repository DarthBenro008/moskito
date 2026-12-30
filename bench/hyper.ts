// `hyper add core` copies the framework into dist/src/hyper, see run.sh.
import { Hyper } from '@hyper/core';
import * as v from 'valibot';

const params = v.object({ id: v.pipe(v.string(), v.toNumber(), v.integer()) });

new Hyper()
  .get('/posts/:id', { params }, ({ params }) => ({ id: params.id, title: 'Hello from the benchmark', published: true }))
  .listen({ port: Number(process.argv.at(-1)), hostname: '127.0.0.1' });
