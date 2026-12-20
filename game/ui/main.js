// @ts-check
// 화면. 엔진이 주는 장면을 그리고, 고른 것을 엔진에 넘긴다. 게임 규칙은 여기 두지 않는다.
import { loadData } from '../data_files.js';
import { Game, START_INTROS, 때of, 시각글 } from '../engine/game.js';

const SAVE = 'blackout.save';
const $ = (/** @type {string} */ s) => /** @type {HTMLElement} */ (document.querySelector(s));
const esc = (/** @type {string} */ s) => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c] || c);
const fmt = (/** @type {number} */ x) => String(Math.round(x * 10) / 10);

const D = await loadData(async p => (await fetch(`../${p}`, { cache: 'no-cache' })).json());
/** @type {Game} */
let G;
/** @type {{title:string, text:string[], deltas:string[]}[]} */
let history = [];
let logOpen = false;
let sheetOpen = false;

function setSheet(/** @type {boolean} */ open) {
  sheetOpen = open;
  document.body.classList.toggle('sheet-open', open);
  const bd = $('#sheet-backdrop');
  if (bd) bd.hidden = !open;
  const bar = $('#mobile-bar');
  if (bar) {
    bar.setAttribute('aria-expanded', String(open));
    const btn = bar.querySelector('.mb-btn');
    if (btn) btn.textContent = open ? '닫기 ▼' : '상태 ▲';
  }
}

function loadSave() {
  try { const o = JSON.parse(localStorage.getItem(SAVE) || 'null'); return o?.S?.판 === 1 && !o.S.end ? o : null; } catch { return null; }
}
function show(/** @type {'title'|'app'} */ which) {
  if (which !== 'app') setSheet(false);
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
    </div>
    <div class="foot">베타</div></div>`;
  $('#title').querySelectorAll('button').forEach(b => b.addEventListener('click', () => {
    const a = /** @type {HTMLElement} */ (b).dataset.a;
    if (a === 'cont' && o) { G = new Game(D, o.S); history = o.history || []; show('app'); render(); return; }
    if (a === 'new') { if (o && !confirm('지금 판을 지우고 새로 시작할까요?')) return; localStorage.removeItem(SAVE); intro(); }
  }));
  show('title');
}

/** 시작 소개 */
function intro() {
  const nextGame = Game.create(D, (Math.random() * 2 ** 31) | 0);
  const startPlace = nextGame.S.startPlace || 'DM-09';
  const startName = D.places.장소.find((/** @type {any} */ p) => p.id === startPlace)?.이름 || startPlace;
  const paras = START_INTROS[/** @type {keyof typeof START_INTROS} */ (startPlace)] || START_INTROS['DM-09'];
  $('#title').innerHTML = `<div class="box intro"><div class="start-loc">시작 위치 · ${esc(startName)}</div>${paras.map((p, i) => `<p style="animation-delay:${0.2 + i * 1.1}s">${esc(p)}</p>`).join('')}
    <div class="menu" style="animation-delay:${0.4 + paras.length * 1.1}s; opacity:0; animation-fill-mode:forwards"><button data-a="go"><span>시작한다</span></button></div></div>`;
  $('#title').querySelector('button')?.addEventListener('click', () => {
    G = nextGame;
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

/** @param {any} [sc] */
function side(sc) {
  const S = G.S, R = S.res;
  const clk = sc?.clock || { day: S.day, min: S.min, phase: 때of(S.min) };
  const place = G.places.get(S.place)?.이름 || S.place;
  const stat = (/** @type {string} */ k, /** @type {number} */ max) =>
    `<div class="stat"><div class="row"><span>${k}</span><span class="v">${S.st[k]} / ${max}</span></div><div class="meter">${Array.from({ length: max }, (_, i) => `<i class="${i < S.st[k] ? 'on' : ''}"></i>`).join('')}</div></div>`;
  const row = (/** @type {string} */ k, /** @type {string} */ v, dim = false) => `<div class="row${dim ? ' dim' : ''}"><span>${k}</span><span class="v">${v}</span></div>`;
  const items = Object.entries(S.items).map(([id, n]) => {
    const it = G.items.get(id), inst = S.inst[id];
    const unit = it.개체 ? Object.values(it.개체)[0]?.단위 || '%' : '%';
    const extra = inst && inst.length ? ` (${inst.map(v => `${Math.round(v)}${unit}`).join(', ')})` : '';
    const tipParts = [];
    if (it.설명) tipParts.push(it.설명);
    if (it.쓰임?.용기) tipParts.push(`용량 ${it.쓰임.용기}L${it.쓰임.둠 ? ' (방 보관)' : ''}`);
    const tip = tipParts.length ? ` title="${esc(tipParts.join(' · '))}"` : '';
    return `<span class="item"${tip}>${esc(it.이름)}${n > 1 ? ` ${n}` : ''}${extra}</span>`;
  }).join('');
  const 물합 = (/** @type {Record<string,number>} */ p) => p['마셔도 됨'] + p['끓여야 함'] + p.생활용;
  // 물마다 휴대량과 방 보관량을 나눠 보인다
  const water = (/** @type {string} */ k, days = false) => {
    const c = R.물[k], h = R.방물[k], all = c + h;
    const parts = [c > 0 ? `휴대 ${fmt(c)}L` : '', h > 0 ? `방 ${fmt(h)}L` : ''].filter(Boolean).join(' · ');
    return row(k, `${parts || '0L'}${days && all > 0 ? ` · ${fmt(all / 2)}일분` : ''}`, all === 0);
  };
  const abilLabel = (/** @type {string} */ a) => ({ '시내 길': '포항 시내 지리', '캠퍼스 안쪽': '캠퍼스 내부 지리' }[a] || a);
  const abil = new Set(S.abil);
  const withs = S.with.map(x => { const n = G.npcs.get(x); return `${n.이름}${n.능력?.length ? ` (${n.능력.map(abilLabel).join(', ')})` : ''}`; }).join(', ');
  const rels = Object.entries(S.rel).filter(([k]) => !S.gone.includes(k)).map(([k, v]) => `<span>${esc(G.npcs.get(k)?.이름 || k)}: ${v}</span>`).join('');
  $('#side').innerHTML = `
    <div class="sheet-handle" aria-hidden="true"></div>
    <h1>불이 꺼진 겨울</h1>
    <div class="clock">${clk.day}일차 · ${시각글(clk.min)}</div>
    <div class="dim">${clk.phase} · ${esc(place)} · ${G.w('날씨')}, ${G.w('기온')}</div>
    <h2>몸</h2>${stat('추위', 3)}${stat('아픔', 3)}${stat('스트레스', 2)}
    ${S.day >= 1 ? row('오늘 기운', G.energyLabel(), (S.energy ?? 5) <= 1) : ''}
    ${G.S.sum && G.S.sum.평판 !== '모름' ? `<h2>평판</h2>${row('', G.S.sum.평판)}` : ''}
    <h2>물 (하루 2L)</h2>
    ${water('마셔도 됨', true)}
    ${water('끓여야 함')}
    ${water('생활용')}
    ${row('휴대 용기', `${fmt(G.carried())} / ${fmt(G.capacity())}L`, G.capacity() === 0)}
    ${row('방에 둔 용기', `${fmt(물합(R.방물))} / ${fmt(G.homeCap())}L`, G.homeCap() === 0)}
    <h2>먹을 것</h2>
    ${row('먹을 수 있음', `${fmt(G.total('먹을 것', ''))}일분`)}
    ${row('익혀야 함', `${fmt(R.먹을것['익혀야 함'])}일분`, R.먹을것['익혀야 함'] === 0)}
    <h2>연료</h2>
    ${row('가스', `${fmt(R.연료.가스)}시간`, R.연료.가스 === 0)}
    ${row('땔감', `${fmt(R.연료.땔감)}시간`, R.연료.땔감 === 0)}
    ${R.연료.에탄올 || G.hasStove() ? row('에탄올', `${fmt(R.연료.에탄올)}L`, R.연료.에탄올 === 0) : ''}
    ${R.현금 ? `<h2>현금</h2>${row('', `${Math.round(R.현금).toLocaleString('ko-KR')}원`)}` : ''}
    <h2>가진 것</h2><div class="tags">${items || '<span class="dim">아직 모른다</span>'}</div>
    ${abil.size ? `<h2>특기와 지식</h2><div class="tags">${[...abil].map(a => `<span class="abil">${esc(abilLabel(a))}</span>`).join('')}</div>` : ''}
    ${withs ? `<h2>함께</h2><div>${esc(withs)}</div>` : ''}
    ${rels ? `<h2>아는 사람</h2><div class="tags">${rels}</div>` : ''}
    <div class="tools"><button id="restart">처음 화면</button></div>`;
  $('#restart').onclick = () => { save(); title(); };
  const bar = $('#mobile-bar');
  if (bar) {
    const drinkAll = R.물['마셔도 됨'] + R.방물['마셔도 됨'];
    const foodAll = G.total('먹을 것', '');
    const warns = [];
    if (S.st.추위 >= 2) warns.push(`추위 ${S.st.추위}/3`);
    if (S.st.아픔 >= 2) warns.push(`아픔 ${S.st.아픔}/3`);
    if (S.st.스트레스 >= 2) warns.push(`스트레스 ${S.st.스트레스}/2`);
    bar.innerHTML = `
      <div class="mb-left">
        <div class="mb-main"><span class="mb-time">${clk.day}일차 ${시각글(clk.min)}</span><span class="mb-place">${esc(place)}</span></div>
        <div class="mb-sub"><span>물 ${fmt(drinkAll)}L</span><span>식량 ${fmt(foodAll)}일분</span>${warns.length ? `<span class="warn">${esc(warns.join(' · '))}</span>` : ''}</div>
      </div>
      <span class="mb-btn">${sheetOpen ? '닫기 ▼' : '상태 ▲'}</span>`;
  }
}

function renderChoices(sc) {
  return `<div class="choices" style="animation-delay:${0.15 * sc.text.length}s">${sc.choices.map((/** @type {any} */ c, /** @type {number} */ i) => `<button data-i="${i}" ${c.enabled ? '' : 'disabled'}><span><span class="n">${i < 9 ? i + 1 : ''}</span>${esc(c.label)}</span>${c.hint ? `<small>${esc(c.hint)}</small>` : ''}</button>`).join('')}</div>`;
}

function render() {
  const sc = G.scene();
  side(sc);
  // 지난 일은 접어 둔다. 펼치면 정해진 높이 안에서 스크롤되고, 본문은 늘 같은 자리에 있다
  const entry = (/** @type {any} */ h) => `<div class="entry"><b>${esc(h.title || '')}</b> ${h.text.map(esc).join(' ')} ${h.deltas.length ? `<span class="dim">(${h.deltas.map(esc).join(', ')})</span>` : ''}</div>`;
  const last = history[history.length - 1];
  const isEnding = sc.kind === 'ending';
  $('#log').hidden = isEnding || !history.length;
  $('#log').innerHTML = !isEnding && history.length ? `<details ${logOpen ? 'open' : ''}>
    <summary><span class="lbl">지난 일 ${history.length}</span><span class="peek">${esc(last.title || '')}: ${esc(last.text.join(' '))}</span></summary>
    <div class="entries">${history.map(entry).join('')}</div></details>` : '';
  const det = /** @type {HTMLDetailsElement|null} */ ($('#log details'));
  if (det) {
    const box = /** @type {HTMLElement} */ (det.querySelector('.entries'));
    box.scrollTop = box.scrollHeight;
    det.addEventListener('toggle', () => { logOpen = det.open; if (det.open) box.scrollTop = box.scrollHeight; });
  }
  if (isEnding) {
    const end = sc.ending || { tag: 'ENDING', tone: 'leave', summary: [] };
    $('#scene').innerHTML = `
      <div class="ending-card ending-${esc(end.tone)}">
        <div class="ending-tag">${esc(end.tag)}</div>
        <h2 class="ending-title">${esc(sc.title || '끝')}</h2>
        <div class="ending-rule" aria-hidden="true"></div>
        <div class="ending-body">
          ${sc.text.filter(Boolean).map((/** @type {string} */ t) => `<p>${esc(t)}</p>`).join('')}
        </div>
        ${end.summary?.length ? `<dl class="ending-summary">${end.summary.map((/** @type {any} */ r) => `<div><dt>${esc(r.k)}</dt><dd>${esc(r.v)}</dd></div>`).join('')}</dl>` : ''}
        <div class="ending-fin" aria-hidden="true">— 끝 —</div>
        <div class="ending-actions">
          <button data-i="0">${esc(sc.choices[0]?.label || '처음 화면으로 돌아간다')}</button>
        </div>
      </div>`;
  } else {
    $('#scene').innerHTML = `
      <div class="scene-head"><h3>${esc(sc.title || '')}</h3>${sc.page ? `<span class="page">${esc(sc.page)}</span>` : ''}</div>
      ${sc.text.filter(Boolean).map((/** @type {string} */ t) => `<p>${esc(t)}</p>`).join('')}
      ${sc.quote ? `<blockquote class="quote">${esc(sc.quote)}</blockquote>` : ''}
      ${sc.deltas.length ? `<div class="deltas">${sc.deltas.map((/** @type {string} */ d) => `<span class="${tone(d)}">${esc(d)}</span>`).join('')}</div>` : ''}
      ${renderChoices(sc)}`;
  }
  $('#scene').querySelectorAll('p').forEach((p, i) => { /** @type {HTMLElement} */ (p).style.animationDelay = `${i * 0.12}s`; });
  $('#scene').querySelectorAll('button').forEach(b => b.addEventListener('click', () => {
    const i = Number(/** @type {HTMLElement} */ (b).dataset.i);
    if (sc.kind === 'ending') { localStorage.removeItem(SAVE); title(); return; }
    if ((sc.kind === 'event' || sc.kind === 'result') && !(sc.kind === 'event' && sc.choices[i].label === '계속' && !sc.deltas.length)) history.push({ title: sc.title, text: sc.kind === 'result' ? [...sc.text, ...(sc.quote ? [sc.quote] : [])] : [`→ ${sc.choices[i].label}`], deltas: sc.deltas });
    G.choose(i);
    save();
    render();
    window.scrollTo({ top: 0 });
  }));
}

$('#mobile-bar')?.addEventListener('click', () => setSheet(!sheetOpen));
$('#mobile-bar')?.addEventListener('keydown', ev => {
  if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); setSheet(!sheetOpen); }
});
$('#sheet-backdrop')?.addEventListener('click', () => setSheet(false));

document.addEventListener('keydown', ev => {
  if ($('#app').hidden || ev.ctrlKey || ev.metaKey || ev.altKey) return;
  if (ev.key === 'Escape' && sheetOpen) { setSheet(false); return; }
  if (ev.key === 'Enter') {
    const btns = $('#scene').querySelectorAll('button');
    if (btns.length === 1) { ev.preventDefault(); /** @type {HTMLButtonElement} */ (btns[0]).click(); }
    return;
  }
  const n = Number(ev.key);
  if (n >= 1 && n <= 9) /** @type {HTMLButtonElement|undefined} */ ($('#scene').querySelectorAll('.choices button')[n - 1])?.click();
});

title();
