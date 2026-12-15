// Loopback only. Do not serve a repository root, a .git folder or a test build.
import {createServer} from 'node:http';
import {readFile} from 'node:fs/promises';

const routes = new Map([
  ['/', ['demo/index.html', 'text/html']],
  ['/preview.mjs', ['demo/preview.mjs', 'text/javascript']],
  ['/webos/style.css', ['webos/style.css', 'text/css']],
  ['/webos/index.mjs', ['webos/index.mjs', 'text/javascript']],
  ['/webos/list.mjs', ['webos/list.mjs', 'text/javascript']],
  ['/webos/binary-studio.mjs', ['demo/adapter.mjs', 'text/javascript']],
  ['/workshop.todo.json', ['examples/workshop.todo.json', 'application/json']],
]);
const assets = new Map();
for (const [url, [file, type]] of routes) {
  assets.set(url, {type, bytes: await readFile(new URL('../' + file, import.meta.url))});
}
const server = createServer((request, response) => {
  const asset = assets.get(request.url);
  if (request.method !== 'GET' || !asset || request.headers.host !== '127.0.0.1:' + server.address().port) {
    response.writeHead(404).end();
    return;
  }
  response.writeHead(200, {
    'Content-Type': asset.type + '; charset=utf-8', 'Cache-Control': 'no-store',
    'X-Content-Type-Options': 'nosniff', 'Content-Security-Policy': "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; frame-ancestors 'none'",
  }).end(asset.bytes);
});
server.listen(0, '127.0.0.1', () => console.log('http://127.0.0.1:' + server.address().port));
