export const RESOURCE = 'todo-example';
export const EXTENSION = '.todo.json';
export const MAX_BYTES = 512 * 1024;
export const MAX_TASKS = 250;
const encoder = new TextEncoder();
const decoder = new TextDecoder('utf-8', {fatal: true});

// Expose only our own actionable messages in the UI.
export class ListError extends Error {}

function hasKeys(value, keys) {
  return value !== null && typeof value === 'object' && !Array.isArray(value) &&
    Object.keys(value).length === keys.length && keys.every(key => Object.hasOwn(value, key));
}

function label(text, max, name) {
  if (typeof text !== 'string' || !text || !text.isWellFormed() || text.trim() !== text ||
      /[\p{Cc}\u2028\u2029]/u.test(text) || [...text].length > max) {
    throw new ListError('Use 1–' + max + ' characters on one line for ' + name + '.');
  }
  return text;
}

// Return the same property order for imported, edited and server-rendered data.
// PostgreSQL may serialize JSON keys and whitespace differently.
export function normalize(doc) {
  if (!hasKeys(doc, ['title', 'tasks']) || !Array.isArray(doc.tasks)) {
    throw new ListError('Choose a To Do list with a title and an array of tasks.');
  }
  if (doc.tasks.length > MAX_TASKS) throw new ListError('Each list holds up to 250 tasks.');
  return {
    title: label(doc.title, 80, 'the list name'),
    tasks: doc.tasks.map(task => {
      if (!hasKeys(task, ['text', 'done']) || typeof task.done !== 'boolean') {
        throw new ListError('Each task needs text and a true or false completion value.');
      }
      return {text: label(task.text, 240, 'each task'), done: task.done};
    }),
  };
}

export function encodeList(document) {
  return encoder.encode(JSON.stringify(normalize(document)));
}

export function decodeList(data) {
  if (!data.byteLength || data.byteLength > MAX_BYTES) throw new ListError('Choose a list up to 512 KiB.');
  let value;
  try { value = JSON.parse(decoder.decode(data)); }
  catch { throw new ListError('This file is not valid UTF-8 JSON.'); }
  return normalize(value);
}

export function filePath(path) {
  const relative = path.replace(/^\//, '');
  if (relative.toLowerCase().endsWith(EXTENSION) && encoder.encode(relative).length <= 2048 &&
      relative.split('/').every(part => part && !part.startsWith('.') &&
        !/[\\%?#\p{Cc}]/u.test(part) && encoder.encode(part).length <= 255)) return relative;
  throw new ListError('Choose a .todo.json file in My Files with a valid name.');
}

export function fileName(name) {
  const base = name.trim();
  if (!base || base.includes('/')) throw new ListError('Enter one file name without a folder.');
  return filePath(base.toLowerCase().endsWith(EXTENSION) ? base : base + EXTENSION);
}

// A lost response may hide a committed write. Reconcile by reading the same
// project. Never invent a revision or replay an uncertain mutation on its own.
export async function saveChange(store, files, change, check) {
  const {id, doc, expectedRevision} = change;
  const data = encodeList(doc);
  try {
    return await store.save(files, {id, title: doc.title, expectedRevision, data});
  } catch (error) {
    check();
    if (error.status < 500 && error.status !== 408) throw error;
    try {
      const latest = await store.open(files, id, null);
      check();
      if (JSON.stringify(decodeList(latest.data)) === JSON.stringify(doc)) return latest;
      if (latest.acceptedRevision !== expectedRevision) {
        throw new ListError('A newer revision exists. Save a separate copy or reload the saved list.');
      }
    } catch (reason) {
      check();
      if (reason instanceof ListError) throw reason;
      if (reason.status !== 404) throw new ListError('Could not verify the save. Your changes are still here.');
    }
    throw new ListError('Save unconfirmed. Retry when your connection is available.');
  }
}
