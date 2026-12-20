// @ts-check
// 엔진 핵심. 화면(DOM)을 모른다. 화면은 scene()이 주는 장면만 그리고, choose(i)로 고른 것을 알린다.
// 규격: 문서/규격/스키마.md(조건 3장, 효과 4장, 세계 5장), 문서/규격/사건.md(6장, 12-1 판정)
// 자원·상태 규칙: 문서/기획/방향과 스키마.md 3-1, 3-2

import { rand, randInt, rollRange, pickWeighted } from './rng.js';
import { makeMap } from './map.js';

export const 판 = 1;
const DAY_START = 8 * 60;
export const AXES = {
  지곡: { hub: 'O-pond', toward: '지곡·기숙사 쪽으로 간다', adj: ['공학관', '체육', '청암'] },
  체육: { hub: 'D-06', toward: '체육관·포스플렉스 쪽으로 간다', adj: ['지곡', '공학관', '실험동'] },
  공학관: { hub: 'M-06', toward: '공학관·학생회관 쪽으로 간다', adj: ['지곡', '체육', '청암', '실험동'] },
  청암: { hub: 'S-01', toward: '청암·체인지업 쪽으로 간다', adj: ['지곡', '공학관', '정문'] },
  실험동: { hub: 'E-09', toward: '실험동 쪽으로 간다', adj: ['체육', '공학관'] },
  정문: { hub: 'X-main', toward: '정문·바깥 쪽으로 간다', adj: ['청암', '공학관'] },
};
export const START_PLACES = ['DM-09', 'E-09', 'S-01', 'D-01', 'M-06'];
export const START_INTROS = {
  'DM-09': [
    '포스텍 학부 2학년. 겨울방학이지만 연구참여 때문에 기숙사 9동 4층에 남아 있다. 룸메이트는 짐을 빼고 집에 내려갔다.',
    '방학의 캠퍼스는 조용하다. 따뜻한 방, 지곡회관 밥, 연구실을 오가는 날들. 이번 겨울도 그렇게 지나갈 줄 알았다.',
  ],
  'E-09': [
    '포스텍 학부 2학년. 겨울방학 연구참여 때문에 학교에 남아 있다. 오늘은 저녁까지 화학관 3층 랩에서 데이터를 정리하고 있다.',
    '기숙사 9동 방에 짐을 두고 오가는 단조로운 방학. 이번 겨울도 그렇게 지나갈 줄 알았다.',
  ],
  'S-01': [
    '포스텍 학부 2학년. 겨울방학 연구참여 때문에 기숙사 9동에 남아 있다. 저녁을 먹고 박태준학술정보관 열람실에 올라와 논문을 읽는 중이다.',
    '방학이라 텅 빈 도서관은 조용하고 따뜻하다. 이번 겨울도 그렇게 지나갈 줄 알았다.',
  ],
  'D-01': [
    '포스텍 학부 2학년. 겨울방학 연구참여 때문에 기숙사 9동에 남아 있다. 지곡회관 1층 식당에서 늦은 저녁을 먹고 자리에서 일어나려던 참이다.',
    '방학의 캠퍼스는 조용하다. 따뜻한 방, 지곡회관 밥, 연구실을 오가는 날들. 이번 겨울도 그렇게 지나갈 줄 알았다.',
  ],
  'M-06': [
    '포스텍 학부 2학년. 겨울방학 연구참여 때문에 기숙사 9동에 남아 있다. 저녁을 먹고 학생회관 동아리방에 들러 잠시 쉬고 있다.',
    '방학이라 텅 빈 학생회관은 고요하다. 이번 겨울도 그렇게 지나갈 줄 알았다.',
  ],
};
const 때표 = /** @type {[number,string][]} */ ([[0, '새벽'], [6 * 60, '아침'], [9 * 60, '낮'], [17 * 60, '저녁'], [20 * 60, '밤']]);
const 관계좋음 = ['모름', '얼굴만 앎', '고마워함', '같이 버팀'];
const 관계나쁨 = ['서운함', '적의'];
const 관계줄 = ['적의', '서운함', ...관계좋음];
const 물표시 = ['마셔도 됨', '끓여야 함', '생활용'];
const 조사곳시간 = { '지갑과 폰': 5, '책상과 서랍': 10, '침대 밑과 옷장': 15, '룸메이트 자리': 15, '층 공용 공간': 30, '같은 층 사람들': 20 };
const 물건곳 = {
  cash: '지갑과 폰', bicycle: '지갑과 폰',
  powerbank: '책상과 서랍', painkiller: '책상과 서랍', flashlight: '책상과 서랍', tumbler: '책상과 서랍', laptop: '책상과 서랍',
  blanket: '침대 밑과 옷장', blanket_thick: '침대 밑과 옷장', bottled_water: '침대 밑과 옷장', snacks: '침대 밑과 옷장', hair_dryer: '침대 밑과 옷장', pet_bottle: '침대 밑과 옷장',
};

/** @param {number} min */
export function 때of(min) {
  const m = ((min % 1440) + 1440) % 1440;
  let r = '새벽';
  for (const [s, n] of 때표) if (m >= s) r = n;
  return r;
}
/** @param {number} min */
export function 시각글(min) {
  const m = ((min % 1440) + 1440) % 1440;
  return `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;
}
const fmt = (/** @type {number} */ x) => (Math.round(x * 10) / 10).toString();
/** 물 칸 하나의 합 @param {Record<string,number>} p */
const sumPool = (p) => 물표시.reduce((s, k) => s + p[k], 0);
const sign = (/** @type {number} */ x) => (x >= 0 ? `+${fmt(x)}` : `−${fmt(-x)}`);

export class Game {
  /** @param {any} D 데이터 묶음 @param {any} S 판 상태 */
  constructor(D, S) {
    this.D = D;
    this.S = S;
    S.res.방물 ||= { '마셔도 됨': 0, '끓여야 함': 0, '생활용': 0 }; // 이전 저장
    S.res.연료.에탄올 ??= 0; // 이전 저장
    S.resultQueue ||= [];
    S.startPlace ||= S.place;
    S.energy ??= 5;
    S.sum ||= { 평판: '모름', 무리: '혼자', 거점: '임시', 살림: '빠듯' }; S.rumored ||= []; S.rolled ||= [];
    /** 줄에 넣은 사건을 다시 볼 때 확률을 또 굴리지 않는다 */
    this.noRoll = false;
    this.map = (D._map ||= makeMap(D.graph));
    this.items = new Map(D.items.물건.map((/** @type {any} */ i) => [i.id, i]));
    this.traits = new Map(D.traits.성향.map((/** @type {any} */ t) => [t.id, t]));
    this.tables = new Map(D.loot.물자표.map((/** @type {any} */ t) => [t.id, t]));
    this.events = new Map(D.events.map((/** @type {any} */ e) => [e.id, e]));
    this.places = new Map(D.places.장소.map((/** @type {any} */ p) => [p.id, p]));
    this.npcs = new Map(D.places.사람.map((/** @type {any} */ p) => [p.id, p]));
  }

  // ───────────────────────── 새 판
  /** @param {any} D @param {number} seed @param {string} [startPlace] */
  static create(D, seed, startPlace) {
    const S = {
      판, seed, rng: seed | 0,
      day: D.world.시작.일차, min: 19 * 60 + 10,
      place: 'DM-09', startPlace: 'DM-09', home: 'DM-09',
      st: { 추위: 0, 아픔: 0, 스트레스: 0 },
      res: { 물: { '마셔도 됨': 0, '끓여야 함': 0, '생활용': 0 }, 방물: { '마셔도 됨': 0, '끓여야 함': 0, '생활용': 0 }, 먹을것: { '': 0, '익혀야 함': 0 }, 상함: /** @type {{양:number,날:number}[]} */ ([]), 연료: { 가스: 0, 땔감: 0, 에탄올: 0 }, 전기: 0, 현금: 0 },
      items: /** @type {Record<string,number>} */ ({}),
      inst: /** @type {Record<string,number[]>} */ ({}),
      hidden: /** @type {Record<string,{물건?:string,수?:number,성향?:string}[]>} */ ({}),
      abil: /** @type {string[]} */ ([]),
      traits: /** @type {string[]} */ ([]),
      world: { ...D.world.값 },
      mem: /** @type {string[]} */ ([]),
      // 같은 과 동기(민재)와 연구참여 사수(지현 선배)는 정전 전부터 이미 아는 사이다
      rel: /** @type {Record<string,string>} */ ({ minjae: '얼굴만 앎', jihyun: '얼굴만 앎' }),
      with: /** @type {string[]} */ ([]),
      gone: /** @type {string[]} */ ([]),
      count: /** @type {Record<string,number>} */ ({}),
      last: /** @type {Record<string,number>} */ ({}),
      ended: /** @type {string[]} */ ([]),
      sched: /** @type {{ev:string, day:number, min:number}[]} */ ([]),
      queue: /** @type {string[]} */ ([]),
      result: /** @type {any} */ (null),
      resultQueue: /** @type {any[]} */ ([]),
      ui: 'hub',
      energy: 5,
      dry: 0, hungry: 0, dirty: 0, randToday: 0,
      lastWater: '', 기온어제: '영하',
      end: /** @type {any} */ (null),
      log: /** @type {string[]} */ ([]),
      sum: { 평판: '모름', 무리: '혼자', 거점: '임시', 살림: '빠듯' }, rumored: /** @type {string[]} */ ([]), rolled: /** @type {string[]} */ ([]),
      stats: { 결정: 0, 결정오늘: 0, 날마다결정: /** @type {number[]} */ ([]) },
    };
    const picked = startPlace && START_PLACES.includes(startPlace) ? startPlace : START_PLACES[randInt(S, 0, START_PLACES.length - 1)];
    S.place = picked;
    S.startPlace = picked;
    const G = new Game(D, S);
    G.rollStart();
    for (const e of D.events) if (e.발동 === '날짜') S.sched.push({ ev: e.id, day: e.날, min: e.시각 ?? DAY_START });
    G.flushDue();
    return G;
  }

  /** 시작 소지품: 장소 기본 목록 + 성향 (시작 소지품.md 1~3절) */
  rollStart() {
    const S = this.S;
    const t = this.tables.get('dorm_room');
    const atDorm = S.startPlace === 'DM-09';
    const atDiner = S.startPlace === 'D-01';
    for (const row of t.목록) {
      let id = row.물건;
      if (rand(S) >= row.확률) { if (!row.아니면) continue; id = row.아니면; }
      const n = rollRange(S, row.수);
      if (!row.처음부터앎) { this.hide(/** @type {any} */ (물건곳of(id)), { 물건: id, 수: n }); continue; }
      // 바깥에서 시작한 경우 방에 두고 나왔을 물건(빈 페트병, 식당 갈 때의 노트북·물병 등)은 내 방 조사로 넘긴다
      if (!atDorm && id === 'pet_bottle') { this.hide('침대 밑과 옷장', { 물건: id, 수: n }); continue; }
      if (atDiner && (id === 'laptop' || id === 'tumbler')) { this.hide('책상과 서랍', { 물건: id, 수: n }); continue; }
      if (!atDorm && id === 'tumbler' && n > 1) {
        this.gain(id, 1);
        this.hide('책상과 서랍', { 물건: id, 수: n - 1 });
        continue;
      }
      this.gain(id, n);
    }
    // 생활 성향은 하나씩 굴리고 최대 3개, 기질 성향은 따로 굴린다
    const cfg = t.성향;
    const 생활 = [...this.traits.values()].filter(x => x.종류 === '생활');
    const 기질 = [...this.traits.values()].filter(x => x.종류 === '기질');
    for (const tr of 생활) {
      if (S.traits.filter(x => this.traits.get(x).종류 === '생활').length >= cfg.최대) break;
      let p = tr.확률[cfg.장소종류] || 0;
      if ((tr.잘붙는 || []).some((/** @type {string} */ x) => S.traits.includes(x))) p *= cfg.잘붙는배수;
      if (rand(S) < p) S.traits.push(tr.id);
    }
    for (const tr of 기질) if (rand(S) < (tr.확률[cfg.장소종류] || 0)) S.traits.push(tr.id);
    for (const id of S.traits) this.hide(this.traits.get(id).찾는곳 || this.traits.get(id)['찾는 곳'], { 성향: id });
    // 룸메이트 자리: 방학이라 짐을 뺀 자리로 둔다(룸메이트는 이 시제품에 없다)
    for (const row of this.tables.get('dorm_room_vacated').목록) if (rand(S) < row.확률) this.hide('룸메이트 자리', { 물건: row.물건, 수: 1 });
  }
  /** @param {string} where @param {any} x */
  hide(where, x) { (this.S.hidden[where] ||= []).push(x); }

  // ───────────────────────── 세계 상태
  /** @param {string} key */
  w(key) {
    const W = this.S.world;
    if (key in W) return W[key];
    for (const k of Object.keys(W)) if (k.endsWith('*') && key.startsWith(k.slice(0, -1))) return W[k];
    return undefined;
  }
  /** @param {string} key @param {any} v */
  setW(key, v) {
    const W = this.S.world;
    if (key.endsWith('*')) for (const k of Object.keys(W)) if (k !== key && k.startsWith(key.slice(0, -1))) delete W[k];
    W[key] = v;
  }

  // ───────────────────────── 자원
  /** @param {string} r @param {string} [표시] */
  total(r, 표시) {
    const R = this.S.res;
    if (r === '물') return this.pools().reduce((s, p) => s + (표시 ? p[표시] : sumPool(p)), 0);
    if (r === '먹을 것') {
      const 상함 = R.상함.reduce((s, x) => s + x.양, 0);
      if (표시 === '익혀야 함') return R.먹을것['익혀야 함'];
      if (표시 === '상하기 쉬움') return 상함;
      if (표시 === '') return R.먹을것[''] + 상함;
      return R.먹을것[''] + R.먹을것['익혀야 함'] + 상함;
    }
    if (r === '연료') return 표시 ? R.연료[표시] : R.연료.가스 + R.연료.땔감 + R.연료.에탄올;
    if (r === '전기') return R.전기;
    if (r === '현금') return R.현금;
    return 0;
  }
  /** @param {string} r @param {string|undefined} 표시 @param {number} 양 @returns {number} 실제로 바뀐 양 */
  addRes(r, 표시, 양, all = false) {
    const R = this.S.res;
    const clamp = (/** @type {number} */ have) => Math.max(-have, 양);
    if (r === '물') {
      const k = 표시 || '마셔도 됨';
      if (양 < 0) return -this.take(k, -양);
      // 들고 가서 받으면 들고 다니는 그릇에, 방에서 받으면(all) 놓아 두는 그릇부터
      let left = 양;
      if (all && this.atHome()) { const t = Math.min(left, this.freeHome()); R.방물[k] += t; left -= t; }
      const t = Math.min(left, this.freeCarry()); R.물[k] += t; left -= t;
      return 양 - left;
    }
    if (r === '먹을 것') {
      if (표시 === '상하기 쉬움') {
        if (양 >= 0) { R.상함.push({ 양, 날: this.S.day + 3 }); return 양; }
        let need = -양, got = 0;
        R.상함.sort((a, b) => a.날 - b.날);
        for (const lot of R.상함) { const t = Math.min(lot.양, need); lot.양 -= t; need -= t; got += t; }
        R.상함 = R.상함.filter(x => x.양 > 0.01);
        return -got;
      }
      const k = 표시 === '익혀야 함' ? '익혀야 함' : '';
      const d = clamp(R.먹을것[k]); R.먹을것[k] += d; return d;
    }
    if (r === '연료') { const k = 표시 === '땔감' || 표시 === '에탄올' ? 표시 : '가스'; const d = clamp(R.연료[k]); R.연료[k] += d; return d; }
    if (r === '전기') { const d = clamp(R.전기); R.전기 += d; return d; }
    if (r === '현금') { const d = clamp(R.현금); R.현금 += d; return d; }
    return 0;
  }
  // 물은 두 곳에 있다: 들고 있는 물(R.물, 마개 있는 그릇)과 방에 둔 물(R.방물, 대야·휴지통처럼 놓아 두는 그릇).
  // 방에 있을 때만 방에 둔 물을 쓴다.
  atHome() { return this.S.place === this.S.home; }
  /** 지금 쓸 수 있는 물 칸들. 방이면 방에 둔 물을 먼저 쓴다 */
  pools() { const R = this.S.res; return this.atHome() ? [R.방물, R.물] : [R.물]; }
  /** @param {string} id */
  stays(id) { return !!this.items.get(id)?.쓰임?.둠; }
  /** 들고 다니는 그릇의 부피(L) */
  capacity() {
    let c = 0;
    for (const [id, n] of Object.entries(this.S.items)) { const u = this.items.get(id)?.쓰임; if (u?.용기 && !this.stays(id)) c += u.용기 * n; }
    if (this.S.with.includes('amar')) c += 4;
    return Math.round(c * 10) / 10;
  }
  /** 방에 놓아 두는 그릇의 부피(L) */
  homeCap() {
    let c = 0;
    for (const [id, n] of Object.entries(this.S.items)) { const u = this.items.get(id)?.쓰임; if (u?.용기 && this.stays(id)) c += u.용기 * n; }
    return Math.round(c * 10) / 10;
  }
  storage() { return this.capacity() + this.homeCap(); }
  freeCarry() { return Math.max(0, Math.round((this.capacity() - sumPool(this.S.res.물)) * 10) / 10); }
  freeHome() { return Math.max(0, Math.round((this.homeCap() - sumPool(this.S.res.방물)) * 10) / 10); }
  /** 지금 더 담을 수 있는 물. all이면 방에 있을 때 놓아 두는 그릇까지 @param {boolean} [all] */
  freeRoom(all = false) {
    return Math.round((this.freeCarry() + (all && this.atHome() ? this.freeHome() : 0)) * 10) / 10;
  }
  carried() { return sumPool(this.S.res.물); }
  /** 쓸 수 있는 물에서 꺼낸다 @param {string} k @param {number} L @returns {number} 꺼낸 양 */
  take(k, L) {
    let got = 0;
    for (const p of this.pools()) { const t = Math.min(L - got, p[k]); if (t > 0) { p[k] = Math.round((p[k] - t) * 100) / 100; got += t; } }
    return got;
  }
  /** 같은 그릇 안에서 표시를 바꾼다(끓이기, 정화) @param {string} from @param {string} to @param {number} L */
  convert(from, to, L) {
    let done = 0;
    for (const p of this.pools()) { const t = Math.min(L - done, p[from]); if (t > 0) { p[from] -= t; p[to] += t; done += t; } }
    return done;
  }
  /** 방에 오면 들고 온 물을 놓아 두는 그릇에 옮겨 붓는다 */
  pourHome() {
    const R = this.S.res;
    if (!this.atHome()) return 0;
    let moved = 0;
    for (const k of 물표시) { const t = Math.min(R.물[k], this.freeHome()); if (t > 0) { R.물[k] -= t; R.방물[k] += t; moved += t; } }
    return moved;
  }
  /** 방을 나설 때 마실 물 한 병(2L까지)을 챙긴다 */
  packOut() {
    const R = this.S.res;
    const t = Math.min(2 - R.물['마셔도 됨'], R.방물['마셔도 됨'], this.freeCarry());
    if (t <= 0) return 0;
    R.방물['마셔도 됨'] -= t; R.물['마셔도 됨'] += t;
    return t;
  }
  /** @param {boolean} [home] 방이면 방에 두는 이불까지 센다 */
  warmth(home = true) {
    let c = 0;
    for (const [id, n] of Object.entries(this.S.items)) {
      const it = this.items.get(id);
      if (it?.쓰임?.보온성 && !it.소모 && (home || !this.stays(id))) c += it.쓰임.보온성 * n;
    }
    if (home && this.S.mem.includes('나.창틈막음')) c += 1;
    return c;
  }

  // ───────────────────────── 물건과 능력
  /** @param {string} id @param {number} [n] @returns {string[]} 보여 줄 변화 */
  gain(id, n = 1) {
    const it = this.items.get(id);
    if (!it) throw new Error(`없는 물건: ${id}`);
    const S = this.S, out = [];
    // 얻자마자 자원으로 들어가는 물건(담음)만 인벤토리에 남기지 않는다(용기·개체 등이 있으면 남긴다)
    const keep = !it.담음 || it.쓰임 || it.제공능력 || it.개체;
    if (keep) S.items[id] = (S.items[id] || 0) + n;
    if (it.담음) {
      let 양 = 0;
      for (let i = 0; i < n; i++) 양 += rollRange(S, it.담음.양);
      if (it.담음.자원 === '현금') 양 = Math.max(1000, Math.round(양 / 1000) * 1000);
      const 표시 = (it.담음.표시 || [])[0];
      const d = this.addRes(it.담음.자원, 표시, 양);
      if (d > 0) out.push(this.resText(it.담음.자원, 표시, d));
    }
    if (it.개체) {
      const [k] = Object.keys(it.개체);
      for (let i = 0; i < n; i++) (S.inst[id] ||= []).push(rollRange(S, it.개체[k].처음));
    }
    if (id !== 'cash' && id !== 'cash_small') out.unshift(`+${it.이름}${n > 1 ? ` ${n}` : ''}`);
    return out;
  }
  /** @param {string} id @param {number} [n] */
  lose(id, n = 1) {
    const S = this.S;
    if (!S.items[id]) return [];
    const d = Math.min(n, S.items[id]);
    S.items[id] -= d;
    if (S.inst[id]) S.inst[id].splice(0, d);
    if (S.items[id] <= 0) delete S.items[id];
    return [`−${this.items.get(id).이름}${d > 1 ? ` ${d}` : ''}`];
  }
  /** 나, 함께 있는 사람, 가진 물건이 주는 능력 */
  abilities(meOnly = false) {
    // 능력은 사람이 아는 것이다. 물건은 능력을 주지 않는다(사용자 확정)
    const S = this.S, set = new Set(S.abil);
    if (!meOnly) for (const n of S.with) (this.npcs.get(n)?.능력 || []).forEach((/** @type {string} */ x) => set.add(x));
    return set;
  }
  /** 불씨: 남은 라이터·성냥, 또는 불 피우기 능력 */
  hasSpark() {
    for (const id of ['lighter', 'matches']) if ((this.S.inst[id] || []).some(v => v > 0)) return true;
    return this.abilities().has('불 피우기');
  }
  hasBurner() { return !!this.S.items.burner || this.S.with.includes('amar'); }
  /** 지곡회관 주방(직원 퇴근 뒤, 2일차~)과 대피소 취사장은 도시가스가 들어오는 동안 솥과 불이 있다 */
  kitchenHere() {
    const p = this.S.place;
    if (this.w('가스.도시') !== '있음') return false;
    return (p === 'D-01' && this.S.day >= 2) || (p === 'D-06' && this.w('대피소.D-06') === '열림');
  }
  hasPot() { return !!this.S.items.pot || this.S.with.includes('amar') || this.kitchenHere(); }
  /** 알코올 스토브: 에탄올 1L로 한 시간쯤 끓인다 */
  hasStove() { return Object.keys(this.S.items).some(id => this.items.get(id)?.쓰임?.['알코올 불']); }
  /** 지금 이 자리에서 쓸 수 있는 불: '주방' | '가스' | '에탄올' | '땔감' | null */
  fireHere(need = 0.2) {
    const S = this.S, pl = this.places.get(S.place);
    if (this.kitchenHere()) return '주방';
    if (this.hasBurner() && S.res.연료.가스 >= need) return '가스';
    if (this.hasStove() && S.res.연료.에탄올 >= need) return '에탄올';
    if (pl?.불 && S.res.연료.땔감 >= need && this.hasSpark()) return '땔감';
    return null;
  }
  /** 불을 쓴다. 바뀐 것을 돌려준다 @param {number} h 시간 */
  burn(h) {
    const S = this.S, kind = this.fireHere(h), out = [];
    if (kind === '가스') { this.addRes('연료', '가스', -h); out.push(this.resText('연료', '가스', -h)); }
    if (kind === '에탄올') { this.addRes('연료', '에탄올', -h); out.push(this.resText('연료', '에탄올', -h)); }
    if (kind === '땔감') {
      this.addRes('연료', '땔감', -h); out.push(this.resText('연료', '땔감', -h));
      if (!this.abilities().has('불 피우기')) {
        for (const id of ['lighter', 'matches']) {
          const arr = S.inst[id] || [];
          const i = arr.findIndex(v => v > 0);
          if (i < 0) continue;
          arr[i] = Math.max(0, arr[i] - randInt(S, 2, 5));
          if (arr[i] === 0) arr.unshift(...arr.splice(i, 1));
          if (arr[0] === 0 && i >= 0) S.sched.push({ ev: id === 'lighter' ? 'p.lighter_empty' : 'p.matches_empty', day: S.day, min: S.min });
          break;
        }
      }
    }
    return out;
  }

  // ───────────────────────── 조건식 (스키마 3장)
  /** @param {any} c @returns {boolean} */
  test(c) {
    if (!c || Object.keys(c).length === 0) return true;
    const S = this.S;
    if (c.모두) return c.모두.every((/** @type {any} */ x) => this.test(x));
    if (c.하나라도) return c.하나라도.some((/** @type {any} */ x) => this.test(x));
    if (c.아님) return !this.test(c.아님);
    const cmp = (/** @type {number} */ v) => (c.이상 === undefined || v >= c.이상) && (c.이하 === undefined || v <= c.이하);
    if (c.일차) return S.day >= c.일차[0] && S.day <= c.일차[1];
    if (c.때) return this.ignorePhase ? true : [].concat(c.때).includes(/** @type {never} */ (때of(S.min)));
    if (c.여기) return wild(c.여기, S.place);
    if (c.능력) return this.abilities().has(c.능력);
    if (c.내능력) return this.abilities(true).has(c.내능력);
    if (c.자원) return cmp(this.total(c.자원, c.표시));
    if (c.상태) return cmp(S.st[c.상태]);
    if (c.기억) return S.mem.some(m => wild(c.기억, m));
    if (c.관계) {
      // 관계는 한 줄로 늘어선다: 적의 < 서운함 < 모름 < 얼굴만 앎 < 고마워함 < 같이 버팀
      const cur = S.rel[c.관계] || '모름';
      if (c.이다) return cur === c.이다;
      const r = (/** @type {string} */ x) => 관계줄.indexOf(x), ci = r(cur);
      return (c.이상 === undefined || ci >= r(c.이상)) && (c.이하 === undefined || ci <= r(c.이하));
    }
    if (c.함께) return S.with.includes(c.함께);
    if (c.떠남) return S.gone.includes(c.떠남);
    if (c.세계) {
      const v = this.w(c.세계.replace('{여기}', S.place));
      if ('이다' in c) return [].concat(c.이다).includes(/** @type {never} */ (v));
      if ('아님값' in c) return ![].concat(c.아님값).includes(/** @type {never} */ (v));
      return cmp(Number(v) || 0);
    }
    if (c.확률 !== undefined) return this.noRoll || rand(S) < c.확률;
    if (c.물건) return cmp(S.items[c.물건] || 0) && (c.이상 !== undefined || (S.items[c.물건] || 0) > 0);
    if (c.쓰임) {
      if (c.쓰임 === '불씨') return this.hasSpark();
      if (c.쓰임 === '조리 불') return this.hasBurner();
      if (c.쓰임 === '냄비') return this.hasPot();
      if (c.쓰임 === '불') return !!this.fireHere(c.양 ?? 0.2);
      return Object.keys(S.items).some(id => this.items.get(id)?.쓰임?.[c.쓰임]);
    }
    if (c.횟수) return cmp(S.count[c.횟수] || 0);
    if ('용기' in c) return cmp(this.capacity());
    if ('짐' in c) return cmp(this.carried());
    if ('물자리' in c) return cmp(this.freeRoom(c.그릇 === '전부'));
    if (c.오늘) return S.last[c.오늘] === S.day;
    if (c.끝남) return S.ended.includes(c.끝남);
    if (c.요약) {
      const steps = this.D.registry.요약.find((/** @type {any} */ x) => x.id === c.요약).단계, i = steps.indexOf(S.sum[c.요약]);
      if (c.이다) return S.sum[c.요약] === c.이다;
      return (c.이상 === undefined || i >= steps.indexOf(c.이상)) && (c.이하 === undefined || i <= steps.indexOf(c.이하));
    }
    throw new Error(`모르는 조건: ${JSON.stringify(c)}`);
  }

  // ───────────────────────── 효과 (스키마 4장)
  /** @param {any[]} effs @returns {string[]} 보여 줄 변화 */
  apply(effs) {
    const out = [];
    for (const e of effs || []) out.push(...this.apply1(e));
    return out.filter(Boolean);
  }
  /** @param {any} e @returns {string[]} */
  apply1(e) {
    const S = this.S;
    if (e.조건 && !e.예약 && !this.test(e.조건)) return [];
    if (e.시간 !== undefined) { this.pass(e.시간); return []; }
    if (e.이동) { S.place = e.이동; return []; }
    // 오늘 밤 잠자리를 바꾼다(차 안). 그 자리(지금 장소)에서 잘 때만 쓴다
    if (e.잠자리) { S.sleepIn = { day: S.day, place: S.place, where: e.잠자리, 곁: [].concat(e.곁 || []) }; return []; }
    // 길 위에서 돌아선다: 걸은 시간은 이미 썼고, 출발한 곳으로 돌아간다
    if (e.되돌아감) { if (S.from) S.place = S.from; return []; }
    if (e.자원) {
      let 양 = typeof e.더함 === 'number' ? e.더함 : rollRange(S, e.더함);
      if (e.용기만큼) 양 = Math.min(e.용기만큼, this.freeRoom(e.그릇 === '전부'));
      if (e.출처) { 양 = Math.min(양, Number(this.w(e.출처)) || 0); this.setW(e.출처, Math.round(((Number(this.w(e.출처)) || 0) - 양) * 10) / 10); }
      if (e.만큼 === '전부') 양 = -this.total(e.자원, e.표시);
      const d = this.addRes(e.자원, e.표시, 양, e.그릇 === '전부');
      return Math.abs(d) < 0.05 ? [] : [this.resText(e.자원, e.표시, d)];
    }
    if (e.얻기) return this.gain(e.얻기, rollRange(S, e.수 ?? 1));
    if (e.잃기) return this.lose(e.잃기, e.수 ?? 1);
    if (e.굴리기) return this.rollTable(e.굴리기);
    if (e.상태) return this.addState(e.상태, e.더함);
    if (e.기억) { if (!S.mem.includes(e.기억)) S.mem.push(e.기억); return []; }
    if (e.잊기) { S.mem = S.mem.filter(m => !wild(e.잊기, m)); return []; }
    if (e.배움) { if (S.abil.includes(e.배움)) return []; S.abil.push(e.배움); return [`+${e.배움}`]; }
    if (e.관계) return this.relate(e.관계, e.단계);
    if (e.사람) {
      const n = this.npcs.get(e.사람);
      if (e.합류) { if (!S.with.includes(e.사람)) S.with.push(e.사람); return [`${n.이름}: 함께 지낸다`]; }
      if (e.떠남) { S.with = S.with.filter(x => x !== e.사람); if (!S.gone.includes(e.사람)) S.gone.push(e.사람); return [`${n.이름}: 떠났다`]; }
      return [];
    }
    if (e.세계) {
      const k = e.세계.replace('{여기}', S.place);
      this.setW(k, e.더함 !== undefined ? (Number(this.w(k)) || 0) + e.더함 : e.값);
      return [];
    }
    if (e.예약) {
      let day = S.day, min = S.min;
      const 언제 = String(e.언제);
      const m = 언제.match(/^\+(\d+)(?:~(\d+))?(시간|일|분)$/);
      if (언제 === '다음 아침') { day += 1; min = DAY_START; }
      else if (m) {
        const k = m[2] ? randInt(S, +m[1], +m[2]) : +m[1];
        if (m[3] === '일') { day += k; min = DAY_START; } else min += m[3] === '시간' ? k * 60 : k;
      }
      while (min >= 1440) { min -= 1440; day += 1; }
      S.sched.push({ ev: e.예약, day, min });
      return [];
    }
    if (e.사건) { S.queue.unshift(e.사건); return []; }
    if (e.엔딩) { S.end = { id: e.엔딩 }; return []; }
    if (e.알림) { if (rand(S) < (e.확률 ?? 1)) S.mem.push(`알림:${e.내용}`); return []; }
    if (e.불) return this.burn(e.불);
    if (e.끓이기) return this.boil(e.끓이기);
    if (e.물쓰기) return this.useWater(e.물쓰기);
    if (e.정화) {
      const L = this.convert('끓여야 함', '마셔도 됨', e.정화);
      return L > 0 ? [`물 ${fmt(L)}L: 끓여야 함 → 마셔도 됨`] : [];
    }
    if (e.익히기) return this.cook(e.익히기);
    if (e.물건상태) {
      const arr = S.inst[e.물건상태] || [];
      if (!arr.length) return [];
      const before = arr[0];
      arr[0] = Math.max(0, Math.min(100, before + e.더함));
      const d = Math.round(arr[0] - before);
      return d ? [`${this.items.get(e.물건상태)?.이름 || e.물건상태} ${d > 0 ? `+${d}` : `−${-d}`}%`] : [];
    }
    throw new Error(`모르는 효과: ${JSON.stringify(e)}`);
  }
  /** @param {string} k @param {number} d @returns {string[]} */
  addState(k, d) {
    const S = this.S, max = { 추위: 3, 아픔: 3, 스트레스: 2 }[k] ?? 3;
    const before = S.st[k];
    let v = before + d, over = 0;
    if (v > max) { over = v - max; v = max; }
    if (v < 0) v = 0;
    S.st[k] = v;
    const out = v !== before ? [`${k} ${sign(v - before)}`] : [];
    if (over > 0) {
      if (k === '추위') out.push(...this.addState('아픔', over));
      if (k === '아픔') { S.end = { id: 'death' }; out.push('죽음'); }
      if (k === '스트레스' && !S.sched.some(x => x.ev === 'p.breakdown')) S.sched.push({ ev: 'p.breakdown', day: S.day, min: S.min });
    }
    return out;
  }
  /** @param {string} who @param {string} step */
  relate(who, step) {
    const S = this.S, cur = S.rel[who] || '모름', name = this.npcs.get(who)?.이름 || who;
    let next = cur;
    if (step === '+1') {
      if (관계나쁨.includes(cur)) next = cur === '적의' ? '서운함' : '얼굴만 앎';
      else next = 관계좋음[Math.min(관계좋음.indexOf(cur) + 1, 관계좋음.length - 1)];
    } else if (step === '-1') {
      if (cur === '모름') next = '적의';
      else if (관계좋음.includes(cur)) next = '서운함';
      else next = '적의';
    } else next = step;
    S.rel[who] = next;
    return next === cur ? [] : [`${name}: ${cur} → ${next}`];
  }
  /** @param {string} id */
  rollTable(id) {
    const t = this.tables.get(id), S = this.S, out = [];
    if (!t) throw new Error(`없는 물자표: ${id}`);
    for (const row of t.목록) {
      if (rand(S) >= row.확률) continue;
      if (row.자원) { let 양 = rollRange(S, row.양); if (row.자원 === '물') 양 = Math.min(양, this.freeRoom()); if (양 <= 0) continue; this.addRes(row.자원, row.표시?.[0], 양); out.push(this.resText(row.자원, row.표시?.[0], 양)); }
      else out.push(...this.gain(row.물건, rollRange(S, row.수)));
    }
    return out;
  }
  /** 마시지 않는 데 물을 쓴다: 생활용 → 끓여야 함 → 마셔도 됨 순서 @param {number} L */
  useWater(L) {
    const out = [];
    for (const k of ['생활용', '끓여야 함', '마셔도 됨']) {
      const t = this.take(k, L);
      if (t <= 0) continue;
      L -= t; out.push(`물 −${fmt(t)}L (${k})`);
    }
    return out;
  }
  /** 끓여야 하는 물을 마셔도 되는 물로 @param {number} max */
  boil(max) {
    const L = Math.min(max, this.total('물', '끓여야 함'));
    if (L <= 0) return [];
    const out = this.burn(Math.round(L / 2 * 0.2 * 10) / 10 || 0.1);
    this.convert('끓여야 함', '마셔도 됨', L);
    return [`물 ${fmt(L)}L: 끓여야 함 → 마셔도 됨`, ...out];
  }
  /** 익혀야 하는 먹을 것을 익힌다 @param {number} max */
  cook(max) {
    const n = Math.min(max, this.S.res.먹을것['익혀야 함']);
    if (n <= 0) return [];
    const out = this.burn(Math.round(n * 0.3 * 10) / 10);
    this.S.res.먹을것['익혀야 함'] -= n; this.S.res.먹을것[''] += n;
    return [`먹을 것 ${fmt(n)}일분: 익혀야 함 → 먹을 수 있음`, ...out];
  }
  /** @param {string} r @param {string|undefined} 표시 @param {number} d */
  resText(r, 표시, d) {
    if (r === '물') return `물 ${sign(d)}L (${표시 || '마셔도 됨'})`;
    if (r === '먹을 것') return `먹을 것 ${sign(d)}일분${표시 ? ` (${표시})` : ''}`;
    if (r === '연료') return 표시 === '에탄올' ? `에탄올 ${sign(d)}L` : `${표시 === '땔감' ? '땔감' : '가스'} ${sign(d)}시간`;
    if (r === '전기') return `전기 ${sign(Math.round(d))}Wh`;
    if (r === '현금') return `현금 ${d >= 0 ? '+' : '−'}${Math.abs(Math.round(d)).toLocaleString('ko-KR')}원`;
    return `${r} ${sign(d)}`;
  }

  // ───────────────────────── 시간
  /** @param {number} m 분 */
  pass(m) {
    const S = this.S;
    m = Math.ceil(m / 10) * 10;
    S.min += m;
    this.flushDue();
  }
  /** 때가 된 예약을 줄에 넣는다 */
  flushDue() {
    const S = this.S, now = S.day * 1440 + S.min;
    const due = S.sched.filter(x => x.day * 1440 + x.min <= now).sort((a, b) => a.day * 1440 + a.min - (b.day * 1440 + b.min));
    S.sched = S.sched.filter(x => !due.includes(x));
    for (const x of due) S.queue.push(x.ev);
  }

  // ───────────────────────── 사건 (사건.md 6장)
  /** 이 사건이 지금 올 수 있나 @param {any} e */
  canFire(e) {
    const S = this.S;
    if (S.ended.includes(e.id)) return false;
    if (e.횟수 !== '여러 번' && S.count[e.id]) return false;
    if (e.한판최대 && (S.count[e.id] || 0) >= e.한판최대) return false;
    if (e.재사용대기 && S.last[e.id] !== undefined && S.day - S.last[e.id] < e.재사용대기) return false;
    if (e.사람 && S.gone.includes(e.사람)) return false;
    return this.test(e.조건);
  }
  /** 도착·때·행동으로 오는 사건을 고른다 @param {string} 발동 @param {any} [extra] */
  trigger(발동, extra = {}) {
    const S = this.S;
    const cands = this.D.events.filter((/** @type {any} */ e) => e.발동 === 발동 && (!extra.덱 || e.덱 === extra.덱) && (!extra.길 || (e.대상?.길 && extra.길.includes(e.대상.길))) && this.canFire(e));
    const fixed = cands.filter((/** @type {any} */ e) => !e.가중치);
    const randoms = cands.filter((/** @type {any} */ e) => e.가중치);
    for (const e of fixed.slice(0, 2)) { S.queue.push(e.id); S.rolled.push(e.id); }
    if (randoms.length && S.randToday < 3 && fixed.length < 2) {
      const pick = pickWeighted(S, randoms, (/** @type {any} */ e) => e.가중치);
      if (pick) { S.queue.push(pick.id); S.rolled.push(pick.id); S.randToday++; }
    }
  }
  /** 줄 맨 앞 사건을 꺼내 펼친다. 조건이 맞지 않게 된 것은 버린다 */
  currentEvent() {
    const S = this.S;
    while (S.queue.length) {
      const id = S.queue[0], e = this.events.get(id);
      if (!e) throw new Error(`없는 사건: ${id}`);
      // 확률은 줄에 넣을 때 이미 굴렸다. 여기서는 다른 조건만 다시 본다
      // trigger가 이미 굴린 사건만 다시 굴리지 않는다. 예약으로 온 사건은 여기서 처음 굴린다
      const i = S.rolled.indexOf(id);
      this.noRoll = i >= 0; if (i >= 0 && S.ui !== 'event') S.rolled.splice(i, 1);
      const ok = S.ui === 'event' || this.canFire(e); this.noRoll = false;
      if (!ok) { S.queue.shift(); continue; }
      if (S.ui !== 'event') {
        S.ui = 'event';
        S.count[id] = (S.count[id] || 0) + 1;
        S.last[id] = S.day;
        if (e.끝 && this.test(e.끝)) S.ended.push(id);
        if (e.조용히) { S.queue.shift(); S.ui = 'hub'; this.apply(e.결과); continue; }
        if (e.결과) { const d = this.apply(e.결과); S.evDeltas = d; } else S.evDeltas = [];
      }
      return e;
    }
    return null;
  }
  /** @param {any} e */
  body(e) {
    const S = this.S, n = S.count[e.id] || 1;
    let t = e.본문;
    if (e.본문들) t = e.본문들[String(n)] ?? e.본문들[`${Math.min(n, 3)}+`] ?? e.본문들['3+'] ?? e.본문들['2+'] ?? e.본문들['1'];
    const paras = [].concat(t || []);
    let k = 0;
    for (const sp of e.특별 || []) if (k < 2 && this.test(sp.조건)) { paras.push(sp.덧붙임); k++; }
    return paras.map(p => this.fill(p));
  }
  /** 글 속 자리 채우기 @param {string} s */
  fill(s) {
    const S = this.S;
    return s.replace(/\{([^}]+)\}/g, (_, k) => {
      if (k === '용기') return fmt(this.capacity());
      if (k.startsWith('잔량:')) return String(Math.round((S.inst[k.slice(3)] || [0])[0]));
      if (k === '장소') return this.places.get(S.place)?.이름 || S.place;
      if (k === '기온') return { '영하': '영하의 날씨다', '영하 근처': '영하 근처를 오간다', '풀림': '날이 조금 풀렸다' }[this.w('기온')] || '';
      return this.npcs.get(k)?.이름 ?? `{${k}}`;
    });
  }

  // ───────────────────────── 장면
  /** 여러 장짜리 결과를 줄에 올린다 @param {any[]} pages */
  pushResults(pages) {
    const valid = pages.filter(p => p && ((p.text && p.text.length) || p.quote || (p.deltas && p.deltas.length)));
    if (!valid.length) return;
    if (valid.length > 1) valid.forEach((p, i) => { p.page = `${i + 1} / ${valid.length}`; });
    this.S.result = valid[0];
    this.S.resultQueue = valid.slice(1).concat(this.S.resultQueue || []);
  }
  scene() {
    const S = this.S;
    if (S.result) {
      const r = S.result;
      const more = (S.resultQueue || []).length > 0;
      return { kind: 'result', title: r.title, text: r.text || [], quote: r.quote || '', deltas: r.deltas || [], page: r.page || '', clock: r.clock || null, choices: [{ label: more ? '다음' : '계속', enabled: true }] };
    }
    if (S.end) return this.endingScene();
    const e = this.currentEvent();
    if (S.end || S.result) return this.scene();
    if (e) {
      const choices = this.options(e).map((/** @type {any} */ c, /** @type {number} */ idx) => {
        const ok = this.test(c.요구), m = this.choiceMinutes(c);
        return { label: c.문구, enabled: ok, hint: c.요구 && !ok ? this.needText(c.요구) : m ? `+${this.durText(m)}` : '', evIdx: idx };
      });
      return { kind: 'event', title: e.제목, text: this.body(e), deltas: S.evDeltas || [], choices: this.paginate(choices) };
    }
    if (S.ui === 'move' || S.ui === 'move:local') {
      const here = S.place;
      const curAxis = /** @type {keyof typeof AXES} */ (this.places.get(here)?.구역 || '지곡');
      const axis = AXES[curAxis] || AXES.지곡;
      const local = this.nearbyPlaces(here);
      if (S.ui === 'move') {
        const ch = [];
        if (local.length) {
          const preview = local.slice(0, 2).map(x => x.p.이름).join(', ');
          ch.push({ label: '근처 장소로 간다', enabled: local.some(x => x.m !== null), hint: `${preview}${local.length > 2 ? ` 등 ${local.length}곳` : ''}`, id: '@local' });
        }
        for (const ak of axis.adj) {
          const targetAxis = AXES[/** @type {keyof typeof AXES} */ (ak)];
          if (!targetAxis) continue;
          const m = this.travelMinutes(here, targetAxis.hub);
          ch.push({ label: targetAxis.toward, enabled: m !== null, hint: m === null ? '갈 수 없다' : this.roughTime(m), id: targetAxis.hub, axis: ak });
        }
        if (curAxis !== '지곡' && here !== S.home) {
          const hm = this.travelMinutes(here, S.home);
          const hName = this.places.get(S.home)?.이름 || '기숙사';
          ch.push({ label: `${hName}으로 돌아간다`, enabled: hm !== null, hint: hm === null ? '갈 수 없다' : this.roughTime(hm), id: S.home });
        }
        ch.push({ label: '그만둔다', enabled: true, hint: '', id: '' });
        return { kind: 'move', title: '어디로 갈까', text: [`지금은 ${this.places.get(here)?.이름}에 있다.`], deltas: [], choices: this.paginate(ch) };
      }
      const hereName = this.places.get(here)?.이름 || here;
      const ch = [
        { label: S.passing ? '여기서 멈춘다' : '돌아간다', enabled: true, hint: S.passing ? `${hereName} 둘러보기` : '', id: '' },
        ...local.map(({ p, m }) => ({ label: p.이름, enabled: m !== null, hint: m === null ? '갈 수 없다' : this.roughTime(m), id: p.id })),
        { label: S.passing ? '다른 방향으로 계속 간다' : '방향 다시 고르기', enabled: true, hint: '', id: '@move' },
      ];
      const msg = S.passing ? `${hereName} 쪽으로 나왔다.` : `지금은 ${hereName}에 있다.`;
      return { kind: 'move', title: `${hereName} 근처`, text: [msg], deltas: [], choices: this.paginate(ch) };
    }
    return this.hub();
  }
  /** 한 화면의 선택지를 최대 4개로 제한한다 (초과 시 3개 + 페이지 넘김) @param {any[]} choices */
  paginate(choices) {
    if (choices.length <= 4) return choices;
    const total = Math.ceil(choices.length / 3);
    const p = (((this.S.page || 0) % total) + total) % total;
    const slice = choices.slice(p * 3, p * 3 + 3);
    const label = p + 1 < total ? '다른 선택지 더 보기' : '처음 선택지로 돌아간다';
    return [...slice, { label, enabled: true, hint: `${p + 1}/${total}`, id: '@page:next' }];
  }
  /** 각 장소의 가장 가까운 이웃 id를 캐시한다 @param {string} id */
  nearestPlace(id) {
    if (!this.D._nearest) {
      const m = new Map();
      const all = [...this.places.keys()];
      for (const a of all) {
        let best = null, bestMin = Infinity;
        for (const b of all) {
          if (a === b) continue;
          const d = this.map.route(a, b)?.minutes ?? 999;
          if (d < bestMin) { bestMin = d; best = b; }
        }
        m.set(a, best);
      }
      this.D._nearest = m;
    }
    return this.D._nearest.get(id) || null;
  }
  /** 오늘 이 장소에서 할 수 있는 고유 행동이나 머묾 사건이 있는지 확인한다 @param {string} placeId */
  hasActivityToday(placeId) {
    const S = this.S;
    if (placeId === S.home) return true;
    for (const ax of Object.values(AXES)) if (ax.hub === placeId) return true;
    const origPlace = S.place, origNoRoll = this.noRoll, origIgnorePhase = this.ignorePhase;
    S.place = placeId;
    this.noRoll = true;
    this.ignorePhase = true;
    try {
      const dead = (/** @type {any} */ a) => (a.결과 || []).some((/** @type {any} */ r) => r.사건 && !r.조건 && !this.canFire(this.events.get(r.사건)));
      for (const a of this.D.actions.행동) {
        if (a.어디서 === '*' || !a.어디서.includes(placeId) || a.id.startsWith('any.')) continue;
        if (a.조사 && S.mem.includes(`나.조사.${a.조사}`)) continue;
        if (!this.test(a.보임) || dead(a)) continue;
        // 남은개수가 0이면 더 이상 할 수 없는 파밍 행동은 제외한다
        if (a.조건?.세계 && String(a.조건.세계).endsWith('.남은개수') && !this.test(a.조건)) continue;
        return true;
      }
      for (const e of this.D.events) {
        if (e.발동 !== '머묾' || !e.조건 || e.id === 'c02.card_unlock') continue;
        if (!JSON.stringify(e.조건).includes(`"${placeId}"`)) continue;
        if (this.canFire(e)) return true;
      }
      return false;
    } finally {
      S.place = origPlace;
      this.noRoll = origNoRoll;
      this.ignorePhase = origIgnorePhase;
    }
  }
  /** 현재 위치에서 실제 도보 거리순으로 가까운 장소 목록(오늘 사건·행동이 있는 곳만, 최대 8곳) @param {string} here */
  nearbyPlaces(here, limit = 8) {
    const avail = [...this.places.values()]
      .filter(p => p.id !== here && this.test(p.조건) && this.hasActivityToday(p.id))
      .map(p => ({ p, raw: this.map.route(here, p.id)?.minutes ?? 999, m: this.travelMinutes(here, p.id) }))
      .sort((a, b) => a.raw - b.raw);
    const out = avail.slice(0, limit);
    for (const x of avail.slice(limit)) {
      if (this.nearestPlace(x.p.id) === here) out.push(x);
    }
    return out;
  }
  /** 보이는 선택지: `보임`이 거짓이거나, `숨김`인데 요구가 거짓이면 뺀다 @param {any} e */
  options(e) {
    return (e.선택지 || [{ 문구: '계속' }]).filter((/** @type {any} */ o) => this.test(o.보임) && !(o.숨김 && !this.test(o.요구)));
  }
  /** @param {any} c */
  needText(c) {
    if (c.능력 || c.내능력) return `${c.능력 || c.내능력}이 있어야 한다`;
    if (c.물건) return `${this.items.get(c.물건)?.이름}이 있어야 한다`;
    if (c.쓰임 === '불') return '불을 피울 수단이 없다';
    if (c.쓰임 === '냄비') return '끓일 그릇이 없다';
    if (c.쓰임 === '불씨') return '불씨가 없다';
    if (c.자원) return `${c.자원}이 모자라다`;
    if ('물자리' in c) return '물을 담을 데가 없다';
    if ('용기' in c) return '물을 담을 그릇이 없다';
    if (c.때) return `${[].concat(c.때).join('이나 ')}에만 할 수 있다`;
    if (c.세계 && String(c.세계).endsWith('.남은개수')) return '더는 쓸 만한 게 남아 있지 않다';
    if (c.모두) return c.모두.filter((/** @type {any} */ x) => !this.test(x)).map((/** @type {any} */ x) => this.needText(x))[0] || '';
    return '지금은 할 수 없다';
  }
  hubActions() {
    const S = this.S;
    // 사건을 여는 행동은 그 사건이 더 일어날 수 없으면 숨긴다 (한 번뿐인 사건, 끝난 사건)
    const dead = (/** @type {any} */ a) => (a.결과 || []).some((/** @type {any} */ r) => r.사건 && !r.조건 && !this.canFire(this.events.get(r.사건)));
    const lockedGym = S.place === 'D-06' && this.w('대피소.D-06') !== '열림';
    const phonePct = (S.inst.phone || [100])[0];
    const laptopPct = (S.inst.laptop || [0])[0];
    return this.D.actions.행동.filter((/** @type {any} */ a) => {
      if (!(a.어디서 === '*' || a.어디서.includes(S.place))) return false;
      if (lockedGym && ['any.boil', 'any.cook', 'any.coffee'].includes(a.id)) return false;
      if (a.id.startsWith('any.charge_') && phonePct > 75) return false;
      if (a.id === 'any.charge_laptop' && laptopPct < 20) return false;
      if (a.조사 && S.mem.includes(`나.조사.${a.조사}`)) return false;
      return this.test(a.보임) && !dead(a);
    });
  }
  /** 오늘 쓸 수 있는 기운 상한: 추위와 아픔이 심할수록 하루에 할 수 있는 일이 준다 */
  maxEnergy() {
    const S = this.S;
    let e = 5;
    if (S.st.아픔 >= 2) e -= 2;
    else if (S.st.아픔 >= 1) e -= 1;
    if (S.st.추위 >= 2) e -= 1;
    return Math.max(2, e);
  }
  /** 이 행동이 하루 기운을 쓰는지 @param {any} a */
  costsEnergy(a) {
    if (this.S.day === 0 || a.조사) return false;
    const free = new Set(['any.pill', 'any.hotpack', 'any.patch', 'any.firstaid', 'any.warm', 'any.coffee', 'any.tablet', 'any.filter', 'any.radio', 'any.walkie', 'any.charge_pb', 'any.charge_pbbig', 'any.charge_laptop', 'any.spirits', 'any.sports', 'any.beer_soju', 'lab.sleep', 'dorm.gather', 'dorm.storage_talk']);
    if (free.has(a.id)) return false;
    return (a.시간 || 0) >= 20 || (a.결과 || []).some((/** @type {any} */ r) => r.사건);
  }
  /** 오늘 기운을 말로 표현 */
  energyLabel() {
    const e = this.S.energy ?? 5;
    if (e <= 0) return '기진맥진';
    if (e === 1) return '많이 지침';
    if (e <= 3) return '조금 지침';
    return '버틸 만함';
  }
  /** 거점 행동을 성격별로 묶어 한 화면 선택지를 5개 미만으로 유지한다 */
  hubGroups() {
    const S = this.S, pl = this.places.get(S.place);
    const exhausted = S.day >= 1 && (S.energy ?? 5) <= 0;
    const toChoice = (/** @type {any} */ a) => {
      const needEnergy = this.costsEnergy(a);
      const condOk = this.test(a.조건);
      const ok = condOk && !(exhausted && needEnergy);
      const hint = !condOk ? this.needText(a.조건) : (exhausted && needEnergy ? '오늘은 기운이 다 빠졌다' : (a.시간 ? this.roughTime(a.시간) : ''));
      return { label: a.이름, enabled: ok, hint, id: a.id };
    };
    const all = this.hubActions();
    const roomIds = new Set(['look.0', 'look.1', 'look.2', 'look.3']);
    const room = all.filter((/** @type {any} */ a) => roomIds.has(a.id)).map(toChoice);
    const dorm = S.place === 'DM-09' ? all.filter((/** @type {any} */ a) => !roomIds.has(a.id) && !a.id.startsWith('any.')).map(toChoice) : [];
    const here = S.place !== 'DM-09' ? all.filter((/** @type {any} */ a) => !a.id.startsWith('any.')).map(toChoice) : [];
    const care = all.filter((/** @type {any} */ a) => a.id.startsWith('any.')).map(toChoice);
    const safeBase = S.place === S.home || (pl?.잠자리 === '대피소' && this.w(`대피소.${S.place}`) === '열림');
    const hasBed = safeBase || !!(S.sleepIn && S.sleepIn.day === S.day && S.sleepIn.place === S.place);
    const canSleep = hasBed && (S.day === 0 ? S.min >= 21 * 60 : (S.min >= 17 * 60 || S.min < 6 * 60 || exhausted));
    const rest = [];
    if (!canSleep && S.day >= 1 && S.min < 17 * 60 && (pl?.실내 || safeBase)) rest.push({ label: '해 질 때까지 쉰다', enabled: true, hint: '저녁까지 · 기운 회복', id: '@rest' });
    if (safeBase && S.day >= 2 && !exhausted) {
      const enough = this.total('물', '마셔도 됨') >= 4 && this.total('먹을 것', '') >= 2;
      if (enough) rest.push({ label: '사흘 조용히 버틴다', enabled: true, hint: '사건이 생기면 멈춤', id: '@skip3' });
    }
    if (canSleep) {
      const sleepLabel = exhausted && safeBase && S.min < 17 * 60 ? '일찍 잠자리에 든다' : '여기서 잔다';
      rest.push({ label: sleepLabel, enabled: true, hint: this.sleepHint(), id: '@sleep' });
    }
    return {
      room: { title: '내 방을 둘러본다', desc: '방 안을 차근차근 살펴본다.', list: room },
      dorm: { title: '기숙사 안을 살핀다', desc: '복도와 공용 공간, 기숙사 주변을 둘러본다.', list: dorm },
      here: { title: `${pl?.이름 || S.place}을(를) 둘러본다`, desc: '이곳에서 할 수 있는 일을 고른다.', list: here },
      care: { title: '몸과 살림을 챙긴다', desc: '물을 끓이거나 음식, 몸 상태를 챙긴다.', list: care },
      rest: { title: '쉬거나 잔다', desc: '시간을 보내거나 잠자리에 든다.', list: rest },
    };
  }
  hub() {
    const S = this.S, pl = this.places.get(S.place);
    const exhausted = S.day >= 1 && (S.energy ?? 5) <= 0;
    const safeBase = S.place === S.home || (pl?.잠자리 === '대피소' && this.w(`대피소.${S.place}`) === '열림');
    const groups = this.hubGroups();
    if (typeof S.ui === 'string' && S.ui.startsWith('group:')) {
      const key = /** @type {keyof typeof groups} */ (S.ui.slice(6));
      const g = groups[key];
      if (g && g.list.length) {
        return { kind: 'hub', title: g.title, text: [g.desc], deltas: [], choices: this.paginate([...g.list, { label: '돌아간다', enabled: true, hint: '', id: '@back' }]) };
      }
      S.ui = 'hub';
    }
    const acts = [];
    const addGroup = (/** @type {string} */ key, /** @type {string} */ label, /** @type {any[]} */ list, /** @type {string} */ unit) => {
      if (list.length === 1) acts.push(list[0]);
      else if (list.length >= 2) acts.push({ label, enabled: list.some(x => x.enabled), hint: `${list.length}${unit}`, id: `@group:${key}` });
    };
    addGroup('room', '내 방을 둘러본다', groups.room.list, '곳 남음');
    addGroup('dorm', '기숙사 안을 살핀다', groups.dorm.list, '가지');
    if (groups.here.list.length <= 1) acts.push(...groups.here.list);
    else acts.push({ label: '이곳을 둘러본다', enabled: groups.here.list.some(x => x.enabled), hint: `${groups.here.list.length}가지`, id: '@group:here' });
    addGroup('care', '몸과 살림을 챙긴다', groups.care.list, '가지');
    if (S.place !== S.home && (exhausted || S.day === 0 || S.min >= 17 * 60)) {
      const hm = this.travelMinutes(S.place, S.home);
      const hName = this.places.get(S.home)?.이름 || '기숙사';
      acts.push({ label: `${hName}으로 돌아간다`, enabled: hm !== null, hint: hm !== null ? this.roughTime(hm) : '갈 수 없다', id: '@home' });
    }
    if (!(S.place !== S.home && exhausted)) {
      acts.push({ label: '다른 곳으로 간다', enabled: !exhausted, hint: exhausted ? '기운이 없어 멀리 못 간다' : '', id: '@move' });
    }
    addGroup('rest', '쉬거나 잔다', groups.rest.list, '가지');
    const text = [this.fill(pl?.설명 || '')];
    if (S.note && S.note.at === `${S.day}:${S.min}`) text.push(...S.note.text);
    for (const sp of pl?.특별 || []) if (this.test(sp.조건)) text.push(this.fill(sp.덧붙임));
    if (S.day >= 1) {
      if (S.energy === 1) text.push('슬슬 다리에 힘이 풀리고 한기가 올라온다. 오늘은 한 가지 일 정도만 더 할 수 있겠다.');
      else if (S.energy <= 0) text.push(safeBase ? '몸이 얼고 기운이 다 빠졌다. 오늘은 더 움직이기 어렵다. 이불을 덮고 쉬어야겠다.' : '몸이 얼고 기운이 다 빠졌다. 더 돌아다니기 어렵다. 기숙사로 돌아가 쉬어야겠다.');
    }
    return { kind: 'hub', title: pl?.이름 || S.place, text, deltas: [], choices: this.paginate(acts) };
  }
  sleepHint() {
    const S = this.S, pl = this.places.get(S.place);
    if (S.sleepIn && S.sleepIn.day === S.day && S.sleepIn.place === S.place) return S.sleepIn.where;
    if (pl?.잠자리 === '내 방') return '내 방';
    if (pl?.잠자리 === '대피소' && this.w(`대피소.${S.place}`) === '열림') return '대피소';
    return pl?.실내 ? '불 꺼진 건물 안' : '바깥';
  }
  /** @param {string} a @param {string} b */
  travelMinutes(a, b) {
    const r = this.map.route(a, b);
    if (!r) return null;
    let m = r.minutes;
    const t = this.S.min % 1440;
    const hasLight = Object.keys(this.S.items).some(id => this.items.get(id)?.쓰임?.빛);
    if (t >= 17 * 60 + 30 || t < 7 * 60 + 40) m *= hasLight ? 1.3 : 2;
    if (this.S.st.아픔 >= 2) m *= 1.5;
    const load = this.carried();
    if (!this.S.items.bicycle) {
      if (load >= 20) m *= 1.5; else if (load >= 10) m *= 1.2;
    }
    return Math.max(10, Math.ceil(m / 10) * 10);
  }
  /** 선택지에 드는 시간: `시간` 칸, 없으면 맞는 첫 갈래의 `시간` 효과 @param {any} c */
  choiceMinutes(c) {
    if (c.시간) return c.시간;
    const g = (c.갈래 || []).find((/** @type {any} */ g) => this.test(g.조건));
    const t = (g?.결과 || []).find((/** @type {any} */ x) => x.시간 !== undefined && !x.조건);
    return t ? t.시간 : 0;
  }
  /** 정확한 시간 글: 10분, 1시간, 1시간 30분 @param {number} m */
  durText(m) {
    const h = Math.floor(m / 60), mm = m % 60;
    return [h ? `${h}시간` : '', mm ? `${mm}분` : ''].filter(Boolean).join(' ');
  }
  /** @param {number} m */
  roughTime(m) {
    if (m < 60) return `${Math.max(10, Math.round(m / 10) * 10)}분쯤`;
    const h = Math.round(m / 30) / 2, whole = Math.floor(h);
    return `${h % 1 ? `${whole}시간 반` : `${whole}시간`}쯤`;
  }

  // ───────────────────────── 고르기
  /** @param {number} i */
  choose(i) {
    const S = this.S;
    const sc = this.scene();
    const c = sc.choices[i];
    if (!c || !c.enabled) return;
    if (sc.kind === 'ending') return;
    if (c.id === '@page:next') { S.page = (S.page || 0) + 1; return; }
    S.page = 0;
    if (sc.kind === 'result') {
      if (S.resultQueue && S.resultQueue.length) { S.result = S.resultQueue.shift(); return; }
      S.result = null;
      this.afterStep();
      return;
    }
    if (sc.kind === 'event' && sc.choices.length > 1) { S.stats.결정++; S.stats.결정오늘++; }
    if (sc.kind === 'event') {
      const e = this.currentEvent();
      const opts = this.options(e);
      const o = opts[c.evIdx ?? i];
      S.queue.shift(); S.ui = 'hub';
      const res = this.runChoice(o, e.제목);
      if (res.text.length || res.deltas.length) S.result = res;
      this.afterStep();
      return;
    }
    if (sc.kind === 'move') {
      if (c.id === '@local') { S.ui = 'move:local'; return; }
      if (c.id === '@move') { S.ui = 'move'; return; }
      if (!c.id) {
        const wasPassing = !!S.passing;
        S.passing = false;
        S.ui = 'hub';
        if (wasPassing) { this.trigger('머묾'); this.afterStep(); }
        return;
      }
      S.passing = !!c.axis;
      S.ui = c.axis ? 'move:local' : 'hub';
      this.travel(c.id, !!c.axis);
      this.afterStep();
      return;
    }
    // 거점 행동
    if (c.id === '@back') { S.ui = 'hub'; return; }
    if (typeof c.id === 'string' && c.id.startsWith('@group:')) { S.ui = c.id.slice(1); return; }
    S.ui = 'hub';
    if (c.id === '@home') { this.travel(S.home); this.afterStep(); return; }
    if (c.id === '@move') { S.ui = 'move'; return; }
    if (c.id === '@rest') {
      if (S.min < 17 * 60) S.min = 17 * 60;
      const before = S.energy ?? 5;
      S.energy = Math.min(this.maxEnergy(), before + 1);
      const msg = S.energy > before
        ? '저녁 무렵까지 조용히 쉬었다. 한숨 돌리고 나니 기운이 조금 돌아온다.'
        : '저녁 무렵까지 조용히 쉬며 체력을 아꼈다.';
      S.note = { at: `${S.day}:${S.min}`, text: [msg] };
      this.flushDue();
      this.afterStep();
      return;
    }
    if (c.id === '@skip3') { this.skipDays(3); return; }
    if (c.id === '@sleep') { this.sleep(false); return; }
    const a = this.D.actions.행동.find((/** @type {any} */ x) => x.id === c.id);
    if (a.조사) { this.pushResults(this.investigate(a.조사)); this.trigger('머묾'); this.afterStep(); return; }
    if (this.costsEnergy(a)) S.energy = Math.max(0, (S.energy ?? 5) - 1);
    if (a.id === 'any.coffee' || a.id === 'any.sports') S.energy = Math.min(this.maxEnergy(), (S.energy ?? 5) + 1);
    S.last[a.id] = S.day;
    const res = this.runChoice(a, a.이름);
    if (res.text.length || res.deltas.length) S.result = res;
    if (a.사건덱) this.trigger('행동', { 덱: a.사건덱 });
    this.trigger('머묾');
    this.afterStep();
  }
  /** 선택지 또는 행동 하나를 실행 @param {any} o @param {string} title */
  runChoice(o, title) {
    const S = this.S, text = [], deltas = [];
    if (o.대가) deltas.push(...this.apply(o.대가));
    if (o.시간) this.pass(o.시간);
    deltas.push(...this.apply(o.결과));
    if (o.글) text.push(this.fill(o.글));
    for (const g of o.갈래 || []) if (this.test(g.조건)) { deltas.push(...this.apply(g.결과)); if (g.글) text.push(this.fill(g.글)); break; }
    if (o.판정) {
      const p = this.chance(o.판정);
      const ok = rand(S) < p;
      deltas.push(...this.apply(ok ? o.판정.성공 : o.판정.실패));
      const t = ok ? o.판정.성공글 : o.판정.실패글;
      if (t) text.push(this.fill(t));
      if (!ok && o.판정.실패갈래) {
        const g = pickWeighted(S, o.판정.실패갈래, (/** @type {any} */ x) => x.무게);
        deltas.push(...this.apply(g.결과));
        if (g.글) text.push(this.fill(g.글));
      }
    }
    return { title, text, deltas };
  }
  /** 판정 확률 (사건.md 12-1) @param {any} j */
  chance(j) {
    let p = j.기본;
    for (const b of j.보정 || []) if (this.test(b.조건)) p += b.더함;
    if (this.S.st.아픔 >= 2) p -= 0.1;
    if (this.S.st.스트레스 >= 2) p -= 0.1;
    const [lo, hi] = j.범위 || [0.05, 0.95];
    return Math.max(lo, Math.min(hi, p));
  }
  /** @param {string} to @param {boolean} [passing] 경유 중이면 도착 머묾 사건을 보류한다 */
  travel(to, passing = false) {
    const S = this.S, r = this.map.route(S.place, to);
    const m = this.travelMinutes(S.place, to);
    if (!r || m === null) return;
    const edgeIds = r.edges.map(e => `${e.a}~${e.b}`).concat(r.edges.map(e => `${e.b}~${e.a}`));
    this.pass(m);
    const note = [];
    if (this.atHome()) { this.pourHome(); const t = this.packOut(); if (t > 0) note.push(`나서기 전에 마실 물 ${fmt(t)}L를 물병에 챙겼다.`); }
    S.from = S.place;
    S.place = to;
    if (this.atHome()) { const t = this.pourHome(); if (t > 0) note.push(`들고 온 물 ${fmt(t)}L를 방의 그릇에 옮겨 부었다.`); }
    S.note = note.length ? { at: `${S.day}:${S.min}`, text: note } : null;
    this.trigger('통과', { 길: edgeIds });
    if (!passing) this.trigger('머묾');
  }
  /** 첫날 "내 환경 조사" (시작 소지품.md 5절). 성향은 별도 페이지로 나눠 가독성을 높인다 @param {string} where */
  investigate(where) {
    const S = this.S, found = S.hidden[where] || [];
    this.pass(조사곳시간[where] || 20);
    if (!S.mem.includes(`나.조사.${where}`)) S.mem.push(`나.조사.${where}`);
    delete S.hidden[where];
    const pages = [];
    const text = [], deltas = [];
    const plain = found.filter(x => x.물건);
    const traitItems = found.filter(x => x.성향);
    const intro = {
      '지갑과 폰': '지갑을 열고 폰 상태를 살핀다.',
      '책상과 서랍': '폰 불빛에 기대 책상 서랍을 하나씩 열어 본다.',
      '침대 밑과 옷장': '침대 밑 상자를 끌어내고 옷장 안쪽까지 손을 넣어 본다.',
      '룸메이트 자리': '방학이라 짐을 뺀 룸메이트 자리다. 남의 자리라 손이 조금 망설여진다.',
      '층 공용 공간': '복도 끝 휴게실과 공용 주방에 가 본다.',
      '같은 층 사람들': '복도에 나가 본다.',
    }[where];
    if (intro) text.push(intro);
    if (where === '지갑과 폰') {
      const cashRow = plain.find(x => x.물건 === 'cash');
      const otherPlain = plain.filter(x => x.물건 !== 'cash');
      if (cashRow) {
        const d = this.gain('cash', cashRow.수);
        deltas.push(...d);
        text.push(`학생증과 체크카드 사이에 비상용 지폐가 몇 장 끼워져 있다. (${Math.round(S.res.현금).toLocaleString('ko-KR')}원)`);
      } else {
        text.push('학생증과 체크카드뿐이다. 지폐 칸은 비어 있다. 정전이라 단말기가 먹통일 텐데 현금이 한 푼도 없다.');
      }
      if (otherPlain.length) {
        const names = otherPlain.map(x => this.items.get(x.물건).이름);
        text.push(`${names.join(', ')}${받침(names[names.length - 1]) ? '이' : '가'} 나온다.`);
        for (const x of otherPlain) deltas.push(...this.gain(/** @type {string} */ (x.물건), x.수));
      }
      const phonePct = Math.round((S.inst.phone || [50])[0]);
      const sig = this.w('신호.DM-09') === '있음' ? '신호는 간신히 잡히지만 데이터가 느리다' : '신호는 이미 끊겨 있다';
      text.push(`폰 배터리는 ${phonePct}% 남았다. ${sig}.`);
    } else if (plain.length) {
      const names = plain.map(x => this.items.get(x.물건).이름);
      text.push(`${names.join(', ')}${받침(names[names.length - 1]) ? '이' : '가'} 나온다.`);
      for (const x of plain) deltas.push(...this.gain(/** @type {string} */ (x.물건), x.수));
    }
    if (where === '층 공용 공간') {
      text.push('공용 주방 인덕션은 불이 들어오지 않는다. 찬장과 세탁실 선반을 훑어본다. 휴게실 정수기 안에는 물이 조금 남아 있는 것 같다.');
      deltas.push(...this.rollTable('dorm_laundry'), ...this.rollTable('dorm_kitchen'));
    }
    if (where === '같은 층 사람들') {
      text.push('방학이라 복도에 나와 있는 사람은 몇 되지 않는다. 옆방 4학년 지훈 선배와 눈이 마주쳐 인사를 나눈다. "이거 오래가면 어떡하냐."');
      text.push('복도 끝 방 세진 선배는 차 키를 만지작거린다. 졸업 전 짐을 빼려고 부모님 차를 끌고 왔는데 발이 묶였다고 한다. 맞은편 방 동기 도윤이는 캠핑 버너를 들어 보이며 웃는다. "나는 이거 있어서 괜찮아."');
      deltas.push(...this.relate('jihun', '얼굴만 앎'), ...this.relate('sejin', '얼굴만 앎'), ...this.relate('doyun', '얼굴만 앎'));
    }
    if (!plain.length && !traitItems.length && !['지갑과 폰', '층 공용 공간', '같은 층 사람들'].includes(where)) {
      text.push('딱히 쓸 만한 것은 없다.');
    }
    if (text.length || deltas.length) pages.push({ title: where, text, deltas });
    for (const x of traitItems) {
      const tr = this.traits.get(x.성향);
      const tText = [], tDeltas = [];
      if (tr.찾음) tText.push(tr.찾음);
      for (const row of tr.물건 || []) if (rand(S) < row.확률) tDeltas.push(...this.gain(row.물건, rollRange(S, row.수)));
      for (const ab of tr.제공능력 || []) if (!S.abil.includes(ab)) { S.abil.push(ab); tDeltas.push(`+${ab}`); }
      pages.push({ title: `${where} — 눈에 띈 것`, text: tText, quote: tr.회상 || '', deltas: tDeltas });
    }
    return pages;
  }

  /** 행동 하나가 끝날 때마다: 밤이 깊어지면 그 자리에서 잠든다 */
  afterStep() {
    const S = this.S;
    this.pourHome();
    if (S.end || S.result || (S.resultQueue && S.resultQueue.length) || S.queue.length || S.ui === 'event') return;
    // `이어짐` 사건(첫날 밤처럼 장면이 이어지는 것)은 그사이 할 일이 없으므로 그 시각까지 시간을 건너뛴다
    const next = S.sched.filter(x => x.day === S.day && this.events.get(x.ev)?.이어짐 && this.canFire(this.events.get(x.ev))).sort((a, b) => a.min - b.min)[0];
    if (next) { S.min = Math.max(S.min, next.min); this.flushDue(); return; }
    const limit = S.day === 0 ? 24 * 60 : 21 * 60;
    const plannedSleep = !!(S.sleepIn && S.sleepIn.day === S.day && S.sleepIn.place === S.place);
    if (S.min >= limit) this.sleep(!plannedSleep);
  }

  // ───────────────────────── 밤 (방향과 스키마 3-1, 3-2)
  /** @param {boolean} forced @param {boolean} [quiet] */
  sleep(forced, quiet = false) {
    const S = this.S, R = S.res;
    const nightDay = S.day, nightMin = S.min;
    const text = [], deltas = [];
    if (forced) text.push('날이 저물고 기온이 뚝 떨어졌다. 더 움직일 기운이 없어 그 자리에 몸을 웅크린다.');
    const where = this.sleepHint();
    // 0일 밤: 저녁을 먹었고 수돗물도 자정까지 나왔다. 물과 먹을 것은 줄지 않는다
    const firstNight = S.day === 0;
    if (firstNight) text.push('저녁은 먹었고, 물은 수도에서 마셨다. 그래도 잠이 쉽게 오지 않는다.');
    // 1. 물: 마셔도 됨 → 끓여야 함 → 생활용 순서
    let need = firstNight ? 0 : 2;
    /** @type {string[]} */
    const drank = [];
    for (const k of 물표시) {
      const t = this.take(k, need);
      if (t <= 0) continue;
      need -= t; drank.push(k);
      deltas.push(`물 −${fmt(t)}L (${k})`);
      const risk = k === '끓여야 함' ? 0.3 : k === '생활용' ? 0.1 : 0;
      if (risk && rand(S) < risk) S.sched.push({ ev: 'c03.D1', day: S.day + 1, min: DAY_START + randInt(S, 0, 3) * 60 });
    }
    if (drank.includes('끓여야 함') || drank.includes('생활용')) text.push('마실 물이 모자라 끓이지 않은 물을 마셨다. 비릿한 맛이 혀에 남는다.');
    if (need > 1.5) {
      S.dry++;
      if (where !== '내 방' && this.total('물', '마셔도 됨') + R.방물['마셔도 됨'] > 0) text.push('마실 물은 방에 두고 나왔다.');
      text.push(S.dry >= 3 ? '며칠째 물을 제대로 마시지 못했다. 머리가 지끈거리고 손끝이 떨린다.' : S.dry === 2 ? '이틀째 물을 거의 마시지 못했다. 머리가 띵하고 소변 색이 짙다.' : '마실 물이 없다. 입술이 갈라지고, 침을 삼킬 때마다 목이 따끔하다.');
      // 하루는 버틴다. 이틀째부터 몸이 상한다 (방향과 스키마 3-2)
      if (S.dry >= 2) deltas.push(...this.addState('아픔', 1)); else deltas.push(...this.addState('스트레스', 1));
      if (S.dry >= 4 && rand(S) < 0.5) { S.end = { id: 'death', 까닭: '목마름' }; }
    } else S.dry = 0;
    // 2. 먹을 것: 상하기 쉬움 → 바로 먹는 것
    let food = firstNight ? 0 : 1;
    // 함께 지내는 사람과 동물의 몫 (먹음). 동물은 마음만 덥힌다(아래)
    const eaters = S.with.map(x => this.npcs.get(x)).filter(n => n?.먹음);
    const pets = eaters.filter(n => n.동물);
    if (!firstNight && eaters.length) {
      for (const n of eaters) food += n.먹음;
      const 이름 = eaters.map(n => n.이름).join(', ');
      text.push(`${이름} 몫까지 먹을 것을 나눴다.`);
    }
    const meal = food;
    R.상함.sort((a, b) => a.날 - b.날);
    for (const lot of R.상함) { const t = Math.min(food, lot.양); lot.양 -= t; food -= t; }
    R.상함 = R.상함.filter(x => x.양 > 0.01);
    const t2 = Math.min(food, R.먹을것['']); R.먹을것[''] -= t2; food -= t2;
    if (!firstNight && food < meal) deltas.push(`먹을 것 −${fmt(meal - food)}일분`);
    if (food > 0.5) {
      S.hungry++;
      if (R.먹을것['익혀야 함'] > 0) text.push('쌀은 있는데 익힐 불도 냄비도 없다. 생쌀 봉지를 바라보다 빈속으로 누웠다.');
      else text.push(S.hungry >= 3 ? '며칠째 제대로 먹지 못했다. 몸에 힘이 들어가지 않는다.' : '먹을 것이 없어 굶었다. 배 속이 쓰리다.');
      if (S.hungry <= 2) deltas.push(...this.addState('스트레스', 1));
      else if (S.hungry % 3 === 0) deltas.push(...this.addState('아픔', 1));
    } else S.hungry = 0;
    // 상한 음식
    const spoiled = R.상함.filter(x => x.날 <= S.day + 1).reduce((s, x) => s + x.양, 0);
    if (spoiled > 0) { R.상함 = R.상함.filter(x => x.날 > S.day + 1); text.push('냉장고에서 가져온 음식에서 시큼한 냄새가 난다. 아깝지만 버렸다.'); deltas.push(`먹을 것 −${fmt(spoiled)}일분 (상하기 쉬움)`); }
    // 3. 씻기와 화장실: 생활용 2L, 없으면 끓여야 함
    let wash = 0;
    if (firstNight || where === '대피소') wash = 2;
    else for (const k of ['생활용', '끓여야 함']) {
      const t = this.take(k, (where === '내 방' ? 2 : 0.5) - wash);
      if (t <= 0) continue;
      wash += t; deltas.push(`물 −${fmt(t)}L (${k})`);
    }
    if (wash >= 1 || (where !== '내 방' && wash > 0)) S.dirty = 0; else S.dirty++;
    if (!firstNight) {
      if (where === '대피소') text.push('대피소 화장실 앞에 줄을 서서 겨우 손과 얼굴을 씻었다.');
      else if (where === '내 방') { if (wash >= 2) text.push('받아 둔 물로 얼굴과 손을 닦고, 쓰고 난 물은 변기에 부었다.'); else if (wash >= 1) text.push('물이 모자라 수건을 적셔 얼굴만 겨우 닦았다.'); }
      else if (wash > 0) text.push('들고 있던 물을 조금 덜어 손만 헹궜다.');
    }
    if (S.dirty >= 3) { text.push('며칠째 씻지 못했다. 몸에서 나는 냄새에 이제 익숙해졌다는 게 더 싫다.'); if (rand(S) < 0.15) S.sched.push({ ev: 'p.sick', day: S.day + 1, min: DAY_START + 60 }); }
    // 4. 추위
    let cold = firstNight ? 0 : 1;
    const why = [];
    if (firstNight && where === '내 방') why.push('방에는 아직 난방의 온기가 남아 있다');
    if (where === '바깥') { cold = 2; why.push('찬 바람을 그대로 맞으며 밤을 보냈다'); }
    if (where === '대피소') {
      const warmShelter = this.warmth(false);
      if (this.w('기온') === '풀림') { cold = -1; why.push('날이 조금 풀려 대피소 안이 한결 덜 차다'); }
      else if (this.w('기온') === '영하' && warmShelter < 2 && rand(S) < 0.2) { cold = 1; why.push('대피소 높은 천장 아래 영하의 냉기가 바닥으로 가라앉는다'); }
      else { cold = 0; why.push('대피소는 사람이 많아 공기가 조금 덜 차다'); }
    }
    if (where === '차 안') { cold = -1; why.push('히터 바람이 밤새 발끝을 데웠다'); if (rand(S) < 0.3) S.queue.push('c03.D3'); }
    if (!firstNight && where !== '차 안' && where !== '대피소') {
      if (this.w('기온') === '풀림') { cold -= 1; why.push('밤기온이 조금 풀렸다'); }
      if (this.w('기온') === '영하') why.push(where === '바깥' ? '영하의 밤, 땅에서 올라오는 냉기가 뼛속까지 스민다' : '영하의 밤, 냉기가 벽을 타고 스민다');
      const warm = this.warmth(where === '내 방');
      const bedding = where === '내 방' && Object.keys(S.items).some(id => this.stays(id) && this.items.get(id)?.쓰임?.보온성);
      if (warm >= 5) { cold -= 2; why.push(bedding ? '옷과 이불을 겹겹이 덮어 몸을 지켰다' : '가진 옷을 겹겹이 껴입어 몸을 지켰다'); }
      else if (warm >= 3) { cold -= 1; why.push(bedding ? '외투를 입은 채 이불을 덮고 잤다' : '외투 깃을 세우고 몸을 잔뜩 웅크렸다'); }
      else if (warm >= 2) why.push(bedding ? '이불 한 장과 외투로는 새벽 냉기를 다 막지 못했다' : '외투 하나로는 냉기를 다 막지 못했다');
      else why.push(bedding ? '덮을 것이 변변찮아 밤새 몸을 웅크렸다' : '덮을 것이 없어 밤새 몸을 웅크렸다');
    }
    const 곁 = S.sleepIn && S.sleepIn.day === S.day && S.sleepIn.place === S.place ? S.sleepIn.곁 || [] : [];
    const people = [...new Set([...S.with, ...곁])].filter(x => !this.npcs.get(x)?.동물);
    const together = people.length > 0 || (where === '내 방' && this.w(`동.${S.home}.모임`) === '모임:플레이어');
    if (together) { cold -= 1; why.push(people.length ? `${와과(people.map(x => this.npcs.get(x).이름).join(', '))} 등을 맞대고 잤다` : '복도 사람들과 한방에 모여 서로의 온기로 잤다'); }
    for (const n of pets) why.push(`${이가(n.이름)} 품에 파고들어 밤새 가르릉거렸다`);
    if (where === '대피소') {
      const sickP = this.w('대피소.D-06.병') === '유행' ? 0.22 : (S.day >= 15 ? 0.06 : 0);
      if (sickP && rand(S) < sickP) S.sched.push({ ev: 'p.sick', day: S.day + 1, min: DAY_START + 120 });
    }
    if (why.length) text.push(`${why.join('. ')}.`);
    deltas.push(...this.addState('추위', cold));
    if (!firstNight && S.st.추위 >= 2 && this.w('기온') === '영하' && rand(S) < 0.08) {
      S.sched.push({ ev: 'p.sick', day: S.day + 1, min: DAY_START + 60 });
    }
    // 5. 회복과 마음
    if (S.st.아픔 > 0 && need <= 0.5 && food <= 0.5 && S.st.추위 <= 1 && rand(S) < 0.22) { text.push('푹 자고 나니 몸이 한결 가볍다.'); deltas.push(...this.addState('아픔', -1)); }
    if (S.st.스트레스 > 0 && (together || pets.length) && food <= 0.5 && rand(S) < 0.35) { text.push('어둠 속에서 곁의 숨소리가 들린다. 혼자가 아니라는 사실만으로 가슴을 누르던 무게가 조금 덜어진다.'); deltas.push(...this.addState('스트레스', -1)); }
    if (!together && !pets.length && S.day >= 3 && rand(S) < 0.2) { text.push('칠흑 같은 어둠 속에 혼자 누워 있으니 정적이 귀를 먹먹하게 울린다. 바깥세상은 아직 그대로일까. 집은 무사할까.'); deltas.push(...this.addState('스트레스', 1)); }
    // 다음 날
    S.stats.날마다결정.push(S.stats.결정오늘); S.stats.결정오늘 = 0;
    S.day += 1; S.min = DAY_START; S.randToday = 0; S.ui = 'hub';
    this.newDay();
    const 날 = this.w('날씨');
    const 아침 = where === '차 안'
      ? { 맑음: '성애 낀 차창 너머로 하늘이 시리도록 맑다. 아무 일도 없었다는 듯 태양이 뜬다.', 흐림: '김 서린 차창 너머로 납빛 하늘이 낮게 내려앉아 있다.', 눈: '밤새 소리 없이 내린 눈이 앞유리를 하얗게 덮어 버렸다.', 강풍: '겨울바람이 차체를 흔들며 윙윙 지나간다.' }
      : where === '바깥'
      ? { 맑음: '눈을 뜨니 하늘이 시리도록 맑다. 불 꺼진 건물들 위로 겨울 햇빛만 무심하게 쏟아진다.', 흐림: '눈을 뜨니 잿빛 하늘이 캠퍼스 위로 무겁게 내려앉아 있다.', 눈: '밤새 내린 눈이 외투 위에 얇게 쌓여 있다. 온 세상이 하얗게 얼어붙었다.', 강풍: '칼바람이 빈 나뭇가지를 거칠게 흔들며 지나간다.' }
      : where === '대피소'
        ? { 맑음: '높은 체육관 창으로 차가운 아침 햇빛이 비스듬히 떨어진다.', 흐림: '높은 창 너머 하늘이 종일 어둑할 듯한 잿빛이다.', 눈: '출입문 앞에 밤새 내린 눈이 수북이 쌓였다.', 강풍: '바람에 체육관 지붕이 낮게 웅웅 울린다.' }
        : { 맑음: '아침 하늘이 시리도록 맑다. 모든 걸 꺼뜨린 태양이 아무 일도 없었다는 듯 창문으로 쏟아진다.', 흐림: '하늘이 낮게 내려앉았다. 불 없는 방 안이 대낮에도 어스름하다.', 눈: '밤새 눈이 내려 창틀에 하얗게 쌓였다. 바깥은 발소리 하나 없이 고요하다.', 강풍: '창문이 바람에 덜컹거린다. 빈 건물 전체가 낮게 신음하는 것 같다.' };
    const morningText = [아침[/** @type {keyof typeof 아침} */ (날)] || ''].filter(Boolean);
    const morningDeltas = [];
    const 소문 = this.rumors();
    if (소문.length) morningText.push(where === '바깥' || where === '차 안' ? '돌아다니다 보니 사람들 말이 귀에 들어온다.' : '아침, 사람들이 수군거리는 소리가 들린다.', ...소문);
    const before = S.sum.평판;
    this.summarize();
    if (before !== S.sum.평판) morningDeltas.push(`평판: ${before} → ${S.sum.평판}`);
    if (S.st.아픔 >= 3 && !S.end) S.queue.unshift('p.weak');
    this.flushDue();
    this.trigger('때');
    if (S.day >= 75 && !S.end) S.end = { id: 'survive' };
    const nightPage = { title: `${nightDay}일차 밤 (${where})`, text: text.filter(Boolean), deltas, clock: { day: nightDay, min: Math.min(nightMin, 23 * 60 + 50), phase: '밤' } };
    const morningPage = { title: `${S.day}일차 아침`, text: morningText, deltas: morningDeltas, clock: { day: S.day, min: DAY_START, phase: '아침' } };
    if (!quiet) this.pushResults([nightPage, morningPage]);
    return { nightPage, morningPage };
  }
  /** 아무 일 없는 날을 건너뛴다 (게임성.md 규칙 2). 사건이 생기거나 자원이 모자라면 멈춘다 @param {number} maxDays */
  skipDays(maxDays) {
    const S = this.S, startDay = S.day, startSick = S.st.아픔;
    const allDeltas = [], notes = [];
    let passed = 0, reason = '';
    for (let k = 0; k < maxDays; k++) {
      const { morningPage } = this.sleep(false, true);
      passed++;
      if (morningPage.deltas.length) allDeltas.push(...morningPage.deltas);
      if (morningPage.text.length > 1) notes.push(...morningPage.text.slice(1));
      if (S.end) break;
      if (S.queue.length) { reason = '중간에 일이 생겨 밖으로 나섰다.'; break; }
      if (S.st.아픔 > startSick) { reason = '몸 상태가 나빠져 쉬기를 멈췄다.'; break; }
      if (this.total('물', '마셔도 됨') < 2 || this.total('먹을 것', '') < 1) { reason = '물이나 먹을 것이 바닥을 드러내 쉬기를 멈췄다.'; break; }
    }
    const summary = [`${startDay}일차부터 ${passed}일 동안 조용히 버텼다.`];
    if (reason) summary.push(reason);
    summary.push(...notes);
    this.pushResults([{ title: `${passed}일 경과 (${S.day}일차 아침)`, text: summary, deltas: allDeltas, clock: { day: S.day, min: DAY_START, phase: '아침' } }]);
  }
  /** 등록부에서 이 기억의 항목 @param {string} m */
  memEntry(m) { return this.D.registry.기억.find((/** @type {any} */ x) => wild(x.패턴, m)); }
  /** 요약 값 (사건.md 6-4). 매일 밤 다시 계산한다 */
  summarize() {
    const S = this.S;
    // 평판: 평판+ 기억과 평판− 기억의 합. 숨길 수 있는 일(소문이 있는 기억)은 들켰을 때(알림)만 센다
    let rep = 0;
    for (const m of S.mem) {
      if (m.startsWith('알림:')) continue;
      const x = this.memEntry(m);
      if (x?.평판 === '+') rep += 1;
      if (x?.평판 === '-' && (!x.소문 || S.mem.includes(`알림:${m}`))) rep -= 1;
    }
    S.sum.평판 = rep <= -1 ? '조심해야 함' : rep >= 2 ? '믿을 만함' : '모름';
    const people = S.with.filter(x => !this.npcs.get(x)?.동물).length;
    S.sum.무리 = people >= 3 ? '무리' : people >= 1 ? '둘셋' : '혼자';
    S.sum.거점 = this.w(`동.${S.home}.모임`) === '모임:플레이어' ? '자리 잡음' : this.homeCap() > 0 || S.items.blanket || S.items.blanket_thick ? '임시' : '없음';
    // 살림: 물(마실 것 하루 2L)·먹을 것·연료가 며칠분인지
    const days = Math.min(this.total('물', '마셔도 됨') / 2, this.total('먹을 것'), this.total('연료') + 1);
    S.sum.살림 = days >= 5 ? '넉넉' : days >= 2 ? '빠듯' : '바닥';
  }
  /** 밤사이 퍼진 소문: 들킨 일(알림)마다 한 번 @returns {string[]} */
  rumors() {
    const S = this.S, out = [];
    for (const m of S.mem) {
      if (!m.startsWith('알림:') || S.rumored.includes(m)) continue;
      S.rumored.push(m);
      const t = this.memEntry(m.slice(3))?.소문;
      if (t) out.push(t);
    }
    return out;
  }
  /** 아침: 날씨, 기온, 캠퍼스 시계, 맡기기 */
  newDay() {
    const S = this.S;
    S.energy = this.maxEnergy();
    S.기온어제 = this.w('기온');
    const warmish = S.day >= 40 ? 0.3 : 0.15;
    const r = rand(S);
    const 기온 = r < warmish ? '풀림' : r < warmish + 0.35 ? '영하 근처' : '영하';
    this.setW('기온', 기온);
    this.setW('날씨', pickWeighted(S, [['맑음', 5], ['흐림', 3], ['눈', 1], ['강풍', 1]], x => /** @type {number} */ (x[1]))?.[0]);
    this.setW('길:J-126~J-124', this.w('날씨') === '눈' || (기온 === '영하' && S.기온어제 === '풀림') ? '얼음' : '열림');
    this.setW('연못.표면', 기온 === '풀림' ? '녹아 있음' : S.기온어제 === '풀림' ? '살얼음' : '얼어 있음');
    // 캠퍼스 시계: 등록부의 "날짜로 바뀜"
    for (const k of this.D.registry.세계키) if (k['날짜로 바뀜']?.[String(S.day)]) this.setW(k.패턴, k['날짜로 바뀜'][String(S.day)]);
    // 맡기기: 함께 지내는 사람이 아침마다 물을 끓여 둔다
    if (S.with.includes('amar') && S.res.물['끓여야 함'] > 0 && (S.res.연료.가스 >= 0.2 || S.res.연료.땔감 >= 0.2)) S.queue.push('p.amar_boil');
  }

  endingScene() {
    const S = this.S, id = S.end.id;
    const e = this.events.get(`end.${id}`);
    const text = e ? this.body(e) : [];
    if (id === 'survive') text.push(...this.epilogue());
    if (id === 'death') text.unshift(`${S.day}일차, ${this.places.get(S.place)?.이름 || ''}.`);
    // 떠나는 엔딩: 함께 지내던 사람도 같이 간다
    const 사람 = S.with.filter(x => !this.npcs.get(x)?.동물).map(x => this.npcs.get(x).이름);
    if (e?.떠남 && 사람.length) text.splice(1, 0, `${사람.join(', ')}도 함께였다.`);
    const tone = id === 'survive' ? 'good' : id === 'death' ? 'bad' : 'leave';
    const tag = id === 'survive' ? 'ENDING · 생존' : id === 'death' ? 'ENDING · 사망' : 'ENDING · 캠퍼스를 떠남';
    const placeName = this.places.get(S.place)?.이름 || S.place;
    const summary = [
      { k: '기록', v: id === 'survive' ? `${S.day}일간의 겨울을 버텨 냄` : id === 'death' ? `${S.day}일차에 멈춤` : `${S.day}일차에 캠퍼스를 떠남` },
      { k: '마지막 위치', v: placeName },
      ...(id === 'death' && S.end.까닭 ? [{ k: '원인', v: S.end.까닭 }] : []),
      ...(S.with.length ? [{ k: '함께한 이', v: S.with.map(x => this.npcs.get(x)?.이름).filter(Boolean).join(', ') }] : []),
      ...(S.sum?.평판 && S.sum.평판 !== '모름' ? [{ k: '평판', v: S.sum.평판 }] : []),
    ];
    return {
      kind: 'ending',
      title: e?.제목 || '끝',
      ending: { id, tag, tone, summary },
      text,
      deltas: [],
      choices: [{ label: '처음 화면으로 돌아간다', enabled: true }],
    };
  }
  epilogue() {
    const S = this.S, out = [];
    const 사람 = Object.entries(S.rel).filter(([, v]) => v === '같이 버팀' || v === '고마워함').map(([k]) => this.npcs.get(k)?.이름).filter(Boolean);
    out.push(S.with.length ? `${와과(S.with.map(x => this.npcs.get(x).이름).join(', '))} 함께 겨울을 넘겼다.` : 사람.length ? `${사람.join(', ')}의 얼굴이 떠오른다. 끝까지 같이 있지는 못했다.` : '돌아보면 거의 혼자 버틴 겨울이었다.');
    if (S.mem.includes('나.창고털이')) out.push('지곡회관 창고에서 쌀을 가져간 사람이 누구였는지, 기숙사 사람들은 아직도 가끔 이야기한다.');
    if (this.w(`동.${S.home}.모임`) === '모임:플레이어') out.push('9동 사람들은 그 겨울 저녁마다 휴게실에 모였다. 처음 벽보를 붙인 사람이 누구였는지 다들 기억한다.');
    if (S.mem.includes('나.마음.지현')) out.push('전기가 돌아온 3월의 어느 저녁, 지현 선배와 처음으로 불 켜진 화학관 밖을 손잡고 걸었다. 그 겨울 랩 소파에서 나누던 온기가 아직도 손끝에 남아 있다.');
    if (S.mem.includes('나.마음.서아')) out.push('가로등이 다시 켜진 봄밤, 서아와 함께 RC 11층 테라스에 올라갔다. 은하수는 도시 불빛에 가려졌지만, 이번에는 둘 다 웃고 있었다.');
    if (S.mem.includes('나.마음.민재')) out.push('다시 문을 연 통나무집 구석 자리. 민재가 잔을 부딪치며 웃는다. "그 겨울에 너 없었으면 나 진짜 어쩔 뻔했냐." 그날 밤은 오래도록 집에 돌아가지 않았다.');
    out.push('3월, 캠퍼스에 다시 불이 들어오기 시작한다. 포스코에서 이어진 전선은 시내를 먼저 밝혔고, 지곡에는 한참 뒤에야 닿았다.');
    return out;
  }
}

/** @param {string} pat @param {string} s */
function wild(pat, s) {
  if (!pat.includes('*')) return pat === s;
  const re = new RegExp('^' + pat.split('*').map(x => x.replace(/[.+?^${}()|[\]\\]/g, '\\$&')).join('.*') + '$');
  return re.test(s);
}
/** @param {string} w */
function 받침(w) {
  const c = w.charCodeAt(w.length - 1);
  if (c < 0xac00 || c > 0xd7a3) return false;
  return (c - 0xac00) % 28 !== 0;
}
/** 이름 뒤에 와/과 @param {string} w */
function 와과(w) { return w + (받침(w) ? '과' : '와'); }
/** 이름 뒤에 이/가 @param {string} w */
function 이가(w) { return w + (받침(w) ? '이' : '가'); }
/** @param {string} id */
function 물건곳of(id) { return 물건곳[/** @type {keyof typeof 물건곳} */ (id)] || '책상과 서랍'; }
