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
let logOpen = false;

function loadSave() {
  try { const o = JSON.parse(localStorage.getItem(SAVE) || 'null'); return o?.S?.판 === 1 && !o.S.end ? o : null; } catch { return null; }
}
function show(/** @type {'title'|'app'} */ which) {
  $('#title').hidden = which !== 'title';
  $('#app').hidden = which !== 'app';
  window.scrollTo({ top: 0 });
}

/** 준비 화면 */
function title() {
  const o = loadSave();
  const where = o ? `${o.S.day}일차, ${D.places.장소.find((/** @type {any} */ p) => p.id === o.S.place)?.이름 || ''}` : '';
  $('#title').innerHTML = `<div class="box">
    <h1>불이 꺼진 겨울</h1>
    <div class="sub">포항, 1월. 불이 꺼진 캠퍼스에서 봄까지.</div>
    <div class="menu">
      ${o ? `<button data-a="cont"><span>이어 하기</span><small>${esc(where)}</small></button>` : ''}
      <button data-a="new"><span>새로 시작</span><small>${o ? '지금 판은 지워진다' : ''}</small></button>
      <button data-a="help"><span>어떻게 하나요</span></button>
    </div>
    <div class="help" hidden>
      <p>선택지를 골라 하루를 보낸다. 장소를 옮기고, 무언가를 하면 시간이 흐른다. 해가 지면 어디서 잘지 고른다.</p>
      <p>물과 먹을 것은 밤마다 줄어든다. 추위, 아픔, 스트레스는 수가 클수록 나쁘다. 아픔이 끝까지 차면 죽는다.</p>
      <p>무엇이 쓸모 있는지는 게임이 먼저 알려 주지 않는다. 아는 만큼 산다.</p>
      <p>숫자 키(1~9)로도 고를 수 있다. 저장은 이 브라우저에 저절로 된다.</p>
    </div>
    <div class="foot">시제품</div></div>`;
  $('#title').querySelectorAll('button').forEach(b => b.addEventListener('click', () => {
    const a = /** @type {HTMLElement} */ (b).dataset.a;
    if (a === 'help') { const h = /** @type {HTMLElement} */ ($('#title .help')); h.hidden = !h.hidden; return; }
    if (a === 'cont' && o) { G = new Game(D, o.S); history = o.history || []; show('app'); render(); return; }
    if (a === 'new') { if (o && !confirm('지금 판을 지우고 새로 시작할까요?')) return; localStorage.removeItem(SAVE); intro(); }
  }));
  show('title');
}

/** 시작 소개 */
function intro() {
  const paras = [
    '포스텍 학부 2학년. 겨울방학이지만 연구참여 때문에 기숙사 9동 4층에 남아 있다. 룸메이트는 짐을 빼고 집에 내려갔다.',
    '방학의 캠퍼스는 조용하다. 따뜻한 방, 지곡회관 밥, 연구실을 오가는 날들. 이번 겨울도 그렇게 지나갈 줄 알았다.',
  ];
  $('#title').innerHTML = `<div class="box intro">${paras.map((p, i) => `<p style="animation-delay:${0.2 + i * 1.4}s">${esc(p)}</p>`).join('')}
    <div class="menu" style="animation-delay:${0.4 + paras.length * 1.4}s; opacity:0; animation-fill-mode:forwards"><button data-a="go"><span>시작한다</span></button></div></div>`;
  $('#title').querySelector('button')?.addEventListener('click', () => {
    G = Game.create(D, (Math.random() * 2 ** 31) | 0);
    history = [];
    save();
    show('app');
    render();
  });
  show('title');
}

function save() { localStorage.setItem(SAVE, JSON.stringify({ S: G.S, history: history.slice(-60) })); }

/** @param {string} d */
function tone(d) {
  // 물건과 능력은 좋고 나쁨이 아니라 종류로 칠한다
  const m = /^([+−])(.+?)(?: \d+)?$/.exec(d);
  if (m && G.D.registry.능력.some((/** @type {any} */ a) => a.id === m[2])) return 'abil';
  if (m && [...G.items.values()].some(it => it.이름 === m[2])) return m[1] === '−' ? 'item lost' : 'item';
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
    return `<span class="item">${esc(it.이름)}${n > 1 ? ` ${n}` : ''}${extra}</span>`;
  }).join('');
  const 물합 = (/** @type {Record<string,number>} */ p) => p['마셔도 됨'] + p['끓여야 함'] + p.생활용;
  // 물마다 들고 있는 양과 방에 둔 양을 나눠 보인다
  const water = (/** @type {string} */ k, days = false) => {
    const c = R.물[k], h = R.방물[k], all = c + h;
    const parts = [c > 0 ? `들고 ${fmt(c)}` : '', h > 0 ? `방 ${fmt(h)}` : ''].filter(Boolean).join(' · ');
    return row(k, `${parts || '0'}L${days && all > 0 ? ` · ${fmt(all / 2)}일분` : ''}`, all === 0);
  };
  const abil = new Set(S.abil);
  const withs = S.with.map(x => { const n = G.npcs.get(x); return `${n.이름}${n.능력?.length ? ` (${n.능력.join(', ')})` : ''}`; }).join(', ');
  const rels = Object.entries(S.rel).filter(([k]) => !S.gone.includes(k)).map(([k, v]) => `<span>${esc(G.npcs.get(k)?.이름 || k)}: ${v}</span>`).join('');
  $('#side').innerHTML = `
    <h1>불이 꺼진 겨울</h1>
    <div class="clock">${S.day}일차 · ${시각글(S.min)}</div>
    <div class="dim">${때of(S.min)} · ${esc(place)} · ${G.w('날씨')}, ${G.w('기온')}</div>
    <h2>몸</h2>${stat('추위', 3)}${stat('아픔', 3)}${stat('스트레스', 2)}
    ${G.S.sum && G.S.sum.평판 !== '모름' ? `<h2>평판</h2>${row('', G.S.sum.평판)}` : ''}
    <h2>물 (하루 2L)</h2>
    ${water('마셔도 됨', true)}
    ${water('끓여야 함')}
    ${water('생활용')}
    ${row('들고 다니는 그릇', `${fmt(G.carried())} / ${fmt(G.capacity())}L`, G.capacity() === 0)}
    ${row('방에 둔 그릇', `${fmt(물합(R.방물))} / ${fmt(G.homeCap())}L`, G.homeCap() === 0)}
    <h2>먹을 것 (하루 1일분)</h2>
    ${row('먹을 수 있음', `${fmt(G.total('먹을 것', ''))}일분`)}
    ${row('익혀야 함', `${fmt(R.먹을것['익혀야 함'])}일분`, R.먹을것['익혀야 함'] === 0)}
    <h2>연료</h2>
    ${row('가스', `${fmt(R.연료.가스)}시간`, R.연료.가스 === 0)}
    ${row('땔감', `${fmt(R.연료.땔감)}시간`, R.연료.땔감 === 0)}
    ${R.연료.에탄올 || G.hasStove() ? row('에탄올', `${fmt(R.연료.에탄올)}L`, R.연료.에탄올 === 0) : ''}
    ${R.현금 ? `<h2>현금</h2>${row('', `${Math.round(R.현금).toLocaleString('ko-KR')}원`)}` : ''}
    <h2>가진 것</h2><div class="tags">${items || '<span class="dim">아직 모른다</span>'}</div>
    ${abil.size ? `<h2>할 줄 아는 것</h2><div class="tags">${[...abil].map(a => `<span class="abil">${esc(a)}</span>`).join('')}</div>` : ''}
    ${withs ? `<h2>함께</h2><div>${esc(withs)}</div>` : ''}
    ${rels ? `<h2>아는 사람</h2><div class="tags">${rels}</div>` : ''}
    <div class="tools"><button id="restart">처음 화면</button></div>`;
  $('#restart').onclick = () => { save(); title(); };
}

function render() {
  side();
  const sc = G.scene();
  // 지난 일은 접어 둔다. 펼치면 정해진 높이 안에서 스크롤되고, 본문은 늘 같은 자리에 있다
  const entry = (/** @type {any} */ h) => `<div class="entry"><b>${esc(h.title || '')}</b> ${h.text.map(esc).join(' ')} ${h.deltas.length ? `<span class="dim">(${h.deltas.map(esc).join(', ')})</span>` : ''}</div>`;
  const last = history[history.length - 1];
  $('#log').hidden = !history.length;
  $('#log').innerHTML = history.length ? `<details ${logOpen ? 'open' : ''}>
    <summary><span class="lbl">지난 일 ${history.length}</span><span class="peek">${esc(last.title || '')}: ${esc(last.text.join(' '))}</span></summary>
    <div class="entries">${history.map(entry).join('')}</div></details>` : '';
  const det = /** @type {HTMLDetailsElement|null} */ ($('#log details'));
  if (det) {
    const box = /** @type {HTMLElement} */ (det.querySelector('.entries'));
    box.scrollTop = box.scrollHeight;
    det.addEventListener('toggle', () => { logOpen = det.open; if (det.open) box.scrollTop = box.scrollHeight; });
  }
  $('#scene').innerHTML = `
    <h3>${esc(sc.title || '')}</h3>
    ${sc.text.filter(Boolean).map(t => `<p>${esc(t)}</p>`).join('')}
    ${sc.deltas.length ? `<div class="deltas">${sc.deltas.map(d => `<span class="${tone(d)}">${esc(d)}</span>`).join('')}</div>` : ''}
    <div class="choices" style="animation-delay:${0.15 * sc.text.length}s">${sc.choices.map((c, i) => `<button data-i="${i}" ${c.enabled ? '' : 'disabled'}><span><span class="n">${i < 9 ? i + 1 : ''}</span>${esc(c.label)}</span>${c.hint ? `<small>${esc(c.hint)}</small>` : ''}</button>`).join('')}</div>`;
  $('#scene').querySelectorAll('p').forEach((p, i) => { /** @type {HTMLElement} */ (p).style.animationDelay = `${i * 0.15}s`; });
  $('#scene').querySelectorAll('button').forEach(b => b.addEventListener('click', () => {
    const i = Number(/** @type {HTMLElement} */ (b).dataset.i);
    if (sc.kind === 'ending') { localStorage.removeItem(SAVE); title(); return; }
    if ((sc.kind === 'event' || sc.kind === 'result') && !(sc.kind === 'event' && sc.choices[i].label === '계속' && !sc.deltas.length)) history.push({ title: sc.title, text: sc.kind === 'result' ? sc.text : [`→ ${sc.choices[i].label}`], deltas: sc.deltas });
    G.choose(i);
    save();
    render();
    window.scrollTo({ top: 0 });
  }));
}

document.addEventListener('keydown', ev => {
  if ($('#app').hidden || ev.ctrlKey || ev.metaKey || ev.altKey) return;
  const n = Number(ev.key);
  if (n >= 1 && n <= 9) /** @type {HTMLButtonElement|undefined} */ ($('#scene').querySelectorAll('.choices button')[n - 1])?.click();
});

title();
