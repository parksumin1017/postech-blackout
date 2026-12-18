"""check_data.py 시험. 진짜 data/를 복사해 일부러 틀리게 고친 뒤 검사가 잡는지 본다.

사용법: python -m unittest tools/test_check_data.py
"""
import json, os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_data  # noqa: E402

DATA = os.path.join(os.path.dirname(HERE), 'data')
FILES = ['registry.json', 'items.json', 'traits.json', 'loot_tables.json', 'world_init.json', 'campus_graph.json']


class BrokenData(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        for f in FILES:
            shutil.copy(os.path.join(DATA, f), self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def edit(self, name, fn):
        p = os.path.join(self.tmp, name)
        d = json.load(open(p, encoding='utf-8'))
        fn(d)
        json.dump(d, open(p, 'w', encoding='utf-8'), ensure_ascii=False)

    def errors(self):
        c = check_data.Checker(self.tmp)
        c.run()
        return c.errors

    def assertCaught(self, text):
        errs = self.errors()
        self.assertTrue(any(text in e for e in errs), f'"{text}"를 못 잡음. 오류: {errs}')

    def test_real_data_passes(self):
        self.assertEqual(self.errors(), [])

    def test_unregistered_ability(self):
        self.edit('items.json', lambda d: d['물건'][0].setdefault('제공능력', []).append('하늘 날기'))
        self.assertCaught('등록 안 된 능력 "하늘 날기"')

    def test_missing_item_in_trait(self):
        self.edit('traits.json', lambda d: d['성향'][0]['물건'].append({'물건': 'ghost', '확률': 1, '수': [1, 1]}))
        self.assertCaught('없는 물건 "ghost"')

    def test_bad_probability(self):
        def f(d): d['물자표'][0]['목록'][0]['확률'] = 1.5
        self.edit('loot_tables.json', f)
        self.assertCaught('확률은 0~1')

    def test_reversed_range(self):
        def f(d): d['물자표'][0]['목록'][0]['수'] = [3, 1]
        self.edit('loot_tables.json', f)
        self.assertCaught('범위가 뒤집혔다')

    def test_unregistered_world_key(self):
        self.edit('world_init.json', lambda d: d['값'].__setitem__('좀비.수', '많음'))
        self.assertCaught('등록 안 된 세계 키')

    def test_bad_world_value(self):
        self.edit('world_init.json', lambda d: d['값'].__setitem__('물.수도', '콸콸'))
        self.assertCaught('값 "콸콸"')

    def test_unknown_place_id(self):
        self.edit('world_init.json', lambda d: d['값'].__setitem__('대피소.Z-99', '열림'))
        self.assertCaught('캠퍼스 그래프에 없는 장소 id')

    def test_resource_cap(self):
        self.edit('registry.json', lambda d: d['자원'].append({'id': '탄약', '단위': '발'}))
        self.assertCaught('상한 5개')

    def test_duplicate_item(self):
        self.edit('items.json', lambda d: d['물건'].append(dict(d['물건'][0])))
        self.assertCaught('겹치는 id')

    def test_tag_on_wrong_resource(self):
        def f(d): d['물건'][4]['담음'] = {'자원': '먹을 것', '양': [1, 2], '표시': ['마셔도 됨']}
        self.edit('items.json', f)
        self.assertCaught('물에만 붙는다')

    def test_bad_json(self):
        open(os.path.join(self.tmp, 'items.json'), 'w', encoding='utf-8').write('{ 깨짐')
        self.assertCaught('JSON 문법 오류')


if __name__ == '__main__':
    unittest.main()
