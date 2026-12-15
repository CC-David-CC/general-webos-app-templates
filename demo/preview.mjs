import {mount} from '/webos/index.mjs';
import {localHost} from '/webos/binary-studio.mjs';
const view = mount(await localHost());
document.querySelector('main').append(view.element);
await view.ready;
view.focus();
