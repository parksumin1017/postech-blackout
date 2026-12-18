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
  const G = Game.create(D, 11);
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
