// Browser-only teaching aid. The real WebOS build excludes this whole directory.
// These in-memory objects exercise the UI. They provide no authentication or persistence.
import {decodeList} from './list.mjs';

const lists = new Map();
const snapshots = new Map();
const fail = status => { throw Object.assign(new Error('Demo operation refused'), {status}); };

async function record(id, data, number) {
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', data));
  const sha256 = Array.from(digest, byte => byte.toString(16).padStart(2, '0')).join('');
  return {id, data, sha256, bytes: data.byteLength, acceptedRevision: id + '.' + number};
}

export function createAppProjectStore() {
  return {
    async list() { return {projects: [...lists.values()], next: null}; },
    async open(_files, id) { return lists.get(id) ?? fail(404); },
    async save(_files, {id, data, title, expectedRevision}) {
      const old = lists.get(id);
      if ((old?.acceptedRevision ?? null) !== expectedRevision) fail(409);
      const number = (old?.number ?? 0) + 1;
      const item = {...await record(id, data, number), number, title};
      lists.set(id, item);
      return item;
    },
  };
}

const files = {
  async version(path) { return snapshots.get(path) ?? fail(404); },
  async read(path) { return snapshots.get(path) ?? fail(404); },
  async write(path, data, previous) {
    if (previous !== null || snapshots.has(path)) fail(409);
    const item = await record(crypto.randomUUID(), data, 1);
    snapshots.set(path, item);
    return item;
  },
  async request(operation, {project, expectedRevision}) {
    if (operation !== 'project-export') fail(403);
    const item = lists.get(project);
    if (item?.acceptedRevision !== expectedRevision) fail(409);
    const doc = decodeList(item.data);
    const lines = [doc.title, '', ...doc.tasks.map(t => (t.done ? '[x] ' : '[ ] ') + t.text)];
    return {data: new TextEncoder().encode(lines.join('\n') + '\n'), acceptedRevision: expectedRevision};
  },
};

export async function localHost() {
  const sample = await fetch('/workshop.todo.json');
  await files.write('workshop.todo.json', new Uint8Array(await sample.arrayBuffer()), null);
  const owner = 'demo';
  const session = {public: {kind: 'registered', sub: owner}};
  const controller = new AbortController();
  return {
    version: 2, signal: controller.signal, session: () => session,
    ui: {
      prompt: (label, {value}) => window.prompt(label, value),
      confirm: message => window.confirm(message),
    },
    storage: {
      workspaceOwner: () => owner,
      workspaceFileContext: async () => ({files, owner, valid: () => true}),
      async pickWorkspaceFile({foldersOnly}) {
        if (foldersOnly) return '/';
        const paths = [...snapshots.keys()];
        const name = window.prompt('Demo files\n' + paths.join('\n') + '\n\nOpen file', paths.at(-1));
        return name ? '/' + name : null;
      },
    },
  };
}
