"""사건·행동·장소 검사. tools/check_data.py가 부른다 (커밋 전에 돈다).

입력: data/events/*.json, data/actions.json, data/places.json, data/registry.json,
      data/items.json, data/loot_tables.json, data/world_init.json, data/campus_graph.json
출력: Checker의 err/warn에 더한다.
규격: 문서/규격/스키마.md(조건식, 효과, 세계 상태), 문서/규격/사건.md(발동, 선택지, 판정, 6-4 요약)

보는 것:
- 조건과 효과의 칸 이름이 엔진(game/engine/game.js)이 읽는 것인가
- 가리키는 사건, 사람, 장소, 물건, 물자표, 능력, 기억, 세계 키가 있는가(등록부에 있는가)
- 쓰는 세계 키에 초기값이 있는가
- 본문도 제목도 없는 사건은 `조용히`인가 (아니면 빈 화면이 뜬다)
- 판정에 성공글·실패글(또는 실패갈래)이 있는가
- `불림` 사건을 부르는 곳이 있는가, `엔딩`으로 가는 길이 있는가
- 여러 번 오는 사건에 회차 본문(`본문들`)이 있는가 (경고)

사용법: 따로 부르지 않는다. python tools/check_data.py
"""
import fnmatch, json, os, re

COND = {'요약', '모두', '하나라도', '아님', '일차', '때', '여기', '능력', '내능력', '자원', '상태', '기억', '관계',
        '함께', '떠남', '세계', '확률', '물건', '쓰임', '횟수', '용기', '짐', '물자리', '오늘', '끝남'}
CMOD = {'표시', '이상', '이하', '이다', '아님값', '양', '그릇'}
EFF = {'시간', '이동', '잠자리', '되돌아감', '자원', '얻기', '잃기', '굴리기', '상태', '기억', '잊기', '배움', '관계',
       '사람', '세계', '예약', '사건', '엔딩', '알림', '불', '끓이기', '물쓰기', '정화', '익히기', '물건상태'}
EMOD = {'조건', '표시', '더함', '용기만큼', '그릇', '출처', '만큼', '수', '단계', '합류', '떠남', '값', '언제', '내용', '확률', '곁'}
EVF = {'id', '층', '모듈', '발동', '날', '시각', '조건', '횟수', '재사용대기', '한판최대', '사람', '끝', '제목', '본문',
       '본문들', '특별', '선택지', '결과', '조용히', '이어짐', '덱', '대상', '가중치', '떠남', '설명', '메모', '근거'}
CF = {'문구', '보임', '요구', '시간', '결과', '글', '갈래', '판정', '대가', '숨김'}
JF = {'기본', '보정', '범위', '성공', '실패', '성공글', '실패글', '실패갈래'}
AF = {'id', '이름', '어디서', '보임', '조건', '시간', '결과', '글', '조사', '사건덱', '설명', '판정'}
TRIGGERS = {'날짜', '머묾', '불림', '예약', '통과', '행동', '때'}
SLEEP = {'내 방', '대피소', '불 꺼진 건물 안', '바깥', '차 안'}
# 엔진 코드가 직접 줄에 넣거나 예약하는 사건 (game/engine/game.js)
ENGINE_EVENTS = {'c03.D1', 'c03.D3', 'p.amar_boil', 'p.sick', 'p.weak', 'p.breakdown', 'p.lighter_empty', 'p.matches_empty'}


def check_events(ck, data_dir):
    def load(p):
        with open(os.path.join(data_dir, p), encoding='utf-8') as f:
            return json.load(f)
    ev_dir = os.path.join(data_dir, 'events')
    if not os.path.isdir(ev_dir):
        return
    R = load('registry.json')
    items = {i['id'] for i in load('items.json')['물건']}
    tables = {t['id'] for t in load('loot_tables.json')['물자표']}
    P = load('places.json')
    places = {p['id'] for p in P['장소']}
    npcs = {n['id'] for n in P['사람']}
    W = load('world_init.json')['값']
    graph = os.path.join(data_dir, 'campus_graph.json')
    nodes = {n['id'] for n in json.load(open(graph, encoding='utf-8'))['nodes']} if os.path.exists(graph) else None
    A = load('actions.json')['행동']
    EV = []
    for fn in sorted(os.listdir(ev_dir)):
        if fn.endswith('.json'):
            for e in load(f'events/{fn}')['사건']:
                EV.append((fn, e))
    evids = [e['id'] for _, e in EV]
    evset = set(evids)
    abil = {a['id'] for a in R['능력']}
    uses = {u['id'] for u in R['물건쓰임']} | {'불', '냄비'}
    marks = {m['id'] for m in R['자원표시']}
    res = {r['id'] for r in R['자원']} | {'물'}
    mems = [m['패턴'] for m in R['기억']]
    wkeys = [k['패턴'] for k in R['세계키']]
    rel = R['관계']['좋아지는 쪽'] + R['관계']['나빠지는 쪽']
    times = set(R['때'])
    sums = {s['id']: s['단계'] for s in R['요약']}
    called, scheduled, endings = set(), set(), set()

    def mem_ok(m):
        return m.startswith('나.조사.') or any(fnmatch.fnmatch(m, p) or fnmatch.fnmatch(p, m) for p in mems)

    def wkey_ok(k):
        k = k.replace('{여기}', 'X')
        for p in wkeys:
            rx = '^' + re.sub(r'<[^>]+>', '[^.]+', re.escape(p).replace(r'\<', '<').replace(r'\>', '>')).replace(r'\*', '.*') + '$'
            if re.match(rx, k) or re.match(rx, k.replace('*', 'X')):
                return True
        return False

    def cond(c, w):
        if c is None or c == {}:
            return
        if not isinstance(c, dict):
            ck.err(w, f'조건이 객체가 아니다: {c}')
            return
        heads = [k for k in c if k in COND]
        extra = [k for k in c if k not in COND and k not in CMOD]
        if extra:
            ck.err(w, f'모르는 조건 칸 {extra}')
        if len(heads) != 1:
            ck.err(w, f'조건 머리가 하나가 아니다 {heads}: {json.dumps(c, ensure_ascii=False)[:80]}')
            return
        h, v = heads[0], c[heads[0]]
        if h in ('모두', '하나라도'):
            for x in v:
                cond(x, w)
        elif h == '아님':
            cond(v, w)
        elif h == '일차' and not (isinstance(v, list) and len(v) == 2 and v[0] <= v[1]):
            ck.err(w, f'일차는 [처음, 끝]: {v}')
        elif h == '때':
            for x in (v if isinstance(v, list) else [v]):
                if x not in times:
                    ck.err(w, f'모르는 때 {x}')
        elif h == '여기' and '*' not in v and v not in places:
            ck.err(w, f'장소 목록에 없는 곳 {v}')
        elif h in ('능력', '내능력') and v not in abil:
            ck.err(w, f'등록부에 없는 능력 {v}')
        elif h == '자원':
            if v not in res:
                ck.err(w, f'모르는 자원 {v}')
            if c.get('표시') and c['표시'] not in marks:
                ck.err(w, f'모르는 표시 {c["표시"]}')
            if '이상' not in c and '이하' not in c:
                ck.err(w, '자원 조건에 이상이나 이하가 없다')
        elif h == '기억' and not mem_ok(v):
            ck.err(w, f'등록부에 없는 기억 {v}')
        elif h == '관계':
            if v not in npcs:
                ck.err(w, f'없는 사람 {v}')
            for k in ('이다', '이상', '이하'):
                if k in c and c[k] not in rel:
                    ck.err(w, f'모르는 관계 단계 {c[k]}')
            if not any(k in c for k in ('이다', '이상', '이하')):
                ck.err(w, '관계 조건에 단계가 없다')
        elif h in ('함께', '떠남') and v not in npcs:
            ck.err(w, f'없는 사람 {v}')
        elif h == '세계' and not wkey_ok(v):
            ck.err(w, f'등록부에 없는 세계 키 {v}')
        elif h == '물건' and v not in items:
            ck.err(w, f'없는 물건 {v}')
        elif h == '쓰임' and v not in uses:
            ck.err(w, f'모르는 쓰임 {v}')
        elif h in ('횟수', '끝남') and v not in evset:
            ck.err(w, f'없는 사건 {v}')
        elif h == '요약':
            if v not in sums:
                ck.err(w, f'모르는 요약 {v}')
            else:
                for k in ('이다', '이상', '이하'):
                    if k in c and c[k] not in sums[v]:
                        ck.err(w, f'요약 {v}에 없는 단계 {c[k]}')

    def effs(lst, w):
        for e in lst or []:
            heads = [k for k in e if k in EFF]
            extra = [k for k in e if k not in EFF and k not in EMOD]
            if extra:
                ck.err(w, f'모르는 효과 칸 {extra}')
            if len(heads) != 1:
                ck.err(w, f'효과 머리가 하나가 아니다 {heads}: {json.dumps(e, ensure_ascii=False)[:80]}')
                continue
            h, v = heads[0], e[heads[0]]
            cond(e.get('조건'), w)
            if h == '이동' and v not in places:
                ck.err(w, f'장소 목록에 없는 곳으로 이동 {v}')
            elif h == '자원':
                if v not in res:
                    ck.err(w, f'모르는 자원 {v}')
                if e.get('표시') and e['표시'] not in marks:
                    ck.err(w, f'모르는 표시 {e["표시"]}')
            elif h in ('얻기', '잃기') and v not in items:
                ck.err(w, f'없는 물건 {v}')
            elif h == '굴리기' and v not in tables:
                ck.err(w, f'없는 물자표 {v}')
            elif h == '상태' and v not in ('추위', '아픔', '스트레스'):
                ck.err(w, f'모르는 상태 {v}')
            elif h == '기억' and not mem_ok(v):
                ck.err(w, f'등록부에 없는 기억 {v}')
            elif h == '알림' and not mem_ok(e.get('내용', '')):
                ck.err(w, f'등록부에 없는 기억 {e.get("내용")}')
            elif h == '관계':
                if v not in npcs:
                    ck.err(w, f'없는 사람 {v}')
                if e.get('단계') not in rel + ['+1', '-1']:
                    ck.err(w, f'모르는 관계 단계 {e.get("단계")}')
            elif h == '사람' and v not in npcs:
                ck.err(w, f'없는 사람 {v}')
            elif h == '세계' and not wkey_ok(v):
                ck.err(w, f'등록부에 없는 세계 키 {v}')
            elif h == '예약':
                scheduled.add(v)
                if v not in evset:
                    ck.err(w, f'없는 사건을 예약 {v}')
                if not re.match(r'^(\+\d+(~\d+)?(시간|일|분)|다음 아침)$', str(e.get('언제', ''))):
                    ck.err(w, f'언제 형식: {e.get("언제")}')
            elif h == '사건':
                called.add(v)
                if v not in evset:
                    ck.err(w, f'없는 사건 {v}')
            elif h == '엔딩':
                endings.add(v)
                if f'end.{v}' not in evset and v != 'death':
                    ck.err(w, f'엔딩 사건 end.{v}가 없다')
            elif h == '잠자리' and v not in SLEEP:
                ck.err(w, f'모르는 잠자리 {v}')
            if '곁' in e:
                for x in ([e['곁']] if isinstance(e['곁'], str) else e['곁']):
                    if x not in npcs:
                        ck.err(w, f'없는 사람 {x}')

    for x in sorted({i for i in evids if evids.count(i) > 1}):
        ck.err('사건', f'겹치는 id {x}')
    for fn, e in EV:
        w = f'{fn} {e["id"]}'
        for k in e:
            if k not in EVF:
                ck.err(w, f'모르는 사건 칸 {k}')
        if e.get('층') != '엔딩' and e.get('발동') not in TRIGGERS:
            ck.err(w, f'모르는 발동 {e.get("발동")}')
        if e.get('횟수') not in (None, '한 번', '여러 번'):
            ck.err(w, f'횟수는 한 번 또는 여러 번: {e.get("횟수")}')
        if e.get('사람') and e['사람'] not in npcs:
            ck.err(w, f'없는 사람 {e["사람"]}')
        if not e.get('조용히') and not e.get('제목'):
            ck.err(w, '제목이 없다. 보여 주지 않는 사건이면 조용히: true')
        if not e.get('조용히') and not e.get('본문') and not e.get('본문들') and not e.get('특별'):
            ck.err(w, '본문이 없다. 보여 주지 않는 사건이면 조용히: true')
        if e.get('횟수') == '여러 번' and not e.get('조용히') and not e.get('본문들'):
            ck.warn(w, '여러 번 오는데 회차 본문(본문들)이 없다')
        cond(e.get('조건'), w)
        cond(e.get('끝'), w)
        for sp in e.get('특별', []):
            cond(sp.get('조건'), w)
        effs(e.get('결과'), w)
        for c in e.get('선택지', []):
            cw = f'{w} [{c.get("문구")}]'
            for k in c:
                if k not in CF:
                    ck.err(cw, f'모르는 선택지 칸 {k}')
            if isinstance(c.get('시간'), int) and c['시간'] % 10:
                ck.err(cw, f'시간은 10분 단위다(엔진이 올림한다): {c["시간"]}')
            cond(c.get('보임'), cw)
            cond(c.get('요구'), cw)
            effs(c.get('결과'), cw)
            effs(c.get('대가'), cw)
            for g in c.get('갈래', []):
                cond(g.get('조건'), cw)
                effs(g.get('결과'), cw)
            j = c.get('판정')
            if j:
                for k in j:
                    if k not in JF:
                        ck.err(cw, f'모르는 판정 칸 {k}')
                for b in j.get('보정', []):
                    cond(b.get('조건'), cw)
                effs(j.get('성공'), cw)
                effs(j.get('실패'), cw)
                for g in j.get('실패갈래', []):
                    effs(g.get('결과'), cw)
                if (j.get('성공') and not j.get('성공글')) or (not j.get('실패글') and not j.get('실패갈래')):
                    ck.err(cw, '판정의 결과를 보여 줄 글(성공글, 실패글 또는 실패갈래)이 없다')
    for a in A:
        w = f'actions.json {a["id"]}'
        for k in a:
            if k not in AF:
                ck.err(w, f'모르는 행동 칸 {k}')
        if a['어디서'] != '*':
            for p in a['어디서']:
                if p not in places:
                    ck.err(w, f'장소 목록에 없는 곳 {p}')
        if isinstance(a.get('시간'), int) and a['시간'] % 10:
            ck.err(w, f'시간은 10분 단위다(엔진이 올림한다): {a["시간"]}')
        cond(a.get('보임'), w)
        cond(a.get('조건'), w)
        effs(a.get('결과'), w)
    for p in P['장소']:
        w = f'places.json {p["id"]}'
        if nodes is not None and p['id'] not in nodes:
            ck.err(w, '캠퍼스 그래프에 없는 장소')
        cond(p.get('조건'), w)
        for sp in p.get('특별', []):
            cond(sp.get('조건'), w)
    for n in P['사람']:
        for x in n.get('능력', []):
            if x not in abil:
                ck.err(f'places.json {n["id"]}', f'등록부에 없는 능력 {x}')
    for fn, e in EV:
        if e.get('발동') == '불림' and e['id'] not in called:
            ck.err(f'{fn} {e["id"]}', '불림 사건인데 부르는 곳이 없다')
        if e.get('발동') == '예약' and e['id'] not in scheduled and e['id'] not in ENGINE_EVENTS:
            ck.err(f'{fn} {e["id"]}', '예약 사건인데 예약하는 곳이 없다')
        if e.get('층') == '엔딩' and e['id'][4:] not in endings and e['id'] not in ('end.death', 'end.survive'):
            ck.err(f'{fn} {e["id"]}', '엔딩으로 가는 길이 없다')
    used = set()
    for _, e in EV:
        used |= set(re.findall(r'"세계": "([^"]+)"', json.dumps(e, ensure_ascii=False)))
    for a in A + P['장소']:
        used |= set(re.findall(r'"세계": "([^"]+)"', json.dumps(a, ensure_ascii=False)))
    for k in sorted(used):
        if '{여기}' not in k and not any(fnmatch.fnmatch(k, p) for p in W):
            ck.err('world_init.json', f'쓰는데 초기값이 없는 세계 키 {k}')
    text = json.dumps([e for _, e in EV] + A + P['장소'], ensure_ascii=False)
    for m in mems:
        if '*' not in m and m not in text:
            ck.warn('registry.json', f'어디서도 쓰지 않는 기억 {m}')
