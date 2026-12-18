// @ts-check
// 화면. 엔진이 주는 장면을 그리고, 고른 것을 엔진에 넘긴다. 게임 규칙은 여기 두지 않는다.
import { loadData } from '../data_files.js';
import { Game, 때of, 시각글 } from '../engine/game.js';

const SAVE = 'blackout.save';
const $ = (/** @type {string} */ s) => /** @type {HTMLElement} */ (document.querySelector(s));
const esc = (/** @type {string} */ s) => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c] || c);
const fmt = (/** @type {number} */ x) => String(Math.round(x * 10) / 10);

const D = await loadData(async p => (await fetch(`../${p}`)).json());
/** @type {Game} */
let G;
/** @type {{title:string, text:string[], deltas:string[]}[]} */
let history = [];

function start(fresh = false) {
  const saved = !fresh && localStorage.getItem(SAVE);
  if (saved) {
    const o = JSON.parse(saved);
    if (o.S?.판 === 1) { G = new Game(D, o.S); history = o.history || []; render(); return; }
  }
  G = Game.create(D, (Math.random() * 2 ** 31) | 0);
  history = [];
  render();
}
function save() { localStorage.setItem(SAVE, JSON.stringify({ S: G.S, history: history.slice(-30) })); }

/** @param {string} d */
function tone(d) {
  if (/^(추위|아픔|스트레스) \+|죽음|−[^0-9]|떠났다|→ (서운함|적의)/.test(d)) return 'bad';
  if (/^(추위|아픔|스트레스) −|^\+|→ (고마워함|같이 버팀|마셔도 됨|먹을 수 있음)|함께 지낸다/.test(d)) return 'good';
  if (/ −/.test(d)) return 'bad';
  if (/ \+/.test(d)) return 'good';
  return '';
}

function side() {
  const S = G.S, R = S.res;
  const place = G.places.get(S.place)?.이름 || S.place;
  const stat = (/** @type {string} */ k, /** @type {number} */ max) =>
    `<div class="stat"><div class="row"><span>${k}</span><span class="v">${S.st[k]} / ${max}</span></div><div class="meter">${Array.from({ length: max }, (_, i) => `<i class="${i < S.st[k] ? 'on' : ''}"></i>`).join('')}</div></div>`;
  const row = (/** @type {string} */ k, /** @type {string} */ v, dim = false) => `<div class="row${dim ? ' dim' : ''}"><span>${k}</span><span class="v">${v}</span></div>`;
  const days = (/** @type {number} */ x, /** @type {number} */ per) => `${fmt(x)}${x > 0 && x / per < 1 ? '' : ''}`;
  const items = Object.entries(S.items).map(([id, n]) => {
    const it = G.items.get(id), inst = S.inst[id];
    const extra = inst && inst.length ? ` (${inst.map(v => `${Math.round(v)}%`).join(', ')})` : '';
    return `<span>${esc(it.이름)}${n > 1 ? ` ${n}` : ''}${extra}</span>`;
  }).join('');
  const abil = G.abilities(true);
  const withs = S.with.map(x => G.npcs.get(x).이름).join(', ');
  const rels = Object.entries(S.rel).filter(([k]) => !S.gone.includes(k)).map(([k, v]) => `<span>${esc(G.npcs.get(k)?.이름 || k)}: ${v}</span>`).join('');
  $('#side').innerHTML = `
    <h1>불이 꺼진 겨울</h1>
    <div class="clock">${S.day}일차 · ${시각글(S.min)}</div>
    <div class="dim">${때of(S.min)} · ${esc(place)} · ${G.w('날씨')}, ${G.w('기온')}</div>
    <h2>몸</h2>${stat('추위', 3)}${stat('아픔', 3)}${stat('스트레스', 2)}
    <h2>물 (하루 2L)</h2>
    ${row('마셔도 됨', `${fmt(R.물['마셔도 됨'])}L · ${fmt(R.물['마셔도 됨'] / 2)}일분`)}
    ${row('끓여야 함', `${fmt(R.물['끓여야 함'])}L`, R.물['끓여야 함'] === 0)}
    ${row('생활용', `${fmt(R.물.생활용)}L`, R.물.생활용 === 0)}
    ${row('담을 데', `${fmt(G.capacity())}L 들고 다님 · ${fmt(G.storage())}L 쌓아 둠`, true)}
    <h2>먹을 것 (하루 1일분)</h2>
    ${row('먹을 수 있음', `${fmt(G.total('먹을 것', ''))}일분`)}
    ${row('익혀야 함', `${fmt(R.먹을것['익혀야 함'])}일분`, R.먹을것['익혀야 함'] === 0)}
    <h2>연료</h2>
    ${row('가스', `${fmt(R.연료.가스)}시간`, R.연료.가스 === 0)}
    ${row('땔감', `${fmt(R.연료.땔감)}시간`, R.연료.땔감 === 0)}
    ${R.현금 ? `<h2>현금</h2>${row('', `${Math.round(R.현금).toLocaleString('ko-KR')}원`)}` : ''}
    <h2>가진 것</h2><div class="tags">${items || '<span class="dim">아직 모른다</span>'}</div>
    ${abil.size ? `<h2>할 줄 아는 것</h2><div class="tags">${[...abil].map(a => `<span>${esc(a)}</span>`).join('')}</div>` : ''}
    ${withs ? `<h2>함께</h2><div>${esc(withs)}</div>` : ''}
    ${rels ? `<h2>아는 사람</h2><div class="tags">${rels}</div>` : ''}
    <div class="tools"><button id="restart">새 판</button></div>`;
  $('#restart').onclick = () => { if (confirm('지금 판을 버리고 새로 시작할까요?')) { localStorage.removeItem(SAVE); start(true); } };
}

function render() {
  side();
  const sc = G.scene();
  $('#log').innerHTML = history.slice(-6).map(h => `<div class="entry"><b>${esc(h.title || '')}</b> ${h.text.map(esc).join(' ')} ${h.deltas.length ? `<span class="dim">(${h.deltas.map(esc).join(', ')})</span>` : ''}</div>`).join('');
  $('#scene').innerHTML = `
    <h3>${esc(sc.title || '')}</h3>
    ${sc.text.filter(Boolean).map(t => `<p>${esc(t)}</p>`).join('')}
    ${sc.deltas.length ? `<div class="deltas">${sc.deltas.map(d => `<span class="${tone(d)}">${esc(d)}</span>`).join('')}</div>` : ''}
    <div class="choices">${sc.choices.map((c, i) => `<button data-i="${i}" ${c.enabled ? '' : 'disabled'}><span>${esc(c.label)}</span>${c.hint ? `<small>${esc(c.hint)}</small>` : ''}</button>`).join('')}</div>`;
  $('#scene').querySelectorAll('button').forEach(b => b.addEventListener('click', () => {
    const i = Number(/** @type {HTMLElement} */ (b).dataset.i);
    if (sc.kind === 'ending') { localStorage.removeItem(SAVE); start(true); return; }
    if (sc.kind === 'event' || sc.kind === 'result') history.push({ title: sc.title, text: sc.kind === 'result' ? sc.text : [`→ ${sc.choices[i].label}`], deltas: sc.deltas });
    G.choose(i);
    save();
    render();
    window.scrollTo({ top: 0 });
  }));
}

start();
