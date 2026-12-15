import test from 'node:test';
import {deepEqual, equal, rejects, throws} from 'node:assert/strict';
import {decodeList, encodeList, fileName, filePath, ListError, MAX_BYTES, normalize, saveChange} from '../webos/list.mjs';

const doc = {title: '資料 📚', tasks: [{text: 'Résumé', done: false}]};
const bytes = text => new TextEncoder().encode(text);

test('UTF-8 preserves order and normalizes key order', () => {
  deepEqual(decodeList(encodeList(doc)), doc);
  deepEqual(decodeList(bytes('{"tasks":[{"done":false,"text":"Résumé"}],"title":"資料 📚"}')), doc);
  deepEqual(decodeList(encodeList({title: 'Empty', tasks: []})), {title: 'Empty', tasks: []});
  const full = {title: '📚'.repeat(80), tasks: Array(250).fill({text: '📚'.repeat(240), done: true})};
  deepEqual(decodeList(encodeList(full)), full);
});

test('untrusted file input has a closed schema and bounded size', () => {
  for (const value of [null, [], {}, {...doc, owner: 'someone'}, {...doc, title: ' '},
    {...doc, title: 'x'.repeat(81)}, {...doc, tasks: Array(251).fill(doc.tasks[0])},
    ...[null, 1, {text: 'one', done: 'false'}, {text: 'one', done: false, other: null},
      ...['', '\u00a0', 'a\u2028b', 'a\nb', '\u0085', '\uD800', 'a'.repeat(241)].map(text => ({text, done: true}))]
      .map(task => ({...doc, tasks: [task]}))]) {
    throws(() => normalize(value), ListError);
  }
  for (const invalid of [bytes('{'), Uint8Array.of(0xff), new Uint8Array(MAX_BYTES + 1)]) {
    throws(() => decodeList(invalid), ListError);
  }
});

test('picker paths and one-part filenames stay inside the expected format', () => {
  equal(fileName(' agenda '), 'agenda.todo.json');
  equal(fileName('DAY.TODO.JSON'), 'DAY.TODO.JSON');
  equal(filePath('/Documents/Week 1.todo.json'), 'Documents/Week 1.todo.json');
  for (const bad of ['//a.todo.json', 'x/../a.todo.json', 'a\\.todo.json', '/.hidden/a.todo.json',
    'x//a.todo.json', '%2F.todo.json', '#.todo.json', 'x.txt', '💡'.repeat(65) + '.todo.json']) {
    throws(() => filePath(bad), ListError);
  }
  throws(() => fileName('nested/a'), ListError);
  throws(() => fileName(' '), ListError);
});

test('an uncertain write reads the original ID once and accepts matching normalized content', async () => {
  let writes = 0, reads = 0;
  const store = {
    save: async () => { writes++; throw Error('Response lost'); },
    open: async (_files, id, expected) => {
      reads++;
      equal(id, 'same-id');
      equal(expected, null);
      return {acceptedRevision: 'server-receipt', data: bytes('{"tasks":[{"done":false,"text":"Résumé"}],"title":"資料 📚"}')};
    },
  };
  const result = await saveChange(store, {}, {id: 'same-id', expectedRevision: null, doc}, () => {});
  equal(result.acceptedRevision, 'server-receipt');
  equal(writes, 1);
  equal(reads, 1);
});

test('stale or ambiguous writes preserve the draft without a blind retry', async () => {
  for (const status of [403, 409, 503, 408, undefined]) {
    let writes = 0, reads = 0;
    const store = {
      save: async () => { writes++; throw Object.assign(Error(), {status}); },
      open: async () => {
        reads++;
        return {acceptedRevision: 'newer', data: encodeList({...doc, title: 'Other'})};
      },
    };
    await rejects(saveChange(store, {}, {id: 'same-id', expectedRevision: 'prior', doc}, () => {}));
    equal(writes, 1);
    equal(reads, status === 403 || status === 409 ? 0 : 1);
  }
});
