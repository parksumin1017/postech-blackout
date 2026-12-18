"""도면의 호실 이름과 글자에서 정전 생존에 걸리는 방을 뽑아 DB로 만든다.

입력:  ref/floorplans/<건물코드>/<층>.json, ref/floorplans/index.json
출력:  data/campus_rooms.json   (공개 여부 필드는 비워 둔다: 무엇을 드러내고 숨길지는 차후 논의)
       --summary 를 주면 DB를 만들지 않고 범주별 건물 표(마크다운)를 화면에 찍는다
       --unmatched 를 주면 분류되지 않은 이름을 scratch 로 쓴다 (사전 점검용)

원칙
- 도면 좌표는 넣지 않는다 (원본 좌표는 ref/에만 둔다). 건물·층·방 이름·호실코드·면적만.
- 사람 이름이 들어간 방(교수실 등)은 넣지 않는다.
- 범주 사전은 도면 글자 7,366줄을 전부 읽은 뒤 만들었다(문서/자료/학교 도면.md).
- '정전 후 상태', '양', '공개 여부'는 도면이 말하지 않으므로 비운다(null).
"""
import os, re, json, glob, sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# (범주, 세부, 정규식). 위에서부터 먼저 맞는 것 하나만. 이름의 공백은 지우고 맞춘다.
RULES = [
    # 위험 (먼저 거른다: '폐수'·'가스'가 물·연료로 잘못 가지 않게)
    ('위험', '방사성', r'방사성|동위원소(?!생태)|방사화학|오염검사|방사선안전|원자력안전'),
    ('위험', '생물안전', r'감염|P3LAB|BIOHAZAR|부검'),
    ('위험', '화학·가스', r'SPECIALGAS|Chemicals?$|Chemical보관|위험물|시약실|스크러버|하론|소화가스'),
    ('위험', '폐기물·폐수', r'(폐기물|폐수|폐액|SUMPPIT)(?!.*연구실)'),
    # 생물
    ('생물', '실험동물', r'동물실|사육|RAT|^SPF|SPF\d|GermFree|GFROOM|검역실|동물검역|Mouse|사료창고|C/T\d'),
    ('생물', '실험 저온실', r'^저온실|극저온|저온실험실|저온기기실|저온예비실|저온창고'),
    ('생물', '식물·온실', r'온실|종자저장|식물생장|식물재배|재배실|인공환경실|Arabidopsis'),
    # 전기
    ('전기', '발전기', r'발전기(?!금)|발전실|비상발전|PowerGenerator'),
    ('전기', '배터리·UPS', r'(밧데리|배터리|UPS|Battery)(?!.*(연구|센터))'),
    ('전기', '수변전', r'변전실|배전반|AMP실|CABLECELLAR'),
    ('전기', '전기실', r'^전기실|^전기실-\d|전기실,|전기실/'),
    # 열·연료
    ('열·연료', '유류', r'경유탱크|벙커C|유류탱크|유류'),
    ('열·연료', '가스', r'가스저장고|GAS저장고'),
    ('열·연료', '보일러·연도', r'보일러|연도$|굴뚝'),
    # 물
    ('물', '저수', r'저수조|저수소|물탱크|소화수조|수조$'),
    ('물', '공업용수', r'공업용수|초순수'),
    ('물', '수영장·탕', r'수영장|유아풀|바데풀|냉탕|온탕|열탕|발한탕|사우나'),
    ('물', '펌프', r'펌프실|PUMP실|PumpRoom|오수펌프'),
    # 음식
    ('음식', '냉장·냉동', r'냉동실|냉장실|냉동고$|저온저장실|하부냉장고'),
    ('음식', '조리', r'주방|KITCHEN|Kitchen|조리실|소셜키친|공용조리|바이오키친|전처리실'),
    ('음식', '식당', r'식당|더블루힐|푸드코트|까페테리아|카페테리아|취식|식음코너|그랜드볼룸|연지'),
    ('음식', '매점·가게', r'매점|편의점|스낵|스넥|버거킹|BurgerKing|까페|카페|커피숍|MONET|부식창고|자판기|CampusStore'),
    ('음식', '탕비실', r'탕비실|팬트리'),
    # 의료
    ('의료', '보건·진료', r'보건실|의료실|의료원장|진료실|안정실|의무실'),
    # 위생
    ('위생', '샤워·세면', r'샤워|사워실|세면실|입식샤워|좌식샤워'),
    ('위생', '쓰레기', r'쓰레기'),
    ('위생', '세탁', r'세탁|린넨'),
    # 잠자리·주거
    ('주거', '관리인·사감', r'사감|관리인실|근무자대기실|숙소'),
    ('주거', '객실', r'게스트룸'),
    ('주거', '살림공간', r'^안방$|^침실\d?$|^거실$|거실및주방|거실/주방|^방-\d$|다락'),
    # 모이는 곳·대피
    ('대피·모임', '대피소', r'대피소'),
    ('대피·모임', '큰 공간', r'강당|아틀라스홀|국제회의장|주경기장|관람석|대강의실|컨퍼런스|다목적홀|다목절홀|무대$'),
    # 사람·통제
    ('사람·통제', '상황·감시', r'종합상황실|SECURITYCONTROL|중앙감시실|^감시실|중앙통제실|중앙관제실|방재센터'),
    ('사람·통제', '당직·운영', r'야간당직|생활관운영팀|생활관장실|입퇴사|입,퇴사|생활관자치회|복지회'),
    ('사람·통제', '경비·안내', r'경비실|수위실|안내실|안내데스크|^안내$|관리안내|(?<!시스템)(?<!System)관리실$|운영자실'),
    ('사람·통제', '용역·미화', r'청소용역|청소요원|청소원대기|청소용원|미화원|환경미화|용역원실|용역업체|환경도우미'),
    ('사람·통제', '어린이', r'어린이집$|^어린이집|(?<!창업)보육실|유희실|[0-9],?[0-9]?세반|[0-9]세 반'),
    ('사람·통제', '예비군·민방위', r'예비군|민방위'),
    ('사람·통제', '학생 조직', r'총학생회|동아리연합회|학생대표자|총여학생회|여학생회|생활관자치'),
    ('사람·통제', '동아리방', r'동아리'),
    # 통신·방송
    ('통신·방송', '방송', r'방송|스튜디오|STUDIO|신문사|음향조정|영사실|조명조정'),
    ('통신·방송', '통신', r'통신실|통신장비|전자교환기|회선(실험|시험)실|^생활관네트워크실|^교환실|통신사업부'),
    # 물품
    ('물품', '안전·비상물품', r'안전물품|안전용품|안전도우미'),
    ('물품', '공구·작업장', r'공구실|공작실|공작|목공실|용접실|CNC|소보수|유지보수|토건|자재창고|설비창고|작업진행실'),
    ('물품', '택배·우편·금고', r'택배|우편|우평물|^금고$'),
    ('물품', '창고(특정)', r'비품|용품창고|용구실|기구창고|물품창고|물품보관|행사물품|정리용품|수영장창고|에어로빅창고'),
    # 이동·통로
    ('이동', '공동구', r'공동구|CommonDuct'),
    ('이동', '연결통로', r'연결통로|연결복도|연결$|브릿지|서비스통로|서어비스|견학통로|관객통로|관람통로'),
    ('이동', '비상탈출', r'구조대'),
    ('이동', '출입', r'방풍실|출입구|MAINENT|SUBENT|ENT\(|현관|장비반입구|하역장|주차장|^입구'),
    # 운동 (체온·체력 관련 장소)
    ('운동', '운동시설', r'체력단련|헬스(?!케어)|휘트니스|피트니스|Fitness|에어로빅|골프|탁구|라켓볼|태극권|국선도'),
]
RULES = [(c, s, re.compile(p)) for c, s, p in RULES]

PERSON = re.compile(r'교수|박사|연구원$|연구원\s|교수실|대우교수|회장|원장\s|부장\s|사장|본부장\s|직원\s|[A-Z][a-z]+,\s?[A-Z]')
SKIP = re.compile(r'평면도$|^SCALE|^P\d{3}[.\-]|^[\d.\-,~ ㎡m²M()/:+%@=]+$')


DORM = {f'P{n}' for n in range(101, 125)}
APT = {f'P{n}' for n in list(range(131, 135)) + list(range(151, 157)) + list(range(184, 190))}
HOUSEHOLD = re.compile(r'^(거실|침실(-?\d)?|안방|방-\d|주방|주방및식당|욕실|다용도실|현관|서재|식당|창고(-\d)?|발코니(-\d)?)$')


def classify_in(code, name):
    """건물 종류에 따른 예외. 아파트 세대 안 방은 하나로 묶고, 기숙사는 휴게실·화장실도 넣는다."""
    k = re.sub(r'\s+', '', name)
    if code in APT and HOUSEHOLD.match(k):
        return ('주거', '아파트 세대')
    if code in DORM and re.match(r'^휴[게개]실\d?$', k):
        return ('주거', '기숙사 휴게실')
    if code in DORM and re.match(r'^(다용도)?창고\d?$|^보관실$', k):
        return ('물품', '기숙사 창고')
    if code in DORM and re.match(r'^화장실', k):
        return ('위생', '기숙사 화장실')
    return classify(name)


def classify(name):
    k = re.sub(r'\s+', '', name)
    if SKIP.search(name) or PERSON.search(name):
        return None
    for c, s, p in RULES:
        if p.search(k):
            return c, s
    return None


def main(write_unmatched):
    idx = json.load(open(os.path.join(ROOT, 'ref', 'floorplans', 'index.json'), encoding='utf-8'))
    names = {b['건물코드']: b['건물명'] for b in idx['건물']}
    out = []
    unmatched = defaultdict(set)
    for b in idx['건물']:
        code = b['건물코드']
        for f in b['층']:
            if not f.get('파일'):
                continue
            fl = json.load(open(os.path.join(ROOT, 'ref', 'floorplans', f['파일']), encoding='utf-8'))
            lv = f['층']
            seen = set()
            for r in fl.get('호실', []):
                for part in r['이름'].split('@'):
                    part = part.strip()
                    k = classify_in(code, part)
                    key = re.sub(r'\s+', '', part)
                    if not k:
                        unmatched[part].add(code)
                        continue
                    if key in seen:
                        continue
                    seen.add(key)
                    out.append({'건물코드': code, '건물명': names[code], '층': lv, '범주': k[0], '세부': k[1],
                                '이름': part, '호실코드': r['코드'], '면적': r.get('면적'), '출처': '호실'})
            for t in fl.get('글자', []):
                s = re.sub(r'\s+', ' ', t['내용'].strip())
                k = classify_in(code, s)
                key = re.sub(r'\s+', '', s)
                if not k:
                    unmatched[s].add(code)
                    continue
                if key in seen:
                    continue
                seen.add(key)
                out.append({'건물코드': code, '건물명': names[code], '층': lv, '범주': k[0], '세부': k[1],
                            '이름': s, '호실코드': None, '면적': None, '출처': '글자'})
    # 아파트 세대 안 방은 건물마다 한 줄로 접는다 (층마다 거실·침실이 반복되어 표를 덮으므로)
    apt = defaultdict(lambda: {'층': set(), '이름': set()})
    rest = []
    for o in out:
        if o['세부'] == '아파트 세대':
            a = apt[o['건물코드']]
            a['층'].add(o['층'])
            a['이름'].add(re.sub(r'\s+', '', o['이름']))
            a['건물명'] = o['건물명']
        else:
            rest.append(o)
    for code, a in sorted(apt.items()):
        rest.append({'건물코드': code, '건물명': a['건물명'], '층': ','.join(sorted(a['층'], key=lambda x: (len(x), x))),
                     '범주': '주거', '세부': '아파트 세대', '이름': '세대 내부: ' + '·'.join(sorted(a['이름'])),
                     '호실코드': None, '면적': None, '출처': '호실·글자(접음)'})
    out = rest
    for o in out:
        o.update({'정전후': None, '양': None, '공개': None, '비고': None})
    data = {
        '설명': {
            '출처': '학교 도면(ref/floorplans)의 호실 이름과 글자. 도면 시점 기준이며 지금도 그런지는 모름.',
            '범주사전': 'tools/build_resource_db.py RULES. 도면 글자 전수 읽기(문서/자료/학교 도면.md) 뒤에 만듦.',
            '비운 칸': '정전후·양·공개는 도면이 말하지 않음. 공개(무엇을 드러내고 숨길지)는 차후 논의.',
            '뺀 것': '도면 좌표, 사람 이름이 든 방',
        },
        '방': out,
        '연결': CONNECTIONS,
        '도면이름주의': NAME_NOTES,
    }
    path = os.path.join(ROOT, 'data', 'campus_rooms.json')
    with open(path, 'w', encoding='utf-8') as fp:
        json.dump(data, fp, ensure_ascii=False, indent=1)
    print(path, '방', len(out))
    from collections import Counter
    print(Counter((o['범주']) for o in out).most_common())
    if write_unmatched:
        p = write_unmatched
        with open(p, 'w', encoding='utf-8') as fp:
            for n in sorted(unmatched):
                fp.write(f"{n}\t{','.join(sorted(unmatched[n]))}\n")
        print('미분류', len(unmatched), '->', p)


# 도면에서 읽은 건물 간 연결. 근거는 문서/자료/학교 도면.md 1절.
CONNECTIONS = [
    {'도면': 'P023 교사1차연결복도', '잇는 곳': ['대학본관', '무은재기념관', '수리과학관', '제1공학관'], '층': ['B1', '1', '2'],
     '근거': '도면 글자', '비고': '"강당" 글자도 있음. B1에 중앙광장분수 기계실'},
    {'도면': 'P024 교사2차연결복도', '조각': [['제3공학관', '강당?'], ['제5공학관', '제3공학관'], ['제5공학관', '제3공학관'],
                                      ['제4공학관', '제2공학관'], ['학생회관', '제5공학관'], ['학생회관', '제4공학관']],
     '층': ['1', '2'], '근거': '도면 글자(조각 양 끝)', '비고': '조각마다 복도 안에 UP 표시 둘. 각 끝이 상대 건물 몇 층인지는 모름'},
    {'도면': 'P055 산경화공연결통로(제1,2실험동 연결통로)', '잇는 곳': ['기계실험동', '기기 공작동', '제1실험동', '제2실험동'], '층': ['1'],
     '근거': '도면 글자', '비고': '아뜨리움, 공용회의실'},
    {'도면': 'P059 생명화학연결통로', '잇는 곳': ['생명과학관', '화학관'], '층': ['1', '2'], '근거': '도면 이름·글자', '비고': '2층 "연결복도", 계단실'},
    {'도면': 'P022 학생회관', '잇는 곳': ['교사2차연결복도'], '층': ['2', '3'], '근거': '2층 "연결통로" 글자 2개, 3층 남쪽 바깥문 2개(그림 확인)',
     '비고': '사용자: 3층 통로가 4공 쪽. 지대는 학생회관이 가장 높고 본관 쪽으로 낮아짐'},
    {'도면': 'P021 대강당', '잇는 곳': ['?'], '층': ['2'], '근거': '"연결복도" 글자', '비고': '상대 미확인'},
    {'도면': 'P071 대학체육관', '잇는 곳': ['?'], '층': ['1', '2'], '근거': '"연결통로" 글자', '비고': '상대 미확인'},
    {'도면': 'P089 BOIC', '잇는 곳': ['?'], '층': ['3'], '근거': '"브릿지" 글자', '비고': '상대 미확인'},
]

NAME_NOTES = [
    {'건물코드': 'P056', '목록 이름': '실험동가스저장고', '도면 내용': '실험실습동(CANVAS), 원자력안전실험실Ⅱ'},
    {'건물코드': 'P180', '목록 이름': '총장공관', '도면 내용': '포스텍클럽하우스(PCH)'},
    {'건물코드': 'P018', '목록 이름': '인공지능연구원(정보통신연구소)', '도면 내용': '정보통신연구소'},
    {'건물코드': 'P019', '목록 이름': 'LG연구동', '도면 내용': 'LG전자 연구동'},
    {'건물코드': 'P090', '목록 이름': '직장어린이집', '도면 내용': '설계사 도면틀 글자(타 지역 주소 등)가 섞여 있음. 캠퍼스 정보 아님'},
    {'건물코드': 'P132', '목록 이름': '대학원아파트2동', '도면 내용': '9층 도면 제목이 "대학원아파트 3동"'},
]

def summary():
    d = json.load(open(os.path.join(ROOT, 'data', 'campus_rooms.json'), encoding='utf-8'))['방']
    g = defaultdict(lambda: defaultdict(lambda: defaultdict(set)))
    for o in d:
        for l in str(o['층']).split(','):
            g[o['범주']][o['세부']][o['건물명']].add(l)
    def fl(v):
        v = sorted(v, key=lambda x: (not x.startswith('B'), len(x), x))
        return ','.join(v) if len(v) <= 6 else f'{v[0]}~{v[-1]} 각 층'
    for c in sorted(g):
        n = sum(1 for o in d if o['범주'] == c)
        print(f'\n### {c} ({n}건)\n\n| 세부 | 건물 (층) |\n|---|---|')
        for sub, bs in sorted(g[c].items()):
            print(f'| {sub} | ' + '; '.join(f'{b} ({fl(v)})' for b, v in sorted(bs.items())) + ' |')


if __name__ == '__main__':
    if '--summary' in sys.argv:
        summary(); sys.exit()
    um = None
    if '--unmatched' in sys.argv:
        um = sys.argv[sys.argv.index('--unmatched') + 1]
    main(um)
