import {createAppProjectStore} from './binary-studio.mjs'; // Supplied by the WebOS viewer build.
import {RESOURCE, MAX_BYTES, MAX_TASKS, EXTENSION, ListError, normalize, encodeList,
  decodeList, fileName, filePath, saveChange} from './list.mjs';

const store = createAppProjectStore({resource: RESOURCE, name: 'To Do', maxBytes: MAX_BYTES});

export function mount(host) {
  const {signal, storage, ui} = host;
  const session = host.session();
  const owner = storage.workspaceOwner();
  if (session?.public?.kind !== 'registered' || !owner || session.public.sub !== owner) {
    throw new Error('Sign in to use To Do.');
  }
  const element = document.createElement('section');
  element.className = 'window-content todo-example';
  element.setAttribute('aria-label', 'To Do');
  // Static markup only. All list names, tasks and other user input use text nodes.
  element.innerHTML = `
    <div class="todo-page">
      <header>
        <strong><span aria-hidden="true">✓</span> To Do</strong>
        <button data-action="import">Import from My Files</button>
        <button data-action="new" class="primary">New list</button>
      </header>
      <section class="welcome" hidden>
        <h2>Your first checklist</h2>
        <p>Choose New list to start. Your lists save privately as you work.</p>
      </section>
      <section class="editor" hidden>
        <div class="list-bar">
          <select aria-label="My lists"></select>
          <button data-action="rename">Rename</button>
        </div>
        <div class="summary"><progress aria-label="Checklist progress"></progress><span></span></div>
        <form>
          <input aria-label="New task" placeholder="What needs doing?" autocomplete="off" required>
          <button type="submit" class="primary">Add task</button>
        </form>
        <ul aria-label="Tasks"></ul>
        <p class="empty">Add a task above. Press Enter to save it.</p>
        <div class="exports">
          <button data-action="copy">Save copy to My Files</button>
          <button data-action="download">Download text</button>
        </div>
      </section>
      <footer>
        <p role="status"></p>
        <button data-action="refresh">Refresh lists</button>
        <div class="recovery" hidden>
          <button data-action="retry">Retry save</button>
          <button data-action="duplicate">Save as new list</button>
          <button data-action="reload">Discard changes</button>
        </div>
      </footer>
    </div>`;
  const find = selector => element.querySelector(selector);
  const input = find('input');
  const select = find('select');
  const status = find('[role=status]');
  const listeners = new Set();
  let context, current, draft;
  let disposed = false, pending = false, paused = false, revision = 0;
  const lists = new Map();

  function valid() {
    return !disposed && !signal.aborted && session === host.session() && owner === storage.workspaceOwner() &&
      (!context || (context.owner === owner && context.valid()));
  }
  function check() {
    if (!valid()) throw new DOMException('Account changed.', 'AbortError');
  }
  function notify() {
    revision++;
    for (const listener of listeners) listener();
  }
  function message(text, error = false) {
    status.textContent = text;
    status.classList.toggle('error', error);
  }
  const dirty = () => Boolean(draft || input.value.trim());
  const confirmDiscard = () => !dirty() || ui.confirm('Discard unsaved changes to this list?', {
    title: 'Unsaved changes', confirmLabel: 'Discard', danger: true, signal,
  });
  const snapshot = () => ({revision, dirty: dirty(), pending});

  function controls() {
    element.setAttribute('aria-busy', String(pending));
    for (const control of element.querySelectorAll('button,select,input')) {
      const action = control.dataset.action;
      control.disabled = pending || paused || (!context && action !== 'refresh') ||
        (Boolean(draft) && !control.closest('.recovery')) ||
        (control === input && current?.doc.tasks.length === MAX_TASKS);
    }
    find('.recovery').hidden = !draft || pending;
    find('[data-action=refresh]').hidden = Boolean(draft);
  }

  function render() {
    const view = draft ?? current;
    find('.welcome').hidden = !!view;
    find('.editor').hidden = !view;
    if (!view) return;
    const {id, doc} = view;
    const choices = new Map(lists).set(id, {title: doc.title});
    const counts = new Map();
    const options = [...choices].sort(([a], [b]) => a.localeCompare(b)).map(([key, {title}]) => {
      const count = (counts.get(title) ?? 0) + 1;
      counts.set(title, count);
      return new Option(count === 1 ? title : title + ' (' + count + ')', key);
    });
    select.replaceChildren(...options);
    select.value = id;
    const done = doc.tasks.filter(task => task.done).length;
    find('progress').max = doc.tasks.length || 1;
    find('progress').value = done;
    find('.summary span').textContent = done + ' of ' + doc.tasks.length + ' complete';
    find('.empty').hidden = doc.tasks.length > 0;
    find('ul').replaceChildren(...doc.tasks.map((task, index) => {
      const li = document.createElement('li');
      const label = document.createElement('label');
      const box = document.createElement('input');
      box.type = 'checkbox';
      box.checked = task.done;
      box.dataset.index = index;
      label.append(box, document.createTextNode(task.text));
      const remove = document.createElement('button');
      remove.dataset.action = 'remove';
      remove.dataset.index = index;
      remove.setAttribute('aria-label', 'Remove ' + task.text);
      remove.textContent = '×';
      li.append(label, remove);
      return li;
    }));
  }

  // Only one interactive operation per window. A failed save leaves a visible
  // draft with its original conditional write and stable project identifier.
  async function run(work, focus) {
    if (!valid() || pending || paused) return;
    pending = true;
    controls();
    notify();
    message('Working…');
    try {
      const result = await work();
      check();
      message(result ?? 'Ready');
    } catch (error) {
      if (!valid()) return;
      const hint = error instanceof ListError ? error.message : ({
        403: 'Access unavailable. Check your session and storage allowance.',
        404: 'This item is unavailable. Refresh your lists.',
        409: draft ? 'List changed elsewhere. Save as a new list or discard your changes.'
                   : 'The file or list already exists or changed. Check My Files or refresh your lists.',
        429: 'Too many requests. Try again shortly.',
      })[error.status] ?? 'Could not finish. Check your connection and try again.';
      message(hint, true);
    } finally {
      pending = false;
      if (valid()) {
        render();
        controls();
        notify();
        if (focus && !draft) (find(focus) ?? input).focus();
      }
    }
  }

  async function load(selected) {
    const nextLists = new Map();
    let after = null;
    do {
      const page = await store.list(context.files, after);
      check();
      for (const item of page.projects) nextLists.set(item.id, item);
      after = page.next;
    } while (after);
    const id = nextLists.has(selected) ? selected : nextLists.keys().next().value;
    const item = id && await store.open(context.files, id, null);
    check();
    const doc = item && decodeList(item.data);
    lists.clear();
    for (const [key, value] of nextLists) lists.set(key, value);
    current = item && {...item, doc};
    draft = null;
    input.value = '';
    return current ? 'Saved privately' : 'No lists yet';
  }

  async function refresh(selected) {
    if (!await confirmDiscard()) return;
    check();
    context ??= await storage.workspaceFileContext();
    check();
    return load(selected);
  }

  async function save() {
    check();
    const item = await saveChange(store, context.files, draft, check);
    check();
    current = {...item, doc: draft.doc};
    lists.set(item.id, {title: item.title});
    draft = null;
    return 'Saved privately';
  }

  function change(doc, create = false) {
    const clean = normalize(doc);
    draft = {id: create ? crypto.randomUUID() : current.id, doc: clean,
      expectedRevision: create ? null : current.acceptedRevision};
    if (create) input.value = '';
    return save();
  }

  async function nameList(create) {
    if (create && !await confirmDiscard()) return;
    check();
    const title = await ui.prompt('List name', {
      title: create ? 'New list' : 'Rename list', value: create ? '' : current.doc.title,
      confirmLabel: create ? 'Create' : 'Rename', signal,
    });
    check();
    if (title !== null) return change({title: title.trim(), tasks: create ? [] : current.doc.tasks}, create);
  }

  async function importList() {
    if (!await confirmDiscard()) return;
    check();
    const picked = await storage.pickWorkspaceFile({extensions: [EXTENSION], signal});
    check();
    if (!picked) return;
    const path = filePath(picked);
    const version = await context.files.version(path);
    check();
    if (version.bytes > MAX_BYTES) throw new ListError('Choose a list up to 512 KiB.');
    const file = await context.files.read(path);
    check();
    if (version.sha256 !== file.sha256 || version.acceptedRevision !== file.acceptedRevision) {
      throw new ListError('The file changed during import. Choose it again.');
    }
    return change(decodeList(file.data), true);
  }

  async function copyList() {
    const folder = await storage.pickWorkspaceFile({foldersOnly: true, signal});
    check();
    if (!folder) return;
    const name = await ui.prompt('File name', {
      title: 'Save an independent copy', value: current.doc.title + EXTENSION, confirmLabel: 'Save', signal,
    });
    check();
    if (name === null) return;
    const path = filePath((folder === '/' ? '' : folder + '/') + fileName(name));
    // null is create-only. Keep editing the original catalog project.
    await context.files.write(path, encodeList(current.doc), null, {signal});
    return 'Saved a copy in My Files — ' + path;
  }

  async function download() {
    const {id, acceptedRevision} = current;
    const result = await context.files.request('project-export', {
      resource: RESOURCE, project: id, expectedRevision: acceptedRevision,
    }, null, true);
    check();
    if (result.acceptedRevision !== acceptedRevision) throw new ListError('Download revision mismatch.');
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob([result.data], {type: 'text/plain;charset=utf-8'}));
    link.download = 'checklist.txt';
    try { link.click(); }
    finally { setTimeout(() => URL.revokeObjectURL(link.href), 1000); }
    return 'Downloaded checklist.txt';
  }

  const actions = {
    new: () => nameList(true), rename: () => nameList(false),
    refresh: () => refresh(current?.id), reload: () => refresh(current?.id),
    retry: save, duplicate: () => change(draft.doc, true),
    import: importList, copy: copyList, download,
    remove: index => change({...current.doc, tasks: current.doc.tasks.filter((_, i) => i !== index)}),
  };
  element.addEventListener('click', event => {
    const button = event.target.closest('button[data-action]');
    if (!button || button.disabled) return;
    const {action, index} = button.dataset;
    run(() => actions[action](Number(index)), action === 'remove' ? 'button[data-index="' + index + '"]' : 'form input');
  }, {signal});
  window.addEventListener('beforeunload', event => {
    if (valid() && (dirty() || pending)) {
      event.preventDefault();
      event.returnValue = true;
    }
  }, {signal});
  input.addEventListener('input', notify, {signal});
  find('form').addEventListener('submit', event => {
    event.preventDefault();
    if (draft || !current) return;
    run(() => {
      const doc = normalize({...current.doc, tasks: [...current.doc.tasks, {text: input.value.trim(), done: false}]});
      input.value = '';
      return change(doc);
    }, 'form input');
  }, {signal});
  select.addEventListener('change', () => run(() => refresh(select.value), 'select'), {signal});
  find('ul').addEventListener('change', event => {
    const index = Number(event.target.dataset.index);
    run(() => {
      const doc = structuredClone(current.doc);
      doc.tasks[index].done = event.target.checked;
      return change(doc);
    }, 'input[data-index="' + index + '"]');
  }, {signal});

  return {
    element,
    ready: run(() => refresh()),
    focus() { (current ? input : find('[data-action=new]')).focus(); },
    inspect() { return {...snapshot(), id: current?.id, acceptedRevision: current?.acceptedRevision}; },
    requestClose() { return !pending && confirmDiscard(); },
    lifecycle: {
      snapshot,
      subscribe(listener) { listeners.add(listener); return () => listeners.delete(listener); },
      quiesce() {
        if (pending || paused) throw new ListError('Wait for the current action to finish.');
        paused = true;
        controls();
        return {release() { paused = false; if (valid()) controls(); }};
      },
    },
    dispose() {
      disposed = true;
      listeners.clear();
      lists.clear();
      element.replaceChildren();
      current = draft = context = null;
    },
  };
}
