// node servers.mjs fastify|express <port>, or bun servers.mjs bun <port>
const [,, name, port] = process.argv;
const post = (id) => ({ id: Number(id), title: 'Hello from the benchmark', published: true });

if (name === 'fastify') {
  const app = (await import('fastify')).default();
  const schema = { params: { type: 'object', properties: { id: { type: 'integer' } } },
    response: { 200: { type: 'object', properties: { id: { type: 'integer' }, title: { type: 'string' }, published: { type: 'boolean' } } } } };
  app.get('/posts/:id', { schema }, async (req) => post(req.params.id));
  await app.listen({ port: Number(port), host: '127.0.0.1' });
} else if (name === 'express') {
  const app = (await import('express')).default();
  app.get('/posts/:id', (req, res) => { res.json(post(req.params.id)); });
  app.listen(Number(port), '127.0.0.1');
} else {
  Bun.serve({ port: Number(port), hostname: '127.0.0.1', routes: { '/posts/:id': (req) => Response.json(post(req.params.id)) } });
}
