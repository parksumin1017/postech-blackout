import { loadData } from '../data_files.js';
import { Game } from '../engine/game.js';
import { readJson } from '../../tools/autoplay.mjs';
const D = await loadData(readJson);
for (const day of [0, 1]) {
const G = Game.create(D, 3);
G.S.queue = []; G.S.result = null; G.S.ui = 'hub'; G.S.place = 'D-01'; G.S.day = day; G.S.min = 9 * 60; G.S.sched = G.S.sched.filter(x => x.day > 1);
let sc = G.scene(); console.log(day, sc.kind, sc.title, sc.choices.map(c => c.label).join('|'));
const i = sc.choices.findIndex(c => c.label.includes('GS25'));
G.choose(i); sc = G.scene(); console.log(' ->', sc.kind, sc.title, sc.text.join(' ').slice(0, 80), sc.choices.map(c => c.label + (c.enabled ? '' : '(x)')).join('|'));
}
