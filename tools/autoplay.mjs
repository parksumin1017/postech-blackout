// 자동 플레이: 0~75일을 사람 없이 끝까지 돌리고 표를 낸다 (개발.md 1절).
// 입력: data/*.json. 출력: 표준 출력에 표.
// 사용법: node tools/autoplay.mjs [판 수=200] [방식=careful|random]
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { loadData } from '../game/data_files.js';
import { Game, AXES } from '../game/engine/game.js';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
export const readJson = async (/** @type {string} */ p) => JSON.parse(await readFile(join(root, p), 'utf-8'));

/** 아끼는 방식: 할 수 있는 일 중 지금 모자란 것을 채우는 행동을 고른다 */
export function pickCareful(G, sc) {
  const S = G.S, ok = sc.choices.map((c, i) => ({ c, i })).filter(x => x.c.enabled);
  const want = [];
  // 물은 들고 있는 것과 방에 둔 것을 합쳐 본다
  const W = (/** @type {string} */ k) => S.res.물[k] + S.res.방물[k];
  const drink = W('마셔도 됨'), raw = W('끓여야 함');
  const food = G.total('먹을 것', ''), rice = G.total('먹을 것', '익혀야 함');
  const has = (s) => ok.find(x => x.c.label.includes(s));
  const nextPage = () => ok.find(x => x.c.id === '@page:next');
  const pickId = (id) => ok.find(x => x.c.id === id)?.i ?? nextPage()?.i;
  if (sc.kind === 'event' || sc.kind === 'result') {
    const bad = ['같이 간다', '못 본 척', '그만둔다', '나간다', '버린다', '돌아간다', '그냥 둔다', '버틴다', '가장자리', '곧 다시', '두고 간다', '뛰어들어', '탄다', '집으로 간다', '다른 선택지', '처음 선택지'];
    const good = ok.filter(x => !bad.some(b => x.c.label.includes(b)));
    return (good[Math.floor(Math.random() * good.length)] || ok[0]).i;
  }
  if (sc.kind === 'move') {
    const target = S._goal && G.hasActivityToday(S._goal) ? S._goal : null;
    if (!target) S._goal = null;
    const t = ok.find(x => x.c.id === target);
    if (t) return t.i;
    if (target) {
      if (S.ui === 'move:local') {
        if (target === S.place) return pickId('') ?? ok[0].i;
        const near = G.nearbyPlaces(S.place);
        if (near.some(x => x.p.id === target)) return pickId(target) ?? ok[0].i;
        const curD = G.map.route(S.place, target)?.minutes ?? 999;
        let best = null, bestD = curD;
        for (const x of near) {
          const d = G.map.route(x.p.id, target)?.minutes ?? 999;
          if (d < bestD) { bestD = d; best = x.p.id; }
        }
        if (best) return pickId(best) ?? ok[0].i;
        return pickId('@move') ?? ok[ok.length - 1].i;
      }
      if (G.nearbyPlaces(S.place).some(x => x.p.id === target)) return pickId('@local') ?? ok[0].i;
      const curAx = G.places.get(S.place)?.구역 || '지곡';
      const tgtAx = G.places.get(target)?.구역 || '지곡';
      if (curAx === tgtAx) return pickId('@local') ?? ok[0].i;
      const q = [[curAx]], seen = new Set([curAx]);
      let nextAx = null;
      while (q.length) {
        const path = q.shift(), u = path[path.length - 1];
        if (u === tgtAx) { nextAx = path[1]; break; }
        for (const v of (AXES[u]?.adj || [])) if (!seen.has(v)) { seen.add(v); q.push([...path, v]); }
      }
      const hopId = nextAx && AXES[nextAx]?.hub;
      if (hopId) return pickId(hopId) ?? ok[0].i;
    }
    return pickId('') ?? ok[ok.length - 1].i;
  }
  // 거점 및 2단계 서브메뉴
  const inSub = typeof S.ui === 'string' && S.ui.startsWith('group:');
  const back = () => pickId('@back') ?? ok[0].i;
  const grp = (/** @type {string} */ k) => ok.find(x => x.c.id === `@group:${k}`);
  const groups = G.hubGroups();
  const hasIn = (/** @type {string} */ k, /** @type {(c:any)=>boolean} */ fn) => groups[k]?.list.some(c => c.enabled && fn(c));
  const exhausted = S.day >= 1 && (S.energy ?? 5) <= 0;
  if (exhausted) {
    const sleep = ok.find(x => x.c.id === '@sleep'); if (sleep) return sleep.i;
    if (!inSub && hasIn('rest', c => c.id === '@sleep')) return pickId('@group:rest') ?? pickId('@sleep') ?? ok[0].i;
    if (inSub && S.ui === 'group:rest' && nextPage()) return nextPage().i;
    const home = ok.find(x => x.c.id === '@home'); if (home) return home.i;
    if (!inSub && S.place !== S.home && nextPage()) return nextPage().i;
    const rest = ok.find(x => x.c.id === '@rest'); if (rest) return rest.i;
    if (!inSub && hasIn('rest', c => c.id === '@rest')) return pickId('@group:rest') ?? ok[0].i;
    if (inSub) return back();
  }
  const order = [];
  if (S.st.아픔 >= 1) order.push('해열진통제', '구급함', '파스');
  if (raw >= 1 && drink < 6) order.push('물을 끓인다');
  if (rice >= 1 && food < 2) order.push('쌀을 익힌다');
  const can = has('말통'); if (can) return can.i;
  const look = ok.find(x => String(x.c.id || '').startsWith('look.') || (x.c.label.includes('정수기') && G.freeRoom() >= 0.5));
  if (look) return look.i;
  if (!inSub) {
    if (grp('room') && hasIn('room', c => String(c.id).startsWith('look.'))) return grp('room').i;
    if (grp('dorm') && hasIn('dorm', c => String(c.id).startsWith('look.') || (c.label.includes('정수기') && G.freeRoom() >= 0.5) || (S.day <= 3 && c.label.includes('사람을 모은다')))) return grp('dorm').i;
    if (grp('care') && hasIn('care', c => order.some(s => c.label.includes(s)) || (S.st.추위 >= 2 && c.label.includes('버너를 켜고')))) return grp('care').i;
  }
  if (S.st.추위 >= 2) order.push('버너를 켜고');
  if (S.day <= 3) order.push('사람을 모은다');
  for (const s of order) { const x = has(s); if (x) return x.i; }
  if (inSub) {
    const here = { 'D-06': '배급', 'M-14': '꼭지', 'O-pond': '연못물', 'M-15': '땔감', 'D-01': '뒤진다', 'M-06': '뒤진다', 'S-01': '둘러본다', 'DM-09': '빈 방' }[S.place];
    const x = (here && has(here)) || has('냄비') || (S.min >= 17 * 60 && has('잔다'));
    if (x) return x.i;
    if (nextPage() && (S._subP || 0) < 3) { S._subP = (S._subP || 0) + 1; return nextPage().i; }
    S._subP = 0;
    return back();
  }
  S._subP = 0;
  // 할 일을 정해 이동
  const late = S.min >= 17 * 60;
  let goal = null;
  if (late) goal = (G.w('대피소.D-06') === '열림' && S.day >= 8) ? 'D-06' : 'DM-09';
  else if (G.w('대피소.D-06.배급') === '시작됨' && !(S.last['p.ration'] === S.day)) goal = 'D-06';
  else if (drink + raw < 8) goal = G.places.get('M-14') && G.test({ 기억: '나.앎.저수조' }) && G.w('저수조.M-14') !== '빔' ? 'M-14' : 'O-pond';
  else if (G.total('연료', '땔감') < 3 && !G.hasBurner() && G.hasActivityToday('M-15')) goal = 'M-15';
  else if ((raw >= 1 || rice >= 1) && !G.hasPot()) goal = G.w('대피소.D-06') === '열림' ? 'D-06' : G.w('가스.도시') === '있음' ? 'D-01' : 'DM-09';
  else if (food < 3) goal = ['D-01', 'M-06', 'S-01', 'DM-09'][Math.floor(Math.random() * 4)];
  else goal = ['O-pond', 'D-01', 'DM-09', 'M-15'][Math.floor(Math.random() * 4)];
  if (goal === S.place) {
    const here = { 'D-06': '배급', 'M-14': '꼭지', 'O-pond': '연못물', 'M-15': '땔감', 'D-01': '뒤진다', 'M-06': '뒤진다', 'S-01': '둘러본다', 'DM-09': '빈 방' }[goal];
    const stamp = `${S.day}:${S.min}`;
    let x = (rice >= 1 && has('쌀을 익힌다')) || (raw >= 1 && has('물을 끓인다')) || has('냄비') || has(here) || (late ? has('잔다') : null);
    if (!x && grp('here') && hasIn('here', c => (here && c.label.includes(here)) || c.label.includes('냄비'))) x = grp('here');
    if (!x && grp('dorm') && hasIn('dorm', c => here && c.label.includes(here))) x = grp('dorm');
    if (!x && late && grp('rest') && hasIn('rest', c => c.id === '@sleep')) x = grp('rest');
    if (x && S._tried === `${stamp}:${x.c.label}`) x = null; // 시간이 안 흐르는 같은 행동을 되풀이하지 않는다
    if (x) { S._tried = `${stamp}:${x.c.label}`; return x.i; }
    if (late && has('잔다')) return has('잔다').i;
    if (late && grp('rest')) return grp('rest').i;
    const others = [...G.places.keys()].filter(p => p !== S.place && G.test(G.places.get(p).조건) && G.hasActivityToday(p));
    S._goal = others[Math.floor(Math.random() * others.length)];
    return (ok.find(x => x.c.id === '@move') || nextPage() || ok[0]).i;
  }
  S._goal = goal;
  return (ok.find(x => x.c.id === '@move') || nextPage() || ok[0]).i;
}

export function runOne(D, seed, mode = 'careful', maxSteps = 10000) {
  const G = Game.create(D, seed);
  let steps = 0;
  while (!G.S.end && steps++ < maxSteps) {
    const sc = G.scene();
    if (sc.kind === 'ending') break;
    const enabled = sc.choices.map((c, i) => c.enabled ? i : -1).filter(i => i >= 0);
    const i = mode === 'random' ? enabled[Math.floor(Math.random() * enabled.length)] : pickCareful(G, sc);
    G.choose(i);
  }
  return G;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const n = +(process.argv[2] || 200), mode = process.argv[3] || 'careful';
  const D = await loadData(readJson);
  const ends = {}, days = [], causes = {}, dec = [];
  for (let s = 1; s <= n; s++) {
    const G = runOne(D, s * 7919, mode);
    const id = G.S.end?.id || '멈춤';
    ends[id] = (ends[id] || 0) + 1;
    if (id === 'death') { days.push(G.S.day); const c = G.S.dry >= 3 ? '목마름' : G.S.hungry >= 3 ? '굶주림' : G.S.st.추위 >= 3 ? '추위' : '병·다침'; causes[c] = (causes[c] || 0) + 1; }
    dec.push(...G.S.stats.날마다결정);
  }
  days.sort((a, b) => a - b);
  const q = (p) => days.length ? days[Math.floor(p * (days.length - 1))] : '-';
  console.log(`방식 ${mode}, ${n}판`);
  console.log('끝:', ends);
  console.log('죽은 날 (10%, 50%, 90%):', q(0.1), q(0.5), q(0.9), ' 까닭:', causes);
  console.log('하루 결정 수 평균:', (dec.reduce((a, b) => a + b, 0) / Math.max(1, dec.length)).toFixed(1));
}
