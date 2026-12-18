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
  G.S.items.pot = 1; G.S.items.burner = 1; G.S.res.연료.가스 = 2;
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
