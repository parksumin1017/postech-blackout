// 엔진 시험: node --test game/test/
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { loadData } from '../data_files.js';
import { Game } from '../engine/game.js';
import { readJson, runOne } from '../../tools/autoplay.mjs';

const D = await loadData(readJson);

test('새 판은 0일 19시 10분, 9동에서 정전 사건으로 시작한다', () => {
  const G = Game.create(D, 1);
  const sc = G.scene();
  assert.equal(G.S.day, 0);
  assert.equal(sc.kind, 'event');
  assert.equal(sc.title, '정전');
});

test('조건식: 모두, 아님, 세계 와일드카드', () => {
  const G = Game.create(D, 2);
  assert.ok(G.test({ 모두: [{ 일차: [0, 0] }, { 세계: '신호.DM-09', 이다: '있음' }] }));
  G.apply([{ 세계: '신호.*', 값: '없음' }]);
  assert.ok(G.test({ 아님: { 세계: '신호.M-08', 이다: '있음' } }));
});

test('상태는 +/−로 보이고, 추위가 넘치면 아픔이 오르고, 아픔이 넘치면 죽는다', () => {
  const G = Game.create(D, 3);
  assert.deepEqual(G.apply([{ 상태: '추위', 더함: 2 }]), ['추위 +2']);
  assert.deepEqual(G.apply([{ 상태: '추위', 더함: 2 }]), ['추위 +1', '아픔 +1']);
  G.apply([{ 상태: '아픔', 더함: 3 }]);
  assert.equal(G.S.end.id, 'death');
});

test('물은 표시마다 따로 세고, 끓이면 끓여야 함이 마셔도 됨으로 옮겨 간다', () => {
  const G = Game.create(D, 4);
  G.S.items.pot = 1; G.S.items.burner = 1; G.S.items.jerrycan = 1; G.S.res.연료.가스 = 2;
  G.apply([{ 자원: '물', 표시: '끓여야 함', 더함: 4 }]);
  assert.equal(G.total('물', '마셔도 됨'), 0);
  G.apply([{ 끓이기: 6 }]);
  assert.equal(G.total('물', '마셔도 됨'), 4);
  assert.ok(G.S.res.연료.가스 < 2);
});

test('밤: 0일 밤은 줄지 않고, 물 없는 첫 밤은 스트레스, 둘째 밤부터 아픔이 오른다', () => {
  const G = Game.create(D, 5);
  G.S.queue = []; G.S.ui = 'hub'; G.S.min = 22 * 60;
  G.sleep(false);
  assert.ok(!G.scene().deltas.some(d => d.startsWith('물 −')));
  for (const k of Object.keys(G.S.res.물)) G.S.res.물[k] = 0;
  G.S.result = null; G.S.queue = []; G.S.min = 22 * 60; G.S.st.스트레스 = 0;
  G.sleep(false);
  assert.ok(G.scene().deltas.includes('스트레스 +1'));
  G.S.result = null; G.S.queue = []; G.S.min = 22 * 60;
  G.sleep(false);
  assert.ok(G.scene().deltas.includes('아픔 +1'));
});

test('물은 그릇이 있어야 받는다', () => {
  const G = Game.create(D, 9);
  G.S.items = {}; G.S.res.물 = { '마셔도 됨': 0, '끓여야 함': 0, '생활용': 0 };
  assert.equal(G.test({ 물자리: '', 이상: 0.5 }), false);
  G.apply([{ 자원: '물', 표시: '끓여야 함', 용기만큼: 40 }]);
  assert.equal(G.total('물'), 0);
  G.apply([{ 얻기: 'pet_bottle' }]);
  G.apply([{ 자원: '물', 표시: '끓여야 함', 용기만큼: 40 }]);
  assert.equal(G.total('물'), 1.5);
});

test('물건은 능력을 주지 않는다', () => {
  const G = Game.create(D, 10);
  G.S.abil = []; G.S.items = { toolbox: 1, first_aid_kit: 1, powerbank: 1 };
  assert.equal(G.abilities().size, 0);
});

test('여러 번 오는 사건은 끝나는 때를 본 뒤 다시 오지 않는다', () => {
  const G = Game.create(D, 6);
  G.S.queue = []; G.S.ui = 'hub';
  G.setW('저수조.M-14', '빔');
  G.S.queue.push('c03.3');
  assert.equal(G.scene().title, '저수조');
  G.choose(0);
  assert.ok(G.S.ended.includes('c03.3'));
  G.S.result = null; G.S.queue.push('c03.3');
  assert.notEqual(G.scene().title, '저수조');
});

test('자동 플레이 50판이 멈추지 않고 끝난다', () => {
  for (let s = 1; s <= 50; s++) {
    const G = runOne(D, s * 101, s % 2 ? 'random' : 'careful');
    assert.ok(G.S.end, `seed ${s}가 끝나지 않았다 (${G.S.day}일차)`);
  }
});

test('물은 두 곳에 있다: 방에 둔 물은 방에서만 쓰고, 나설 때 한 병 챙기고, 오면 옮겨 붓는다', () => {
  const G = Game.create(D, 11, 'DM-09');
  G.S.queue = []; G.S.result = null; G.S.ui = 'hub';
  G.S.items = { pet_bottle: 2, basin: 1, trash_bin: 1 };
  for (const p of [G.S.res.물, G.S.res.방물]) for (const k of Object.keys(p)) p[k] = 0;
  // 방에서 받은 물(그릇 전부)은 놓아 두는 그릇부터
  G.apply([{ 자원: '물', 표시: '생활용', 용기만큼: 30, 그릇: '전부' }]);
  assert.equal(G.S.res.방물.생활용, 20);
  assert.equal(G.S.res.물.생활용, 3);
  G.S.res.방물['마셔도 됨'] = 0; G.S.res.방물.생활용 = 10; G.S.res.물.생활용 = 0; G.S.res.방물['마셔도 됨'] = 8;
  // 나서면 마실 물 2L만 들고 간다
  G.travel('O-pond');
  assert.equal(G.S.res.물['마셔도 됨'], 2);
  assert.equal(G.total('물'), 2);
  // 바깥에서 뜨는 물은 들고 다니는 그릇(페트병 2개 = 3L)만큼
  G.apply([{ 자원: '물', 표시: '끓여야 함', 용기만큼: 40 }]);
  assert.equal(G.S.res.물['끓여야 함'], 1);
  // 돌아오면 놓아 두는 그릇에 옮겨 붓는다
  G.travel('DM-09');
  assert.equal(G.carried(), 0);
  assert.equal(G.S.res.방물['끓여야 함'], 1);
});

test('바깥에서 자면 방의 물과 이불을 쓰지 않고, 변기 문장도 나오지 않는다', () => {
  const G = Game.create(D, 12);
  G.S.queue = []; G.S.result = null; G.S.ui = 'hub'; G.S.day = 3; G.S.min = 22 * 60;
  G.S.items = { pet_bottle: 1, blanket_thick: 1, winter_coat: 1, trash_bin: 1 };
  for (const p of [G.S.res.물, G.S.res.방물]) for (const k of Object.keys(p)) p[k] = 0;
  G.S.res.방물['마셔도 됨'] = 6; G.S.res.방물.생활용 = 6;
  G.S.place = 'M-15';
  G.sleep(false);
  const sc = G.scene();
  assert.equal(G.S.res.방물['마셔도 됨'], 6);
  assert.ok(!sc.text.join(' ').includes('변기'));
  assert.ok(!sc.text.join(' ').includes('이불'));
  assert.ok(sc.text.join(' ').includes('방에 두고 나왔다'));
});

test('차에서 자면 추위가 오르지 않고, 이불 문장이 나오지 않는다', () => {
  const G = Game.create(D, 13);
  G.S.queue = []; G.S.result = null; G.S.ui = 'hub'; G.S.day = 2; G.S.min = 21 * 60; G.S.st.추위 = 1;
  G.apply([{ 잠자리: '차 안' }]);
  G.S.min = 22 * 60; G.sleep(false);
  const sc = G.scene();
  assert.ok(sc.title.includes('차 안'));
  assert.ok(G.S.st.추위 <= 1);
  assert.ok(!sc.text.join(' ').includes('이불'));
});

/** 줄과 결과를 비우고 hub로 둔다 @param {any} G */
function hubAt(G, place, day, min) {
  G.S.queue = []; G.S.result = null; G.S.ui = 'hub'; G.S.place = place; G.S.day = day; G.S.min = min;
}
/** 선택지를 문구로 고른다 @param {any} G @param {string} label */
function pick(G, label) {
  const i = G.scene().choices.findIndex((/** @type {any} */ c) => c.label.startsWith(label));
  assert.ok(i >= 0, `선택지 없음: ${label} / ${G.scene().choices.map((/** @type {any} */ c) => c.label).join(', ')}`);
  G.choose(i);
}

test('묶음 04: 랩 연락에 가면 화학관에 있고, 랩 행동과 랩에서 지내기가 열린다', () => {
  const G = Game.create(D, 21);
  hubAt(G, 'DM-09', 1, 8 * 60);
  G.S.sched = G.S.sched.filter(x => x.ev === 'c04.1'); G.S.sched[0].min = 8 * 60;
  G.flushDue();
  assert.equal(G.scene().title, '랩에서 온 연락');
  pick(G, '간다');
  assert.equal(G.S.place, 'E-09');
  assert.equal(G.S.rel.jihyun, '고마워함');
  assert.ok((G.S.items.empty_can || 0) >= 2);
  G.S.result = null;
  assert.ok(G.hubActions().some((/** @type {any} */ a) => a.id === 'lab.visit'));
  G.S.min = 20 * 60;
  assert.ok(G.hubActions().some((/** @type {any} */ a) => a.id === 'lab.sleep'));
});

test('묶음 04: 에탄올과 빈 캔으로 알코올 스토브를 만들면 불이 된다', () => {
  const G = Game.create(D, 22);
  hubAt(G, 'E-09', 30, 10 * 60);
  G.S.items = { empty_can: 4, pot: 1 }; G.S.res.연료.가스 = 0;
  G.apply([{ 자원: '연료', 표시: '에탄올', 더함: 2 }, { 사건: 'c04.6' }]);
  assert.equal(G.scene().title, '알코올 스토브');
  for (let k = 0; k < 6 && !G.S.items.alcohol_stove; k++) {
    G.S.result = null; G.S.queue = ['c04.6']; G.S.items.empty_can = 4; pick(G, '만들어 본다');
  }
  assert.ok(G.S.items.alcohol_stove);
  assert.equal(G.fireHere(), '에탄올');
  G.apply([{ 자원: '물', 표시: '끓여야 함', 더함: 1 }]);
  G.S.items.tumbler = 1;
  const d = G.apply([{ 끓이기: 1 }]);
  assert.ok(d.some(x => x.startsWith('에탄올 −')));
});

test('묶음 04: 효자시장은 날짜에 따라 바뀌고, 트럭을 타면 떠나는 엔딩에 함께 간 사람이 나온다', () => {
  const G = Game.create(D, 23);
  hubAt(G, 'X-main', 22, 10 * 60);
  G.S.sched = G.S.sched.filter(x => x.day >= 22);
  G.setW('시장.효자', '물물교환');
  G.S.items.cigarettes = 1;
  const a = G.hubActions().find((/** @type {any} */ x) => x.id === 'gate.market');
  assert.ok(a);
  G.choose(G.scene().choices.findIndex((/** @type {any} */ c) => c.id === 'gate.market'));
  assert.equal(G.scene().title, '효자시장');
  assert.ok(G.scene().text.some((/** @type {string} */ t) => t.includes('돗자리')));
  const raw = G.S.res.먹을것['익혀야 함'];
  pick(G, '담배 한 갑을');
  assert.ok(G.S.res.먹을것['익혀야 함'] > raw);
  assert.ok(!G.S.items.cigarettes);
  hubAt(G, 'X-main', 22, 12 * 60);
  G.S.with = ['minjae'];
  G.S.queue = ['c04.11'];
  pick(G, '탄다');
  G.S.result = null;
  const end = G.scene();
  assert.equal(end.kind, 'ending');
  assert.equal(end.title, '시내 구호소로');
  assert.ok(end.text.some((/** @type {string} */ t) => t.includes('민재도 함께였다')));
});

test('묶음 04: 랩 소파에서 지내면 지현 선배와 함께 자는 것으로 친다', () => {
  const G = Game.create(D, 24);
  hubAt(G, 'E-09', 3, 21 * 60);
  G.S.rel.jihyun = '얼굴만 앎';
  const openHere = G.scene().choices.findIndex((/** @type {any} */ c) => c.id === '@group:here');
  if (openHere >= 0) G.choose(openHere);
  for (let k = 0; k < 4; k++) {
    const sc = G.scene();
    const i = sc.choices.findIndex((/** @type {any} */ c) => c.id === 'lab.sleep');
    if (i >= 0) { G.choose(i); break; }
    G.choose(sc.choices.findIndex((/** @type {any} */ c) => c.id === '@page:next'));
  }
  G.S.result = null;
  G.sleep(false);
  assert.ok(G.scene().text.some((/** @type {string} */ t) => t.includes('지현 선배와 등을 맞대고')));
});

test('들킨 일은 다음 날 소문이 되고 평판을 내린다. 숨길 수 없는 선행은 평판을 올린다', () => {
  const G = Game.create(D, 31, 'DM-09');
  hubAt(G, 'DM-09', 3, 22 * 60);
  G.S.sched = [];
  G.apply([{ 기억: '나.남의음식.RC' }]);
  G.sleep(false);
  assert.equal(G.S.sum.평판, '모름', '들키지 않은 일은 세지 않는다');
  G.S.result = null; G.S.resultQueue = []; G.S.queue = []; G.S.min = 22 * 60;
  G.apply([{ 알림: '근처', 내용: '나.남의음식.RC', 확률: 1 }]);
  G.sleep(false);
  // 1페이지는 밤 정산, 2페이지는 다음 날 아침(소문·평판)
  const night = G.scene();
  assert.equal(night.clock.day, 4);
  assert.ok(!night.text.join(' ').includes('아침 하늘'));
  G.choose(0);
  const sc = G.scene();
  assert.equal(sc.clock.day, 5);
  assert.ok(sc.text.some((/** @type {string} */ t) => t.includes('RC 냉장고에서 남의 음식을')));
  assert.ok(sc.deltas.includes('평판: 모름 → 조심해야 함'));
  assert.ok(G.test({ 요약: '평판', 이다: '조심해야 함' }));
  G.S.result = null; G.S.resultQueue = []; G.S.queue = []; G.S.min = 22 * 60;
  G.apply([{ 기억: '나.가스신고' }, { 기억: '나.자리양보' }, { 기억: '나.구함.연못' }]);
  G.sleep(false);
  G.choose(0);
  assert.equal(G.S.sum.평판, '믿을 만함');
  assert.ok(!G.scene().text.some((/** @type {string} */ t) => t.includes('RC 냉장고')), '소문은 한 번만');
});

test('관계 조건은 이상과 이하를 모두 본다', () => {
  const G = Game.create(D, 32);
  G.S.rel.sejin = '서운함';
  assert.ok(G.test({ 관계: 'sejin', 이하: '서운함' }));
  assert.ok(!G.test({ 관계: 'sejin', 이상: '얼굴만 앎' }));
  G.S.rel.sejin = '고마워함';
  assert.ok(!G.test({ 관계: 'sejin', 이하: '서운함' }));
});

test('예약으로 온 사건의 확률은 그때 굴린다 (반드시 일어나지 않는다)', () => {
  let fired = 0;
  for (let s = 0; s < 200; s++) {
    const G = Game.create(D, 1000 + s);
    hubAt(G, 'DM-09', 3, 8 * 60);
    G.S.sched = [];
    G.S.queue = ['c03.D4w'];
    G.scene();
    if (G.w('도윤.버너') === '사고') fired++;
  }
  assert.ok(fired > 10 && fired < 60, `0.15 근처여야 한다: ${fired}/200`);
});

test('머묾으로 굴려 넣은 사건은 보여 줄 때 다시 굴리지 않는다', () => {
  let shown = 0;
  for (let s = 0; s < 200; s++) {
    const G = Game.create(D, 2000 + s);
    hubAt(G, 'M-15', 12, 10 * 60);
    G.S.sched = [];
    G.travel('X-main');
    G.afterStep();
    if (G.S.queue.includes('c04.11')) { const sc = G.scene(); if (sc.title === '해병대 트럭') shown++; else assert.fail('줄에 넣었는데 보이지 않았다'); }
  }
  assert.ok(shown > 60 && shown < 140, `0.5 근처여야 한다: ${shown}/200`);
});

test('사람 동료는 먹을 것을 나눌 뿐 고양이처럼 가르릉거리지 않는다', () => {
  const G = Game.create(D, 33);
  hubAt(G, 'DM-09', 8, 22 * 60);
  G.S.sched = [];
  G.S.with = ['minjae', 'nobel'];
  G.S.res.먹을것[''] = 5;
  G.sleep(false);
  const t = G.scene().text.join(' ');
  assert.ok(t.includes('민재, 노벨이 몫까지 먹을 것을 나눴다'));
  assert.ok(t.includes('민재와 등을 맞대고'));
  assert.ok(t.includes('노벨이가 품에 파고들어'));
  assert.ok(!t.includes('민재가 품에'));
});

test('시작 위치는 9동 고정이 아니라 여러 장소에서 무작위로 뽑히고, 모두 정전 사건으로 시작한다', () => {
  const seen = new Set();
  for (let s = 1; s <= 40; s++) {
    const G = Game.create(D, s * 17);
    seen.add(G.S.place);
    const sc = G.scene();
    assert.equal(sc.kind, 'event');
    assert.equal(sc.title, '정전');
  }
  assert.ok(seen.size >= 3, `여러 시작 위치가 나와야 한다: ${[...seen].join(', ')}`);
});

test('지갑과 폰 확인은 현금이 없어도 상태 정보를 보여 주고, 성향은 별도 페이지로 나뉜다', () => {
  const G = Game.create(D, 40, 'DM-09');
  G.S.hidden['지갑과 폰'] = [{ 성향: 'driver' }];
  const pages = G.investigate('지갑과 폰');
  assert.equal(pages.length, 2);
  assert.ok(pages[0].text.some(t => t.includes('폰 배터리')));
  assert.ok(pages[1].quote.length > 0);
  assert.ok(pages[1].deltas.includes('+운전'));
});

test('사흘 조용히 버티기는 사건이 생기면 중간에 멈춘다', () => {
  const G = Game.create(D, 41, 'DM-09');
  hubAt(G, 'DM-09', 4, 9 * 60);
  G.S.res.물['마셔도 됨'] = 10;
  G.S.res.먹을것[''] = 10;
  G.skipDays(3);
  // 5일차에 대피소 사건(c01.8)이 예약되어 있으므로 1일만 지나고 멈춰야 한다
  assert.equal(G.S.day, 5);
  assert.ok(G.S.queue.includes('c01.8'));
});

test('담음이 없는 소모품(해열진통제·담배·정수 알약)은 얻으면 인벤토리에 보관된다', () => {
  const G = Game.create(D, 42, 'DM-09');
  G.S.items = {};
  G.gain('painkiller');
  G.gain('cigarettes');
  G.gain('purify_tablets');
  G.gain('snacks');
  assert.equal(G.S.items.painkiller, 1);
  assert.equal(G.S.items.cigarettes, 1);
  assert.equal(G.S.items.purify_tablets, 1);
  assert.equal(G.S.items.snacks, undefined);
  G.S.res.현금 = 0;
  G.gain('cash_small');
  assert.equal(G.S.res.현금 % 1000, 0);
  assert.ok(G.S.res.현금 >= 5000);
});

test('하루 기운이 다 떨어지면 낮에도 거점에서 일찍 잠자리에 들 수 있고, 바깥에선 기숙사로 돌아갈 수 있다', () => {
  const G = Game.create(D, 43, 'DM-09');
  const findPaged = (id) => {
    for (let k = 0; k < 5; k++) {
      const sc = G.scene();
      const c = sc.choices.find(x => x.id === id);
      if (c) return c;
      const nxt = sc.choices.findIndex(x => x.id === '@page:next');
      if (nxt < 0) return null;
      G.choose(nxt);
    }
    return null;
  };
  hubAt(G, 'DM-09', 2, 11 * 60);
  G.S.energy = 0;
  const sleepBtn = findPaged('@sleep');
  assert.ok(sleepBtn?.enabled);
  assert.equal(sleepBtn?.label, '일찍 잠자리에 든다');
  const moveBtn = findPaged('@move');
  assert.equal(moveBtn?.enabled, false);
  // 바깥에 있을 때는 기숙사로 돌아간다 단축 버튼이 열린다
  hubAt(G, 'D-01', 2, 11 * 60);
  G.S.energy = 0;
  const retBtn = findPaged('@home');
  assert.ok(retBtn?.enabled);
});

test('모든 화면(거점·서브메뉴·이동·근처 장소)의 한 번에 보이는 선택지는 4개 이하로 유지되고, 안 아플 때 약 버튼이 뜨지 않는다', () => {
  const G = Game.create(D, 44, 'DM-09');
  hubAt(G, 'DM-09', 1, 9 * 60);
  G.S.items.painkiller = 1;
  G.S.items.first_aid_kit = 1;
  G.S.st.아픔 = 0;
  const pickById = (id) => {
    for (let k = 0; k < 6; k++) {
      const sc = G.scene();
      assert.ok(sc.choices.length <= 4, `선택지 4개 초과(${sc.title}): ${sc.choices.map(c => c.label).join(', ')}`);
      const i = sc.choices.findIndex(c => c.id === id);
      if (i >= 0) { G.choose(i); return true; }
      const nxt = sc.choices.findIndex(c => c.id === '@page:next');
      if (nxt < 0) return false;
      G.choose(nxt);
    }
    return false;
  };
  const top = G.scene();
  assert.ok(top.choices.length <= 4, `최상위 선택지가 너무 많다: ${top.choices.map(c => c.label).join(', ')}`);
  assert.ok(!top.choices.some(c => c.label.includes('해열진통제') || c.label.includes('구급함')));
  assert.ok(pickById('@group:room'));
  const sub = G.scene();
  assert.equal(sub.title, '내 방을 둘러본다');
  assert.ok(sub.choices.length <= 4);
  assert.ok(sub.choices.some(c => c.id === 'look.0'));
  assert.ok(pickById('@back'));
  assert.ok(pickById('@move'));
  const zSc = G.scene();
  assert.equal(zSc.kind, 'move');
  assert.ok(zSc.choices.length <= 4);
  assert.ok(zSc.choices.some(c => c.id === '@local'));
  assert.ok(zSc.choices.some(c => c.label.includes('쪽으로 간다')));
  assert.ok(pickById('@local'));
  const pSc = G.scene();
  assert.ok(pSc.choices.length <= 4);
  assert.ok(pSc.choices.some(c => c.id === 'D-01'));
});
