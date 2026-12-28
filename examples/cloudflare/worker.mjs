import { DurableObject } from 'cloudflare:workers';
import wasmModule from './dist/worker.wasm';
import { createHandler, createDurableObject } from '../../packages/cloudflare/worker.mjs';

export const PostsDO = createDurableObject(DurableObject, wasmModule);

const stateless = createHandler(wasmModule);

export default {
  fetch(request, env, ctx) {
    const url = new URL(request.url);
    // Database-backed routes run inside the Durable Object with local synchronous SQLite.
    if (url.pathname === '/posts' || url.pathname.startsWith('/posts/')) {
      const stub = env.POSTS_DO.get(env.POSTS_DO.idFromName('default'));
      return stub.fetch(request);
    }
    return stateless.fetch(request, env, ctx);
  },
};
