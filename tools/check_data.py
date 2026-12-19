"""데이터 검사. 깃 커밋 전에 돈다 (.githooks/pre-commit).

입력: data/registry.json, items.json, traits.json, loot_tables.json, world_init.json
      (있으면 data/campus_graph.json의 노드 id로 <장소> 자리를 확인한다)
출력: 오류와 경고 목록. 오류가 있으면 1을 돌려준다. 경고만 있으면 통과한다.
규격: 문서/규격/스키마.md 9장(검사 목록), 13장(물건·성향·물자표), 14장(등록부)

사용법:
  python tools/check_data.py              data/ 를 검사
  python tools/check_data.py --data DIR   다른 폴더를 검사 (시험용)
  python tools/check_data.py --quiet      경고를 찍지 않는다

사건(data/events/), 행동, 장소와 사람은 tools/check_events.py가 검사한다.
"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_events import check_events

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GROUNDS_DEFAULT = {'사실', '추정', '설정', '모름'}


class Checker:
    def __init__(self, data_dir):
        self.dir = data_dir
        self.errors, self.warnings = [], []

    def err(self, where, msg):
        self.errors.append(f'{where}: {msg}')

    def warn(self, where, msg):
        self.warnings.append(f'{where}: {msg}')

    def load(self, name, required=True):
        path = os.path.join(self.dir, name)
        if not os.path.exists(path):
            if required:
                self.err(name, '파일이 없다')
            return None
        try:
            with open(path, encoding='utf-8') as f:
                return json.load(f)
        except json.JSONDecodeError as e:
            self.err(name, f'JSON 문법 오류: {e}')
            return None

    # ---------- 공통 도우미 ----------
    def unique_ids(self, where, rows, key='id'):
        seen = set()
        for r in rows:
            i = r.get(key)
            if i is None:
                self.err(where, f'{key} 없는 항목: {json.dumps(r, ensure_ascii=False)[:60]}')
            elif i in seen:
                self.err(where, f'겹치는 {key}: {i}')
            seen.add(i)
        return seen

    def check_range(self, where, rng, lo=None, integer=False):
        if not (isinstance(rng, list) and len(rng) == 2 and all(isinstance(x, (int, float)) for x in rng)):
            self.err(where, f'범위는 [작은값, 큰값] 이어야 한다: {rng}')
            return
        if rng[0] > rng[1]:
            self.err(where, f'범위가 뒤집혔다: {rng}')
        if lo is not None and rng[0] < lo:
            self.err(where, f'범위가 {lo}보다 작다: {rng}')
        if integer and not all(float(x).is_integer() for x in rng):
            self.err(where, f'개수 범위는 정수여야 한다: {rng}')

    def check_prob(self, where, p):
        if not isinstance(p, (int, float)) or not 0 <= p <= 1:
            self.err(where, f'확률은 0~1 이어야 한다: {p}')

    # ---------- 등록부 ----------
    def check_registry(self, reg):
        w = 'registry.json'
        self.abilities = self.unique_ids(w + ' 능력', reg.get('능력', []))
        self.resources = self.unique_ids(w + ' 자원', reg.get('자원', []))
        self.states = self.unique_ids(w + ' 상태', reg.get('상태', []))
        self.res_tags = {t['id']: t.get('붙는자원') for t in reg.get('자원표시', [])}
        self.uses = self.unique_ids(w + ' 물건쓰임', reg.get('물건쓰임', []))
        self.place_kinds = set(reg.get('장소종류', []))
        self.search_spots = set(reg.get('조사 곳', []))
        self.grounds = set(reg.get('근거값', GROUNDS_DEFAULT))
        classes = set(reg.get('능력분류', []))

        if len(self.resources) > 5:
            self.err(w, f'자원이 {len(self.resources)}개. 상한 5개 (넘으려면 사용자와 상의)')
        if len(self.states) > 3:
            self.err(w, f'상태가 {len(self.states)}개. 상한 3개')
        cap = reg.get('능력상한', 30)
        if len(self.abilities) > cap:
            self.err(w, f'능력이 {len(self.abilities)}개. 상한 {cap}개')
        for a in reg.get('능력', []):
            if a.get('분류') not in classes:
                self.err(w, f'능력 "{a.get("id")}"의 분류 "{a.get("분류")}"가 능력분류에 없다')
        for t, r in self.res_tags.items():
            if r not in self.resources:
                self.err(w, f'자원표시 "{t}"가 붙는 자원 "{r}"이 없다')

        self.world_patterns = []
        for p in reg.get('세계키', []):
            pat = p.get('패턴', '')
            for slot in re.findall(r'<[^>]+>', pat):
                if slot not in reg.get('자리표', {}):
                    self.err(w, f'세계키 "{pat}"의 자리 {slot}가 자리표에 없다')
            rx = '^' + re.sub(r'<[^>]+>', '[^.:]+', re.escape(pat).replace(r'\<', '<').replace(r'\>', '>')) + '$'
            self.world_patterns.append((pat, re.compile(rx), p.get('값')))

        self.memory_patterns = []
        for m in reg.get('기억', []):
            pat = m.get('패턴', '')
            if len(pat.split('.')) < 2:
                self.err(w, f'기억 "{pat}"은 누가.무엇을[.누구에게] 모양이어야 한다')
            self.memory_patterns.append(re.compile('^' + re.escape(pat).replace(r'\*', '.+') + '$'))
            if m.get('평판') not in (None, '+', '-'):
                self.err(w, f'기억 "{pat}"의 평판은 null, "+", "-" 중 하나')

    def match_world_key(self, key):
        probe = key.replace('*', 'X')
        for pat, rx, vals in self.world_patterns:
            if rx.match(probe):
                return pat, vals
        return None, None

    # ---------- 물건 ----------
    def check_items(self, data):
        w = 'items.json'
        rows = data.get('물건', [])
        self.items = {r['id']: r for r in rows if 'id' in r}
        self.unique_ids(w, rows)
        self.item_abilities = {}
        for r in rows:
            i = r.get('id', '?')
            at = f'{w} {i}'
            if not re.fullmatch(r'[a-z][a-z0-9_]*', str(i)):
                self.err(at, 'id는 영문 소문자, 숫자, _ 로 쓴다')
            if not r.get('이름'):
                self.err(at, '이름이 없다')
            for k in ('무게', '거래가치'):
                if r.get(k) not in (1, 2, 3):
                    self.err(at, f'{k}는 1, 2, 3 중 하나')
            if r.get('근거') not in self.grounds:
                self.err(at, f'근거는 {sorted(self.grounds)} 중 하나: {r.get("근거")}')
            prov = r.get('제공능력', [])
            names = list(prov.keys()) if isinstance(prov, dict) else list(prov)
            for a in names:
                if a not in self.abilities:
                    self.err(at, f'등록 안 된 능력 "{a}"')
                self.item_abilities.setdefault(a, []).append(i)
            if '담음' in r:
                d = r['담음']
                if d.get('자원') not in self.resources:
                    self.err(at, f'담음의 자원 "{d.get("자원")}"이 등록되지 않았다')
                self.check_range(at + ' 담음.양', d.get('양'), lo=0)
                for t in d.get('표시', []):
                    if t not in self.res_tags:
                        self.err(at, f'등록 안 된 자원표시 "{t}"')
                    elif self.res_tags[t] != d.get('자원'):
                        self.err(at, f'자원표시 "{t}"는 {self.res_tags[t]}에만 붙는다')
            for u in r.get('쓰임', {}):
                if u not in self.uses:
                    self.err(at, f'등록 안 된 쓰임 "{u}"')
            if '개체' in r:
                for vk, vv in r['개체'].items():
                    self.check_range(f'{at} 개체.{vk}.범위', vv.get('범위'))
                    if '처음' in vv:
                        self.check_range(f'{at} 개체.{vk}.처음', vv['처음'])
                        lo, hi = vv.get('범위', [None, None])
                        if lo is not None and (vv['처음'][0] < lo or vv['처음'][1] > hi):
                            self.err(at, f'개체.{vk}.처음이 범위를 벗어난다')

    # ---------- 성향 ----------
    def check_traits(self, data):
        w = 'traits.json'
        rows = data.get('성향', [])
        ids = self.unique_ids(w, rows)
        self.trait_abilities = {}
        self.items_used = set()
        for r in rows:
            i = r.get('id', '?')
            at = f'{w} {i}'
            if r.get('종류') not in ('생활', '기질'):
                self.err(at, '종류는 "생활" 또는 "기질"')
            for kind, p in r.get('확률', {}).items():
                if kind not in self.place_kinds:
                    self.err(at, f'등록 안 된 장소종류 "{kind}"')
                self.check_prob(at + ' 확률', p)
            for e in r.get('물건', []):
                self.check_item_ref(at, e.get('물건'))
                self.check_prob(at + ' 물건 확률', e.get('확률'))
                self.check_range(at + ' 물건 수', e.get('수'), lo=1, integer=True)
            for a in r.get('제공능력', []):
                if a not in self.abilities:
                    self.err(at, f'등록 안 된 능력 "{a}"')
                self.trait_abilities.setdefault(a, []).append(i)
            for o in r.get('잘붙는', []):
                if o not in ids:
                    self.err(at, f'잘붙는 성향 "{o}"이 없다')
            if not isinstance(r.get('회상'), str) or not r.get('회상'):
                self.err(at, '회상 문장(문자열)이 없다')
            if not r.get('찾음'):
                self.err(at, '찾음 문장이 없다')
            if r.get('찾는 곳') not in self.search_spots:
                self.err(at, f'등록 안 된 찾는 곳 "{r.get("찾는 곳")}"')
            if r.get('종류') == '기질' and r.get('물건'):
                self.err(at, '기질 성향은 물건을 끌고 오지 않는다')

    def check_item_ref(self, at, item):
        if item not in self.items:
            self.err(at, f'없는 물건 "{item}"')
        self.items_used.add(item)

    # ---------- 물자표 ----------
    def check_loot(self, data):
        w = 'loot_tables.json'
        rows = data.get('물자표', [])
        self.unique_ids(w, rows)
        for r in rows:
            at = f'{w} {r.get("id", "?")}'
            if '장소종류' in r and r['장소종류'] not in self.place_kinds:
                self.err(at, f'등록 안 된 장소종류 "{r["장소종류"]}"')
            if not r.get('목록'):
                self.err(at, '목록이 비었다')
            for e in r.get('목록', []):
                self.check_prob(at + ' 확률', e.get('확률'))
                if '물건' in e:
                    self.check_item_ref(at, e['물건'])
                    self.check_range(at + ' 수', e.get('수'), lo=1, integer=True)
                    if '아니면' in e:
                        self.check_item_ref(at, e['아니면'])
                elif '자원' in e:
                    if e['자원'] not in self.resources:
                        self.err(at, f'등록 안 된 자원 "{e["자원"]}"')
                    self.check_range(at + ' 양', e.get('양'), lo=0)
                    for t in e.get('표시', []):
                        if t not in self.res_tags:
                            self.err(at, f'등록 안 된 자원표시 "{t}"')
                else:
                    self.err(at, '목록 항목에는 "물건"이나 "자원"이 있어야 한다')
            s = r.get('성향')
            if s:
                if s.get('장소종류') not in self.place_kinds:
                    self.err(at, f'성향 추첨의 장소종류 "{s.get("장소종류")}"가 없다')
                if s.get('방식') != '하나씩':
                    self.err(at, '성향 추첨 방식은 지금 "하나씩"만 있다')

    # ---------- 세계 초기값 ----------
    def check_world(self, data):
        w = 'world_init.json'
        nodes = None
        g = self.load('campus_graph.json', required=False)
        if g:
            nodes = {n['id'] for n in g.get('nodes', [])}
        for key, val in data.get('값', {}).items():
            at = f'{w} {key}'
            pat, vals = self.match_world_key(key)
            if pat is None:
                self.err(at, '등록 안 된 세계 키')
                continue
            if isinstance(vals, list):
                ok = val in vals or any(v.endswith('*') and str(val).startswith(v[:-1]) for v in vals)
                if not ok:
                    self.err(at, f'값 "{val}"이 등록된 값 {vals}에 없다')
            if nodes and '<장소>' in pat and '*' not in key:
                parts, pparts = key.split('.'), pat.split('.')
                for kp, pp in zip(parts, pparts):
                    if pp == '<장소>' and kp not in nodes:
                        self.err(at, f'"{kp}"는 캠퍼스 그래프에 없는 장소 id')

    # ---------- 이어진 것 ----------
    def check_links(self):
        # 사람(동료)이 가진 능력과 사건·행동이 주는 물건도 센다
        path = os.path.join(self.dir, 'places.json')
        if os.path.exists(path):
            for n in json.load(open(path, encoding='utf-8')).get('사람', []):
                for x in n.get('능력', []):
                    self.trait_abilities.setdefault(x, []).append(n['id'])
        ev_dir = os.path.join(self.dir, 'events')
        texts = [os.path.join(ev_dir, f) for f in os.listdir(ev_dir) if f.endswith('.json')] if os.path.isdir(ev_dir) else []
        texts.append(os.path.join(self.dir, 'actions.json'))
        for p in texts:
            if os.path.exists(p):
                self.items_used |= set(re.findall(r'"얻기": "([^"]+)"', open(p, encoding='utf-8').read()))
        for a in sorted(self.abilities):
            if a not in self.item_abilities and a not in self.trait_abilities:
                self.warn('능력', f'"{a}": 주는 성향도 사람도 없다')
        loot_or_trait = self.items_used
        for i in sorted(self.items):
            if i not in loot_or_trait:
                self.warn('물건', f'"{i}": 물자표, 성향, 사건 어디서도 나오지 않는다')

    def run(self):
        reg = self.load('registry.json')
        if reg is None:
            return
        self.check_registry(reg)
        items = self.load('items.json')
        if items is None:
            return
        self.check_items(items)
        traits = self.load('traits.json')
        self.items_used = set()
        if traits:
            self.check_traits(traits)
        else:
            self.trait_abilities = {}
        loot = self.load('loot_tables.json')
        if loot:
            self.check_loot(loot)
        world = self.load('world_init.json')
        if world:
            self.check_world(world)
        self.check_links()
        if not self.errors:
            check_events(self, self.dir)


def main(argv):
    data_dir = os.path.join(ROOT, 'data')
    if '--data' in argv:
        data_dir = argv[argv.index('--data') + 1]
    c = Checker(data_dir)
    c.run()
    if c.warnings and '--quiet' not in argv:
        print(f'경고 {len(c.warnings)}개')
        for m in c.warnings:
            print('  ' + m)
    if c.errors:
        print(f'오류 {len(c.errors)}개')
        for m in c.errors:
            print('  ' + m)
        return 1
    print('데이터 검사 통과')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
