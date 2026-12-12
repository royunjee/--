"""원클릭 자동화: 상품 카드 하나 → ① 차이나꾹 상품 정보 수집 → ② 키워드·마진 분석 → ③ GPT 상세페이지
→ ④ 쿠팡 등록 정보 채우기 → ⑤ (사장님 최종 확인) 쿠팡 임시저장 → ⑥ 노출·판매 성과.
advance()를 부를 때마다 '지금 할 수 있는 다음 단계'를 자동으로 진행한다. 사장님 확인이 필요한 ⑤만 멈춘다.
확인되지 않은 정보는 비워 두고 '확인 필요'로 표시한다 (지어내지 않음)."""
import json
from datetime import datetime
from pathlib import Path

STEPS = [('collect', '① 상품명·옵션·가격·이미지 수집'), ('analyze', '② 경쟁상품·키워드 분석'), ('margin', '③ 배송비·수수료·마진 계산'),
         ('detail', '④ GPT 상세페이지 제작'), ('coupang', '⑤ 판매처별 등록 정보 작성'), ('upload', '⑥ 쿠팡 등록 전송 (승인)'),
         ('status', '⑦ 실제 등록 상태 확인')]
DONE, WAIT, NEED, BLOCK, ERR, TODO = '✅ 성공', '⏳ 실행 중', '👆 승인·확인 필요', '🔴 API 미연결', '⛔ 오류', '⏸ 실행 대기'
OLD_LABELS = {'✅ 완료': DONE, '⏳ 진행 중': WAIT, '👆 확인 필요': NEED, '🔴 연결 필요': BLOCK, '○ 대기': TODO}


def now():
    return datetime.now().strftime('%Y-%m-%d %H:%M')


def load(path):
    p = Path(path)
    try:
        d = json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
        d = d if isinstance(d, dict) else {}
    except (ValueError, OSError):
        return {}
    for j in d.values():   # 예전 작업(v25~v28) 자동 변환: 단계 이름·상태 표시
        stp = j.setdefault('steps', {})
        if 'perf' in stp and 'status' not in stp:
            stp['status'] = stp.pop('perf')
        for k, _ in STEPS:
            stp.setdefault(k, {'상태': TODO, '메모': ''})
            stp[k]['상태'] = OLD_LABELS.get(stp[k].get('상태'), stp[k].get('상태'))
        j.setdefault('기록', [])
    return d


def save(path, jobs):
    Path(path).write_text(json.dumps(jobs, ensure_ascii=False, indent=1), encoding='utf-8')


def job_id(row):
    import hashlib
    return 'J' + hashlib.md5(row['주소'].encode('utf-8')).hexdigest()[:8]


CONCEPT_MEMO = '상세페이지 컨셉 확정 필요 — 🎯 자동화 보드 위쪽 [🎨 상세페이지 컨셉]에서 확정하면 자동으로 만들어요'


def release_concept_wait(jobs):
    """컨셉을 확정하면, 컨셉 때문에 멈춰 있던 상품들을 다시 자동 진행으로."""
    n = 0
    for j in jobs.values():
        d = j['steps']['detail']
        if d['상태'] == NEED and d.get('메모') == CONCEPT_MEMO:
            set_step(j, 'detail', TODO, '')
            n += 1
    return n


def create(path, row):
    jobs = load(path)
    jid = job_id(row)
    if jid not in jobs:
        jobs[jid] = {'id': jid, '만든 시각': now(), '키워드': row['키워드'], '주소': row['주소'], '원본': row.get('원본', ''),
                     '목록 정보': {k: row.get(k) for k in ('상품명', '1688가(¥)', '판매가', '사진', 'MOQ', '총원가', '1개당 순이익',
                                                         '마진율(%)', '분류', '총점', '신뢰도')},
                     'steps': {k: {'상태': TODO, '메모': ''} for k, _ in STEPS}, 'chat': [], 'images': [], '기록': []}
    jobs[jid]['steps']['collect'].setdefault('상태', TODO)
    save(path, jobs)
    return jid


def set_step(job, step, state, memo=''):
    keep = {k: v for k, v in job['steps'].get(step, {}).items() if k in ('요청함', '확인시각')}
    job['steps'][step] = dict(keep, **{'상태': state, '메모': memo, '시각': now()})


def trace(job, step, request, fn):
    """단계 안의 실제 요청을 실행하고 요청·응답(일부)·걸린 시간·결과를 기록."""
    import time as _t
    t0 = _t.time()
    try:
        out = fn()
        job.setdefault('기록', []).append({'시각': now(), '단계': step, '요청': request, '응답(일부)': str(out)[:200],
                                           '걸린 시간(ms)': int((_t.time() - t0) * 1000), '결과': '성공' if out else '결과 없음'})
        job['기록'] = job['기록'][-80:]
        return out
    except Exception as e:  # noqa: BLE001
        job.setdefault('기록', []).append({'시각': now(), '단계': step, '요청': request, '응답(일부)': str(e)[:200],
                                           '걸린 시간(ms)': int((_t.time() - t0) * 1000), '결과': '오류'})
        raise


# ------------------------------------------------------------- ① 수집 결과 → 확인된 사실

def facts(job, collected):
    """수집된 상세 정보가 있으면 그것을, 없으면 목록 정보만. 모르는 값은 None (= 확인 필요)."""
    c = collected or {}
    lst = job['목록 정보']
    opts = c.get('options') or {}
    return {
        '상품명': c.get('title') or (lst.get('상품명') if lst.get('상품명') != '(수집 중)' else None),
        '가격(위안)': c.get('cny') or lst.get('1688가(¥)'),
        '가격(원, 상품관 표시)': c.get('krw'),
        '옵션': {k: v for k, v in opts.items() if v} or None,
        '배송 조건': c.get('shipping') or None,
        'MOQ': c.get('moq') or (lst.get('MOQ') if isinstance(lst.get('MOQ'), int) else None),
        '이미지 수': len(c.get('images') or []) or (1 if lst.get('사진') else 0),
        '1688 원본': c.get('orig') or job.get('원본') or None,
        '정보 출처': (f"{c['출처']} (차이나꾹 화면 확인)" if c.get('출처') else '차이나꾹 상세 화면 (확장 수집, 실데이터)') if c else '검색 목록 정보만 (상세 미수집)',
    }


def unknowns(f):
    out = [k for k in ('옵션', '배송 조건', 'MOQ') if not f.get(k)]
    if not f.get('이미지 수'):
        out.append('이미지')
    return out


# ------------------------------------------------------------- ④ 쿠팡 등록 정보 (등록 준비 목록 형식)

def option_text(opts):
    """{'색상': [...], '사이즈': [...]} → '색상=블랙,그레이; 사이즈=L,XL' (coupang_upload.parse_options 형식)."""
    parts = []
    for k, vals in (opts or {}).items():
        name = '색상' if any(x in k for x in ('색', '颜色', '컬러', 'color')) else '사이즈' if any(x in k for x in ('사이즈', '尺', '크기', 'size')) else k
        vals = [str(v).replace(',', ' ').replace(';', ' ').strip() for v in vals if str(v).strip()][:30]
        if vals:
            parts.append(f'{name}=' + ','.join(vals))
    return '; '.join(parts)


def coupang_row(job, plan, html, collected, sell_price):
    c = collected or {}
    imgs = c.get('images') or ([job['목록 정보'].get('사진')] if job['목록 정보'].get('사진') else [])
    need = list(plan.get('확인필요') or []) + [f'{u} 미확인' for u in unknowns(facts(job, c))]
    return {'id': job['id'], '쿠팡상품명': plan.get('쿠팡상품명') or job['목록 정보'].get('상품명'), '판매가': sell_price or '',
            '검색어(태그)': ','.join((plan.get('검색키워드') or [])[:20]), '컨셉': plan.get('컨셉', ''),
            '옵션': option_text(c.get('options')), '대표이미지': imgs[0] if imgs else '', '추가이미지': imgs[1:10],
            '공급처 링크': job.get('원본') or job['주소'], '확인필요': ' / '.join(dict.fromkeys(map(str, need))), '상세HTML': html,
            '상태': '등록 준비', '출처': '원클릭 자동화'}


def ready_issues(row, settings):
    """최종 확인 전에 막히는 것 (있으면 등록 버튼 잠금)."""
    out = []
    if not row.get('쿠팡상품명'):
        out.append('쿠팡 상품명 없음')
    if not row.get('판매가'):
        out.append('판매가 없음 (쿠팡 시세 확인 필요)')
    if not str(row.get('대표이미지') or '').startswith('http'):
        out.append('대표 이미지 없음')
    if not settings.get('cp_wing_id'):
        out.append('WING 아이디 미입력 (🚀 마켓 상품 등록 → 기본 정보)')
    return out


# ------------------------------------------------------------- 진행 상황

def progress(job):
    done = sum(1 for k, _ in STEPS if job['steps'][k]['상태'] == DONE)
    nxt = next(((k, n) for k, n in STEPS if job['steps'][k]['상태'] != DONE), None)
    return done, nxt


def _age_sec(ts):
    try:
        return (datetime.now() - datetime.strptime(ts, '%Y-%m-%d %H:%M')).total_seconds()
    except (TypeError, ValueError):
        return 1e9


def advance(job, ctx, wait_limit=180):
    """할 수 있는 다음 단계를 자동 진행. ctx (모두 함수·값, 테스트에서 바꿔 끼울 수 있음):
      collected(url)->dict|None, open_collect(url)->bool, naver(keyword)->rows, prices, analyze(job, collected)->dict,
      gpt(facts, analysis)->plan | None(미연결), render(plan, images, price)->html, save_ready(row),
      coupang_prepare(row)->{'category':{...}} (키 없으면 None, 오류면 예외)"""
    import detailpage as dp
    import kwlab
    st = job['steps']
    url = job['주소']
    col = ctx['collected'](url)
    # ① 수집
    if st['collect']['상태'] != DONE:
        if col:
            set_step(job, 'collect', DONE, (f"{col['출처']} (실데이터)" if col.get('출처') else '상세 화면 수집 (실데이터)')
                     + ' · 확인 필요: ' + (', '.join(unknowns(facts(job, col))) or '없음'))
        elif st['collect']['상태'] == WAIT and _age_sec(st['collect'].get('시각')) > wait_limit:
            set_step(job, 'collect', ERR, '확장이 응답하지 않음 → 검색 목록 정보로 계속 (옵션·배송 조건 확인 필요)')
        elif st['collect']['상태'] in (TODO, ERR) and (not st['collect'].get('요청함')
                                                       or (st['collect']['상태'] == ERR and _age_sec(st['collect'].get('시각')) > 300)):  # 5분 뒤 다시 시도
            ok = trace(job, 'collect', '크롬 확장: 차이나꾹 상세 화면 열기 (#sd-collect)', lambda: ctx['open_collect'](url))
            set_step(job, 'collect', WAIT if ok else ERR,
                     '크롬 확장이 차이나꾹 상세 화면을 읽는 중…' if ok else '크롬에서 상세 화면을 열지 못했어요 (맥 크롬·쇼핑몰 도우미 확장 확인) → 목록 정보로 계속 · 5분 뒤 다시 시도')
            st['collect']['요청함'] = True
    collecting = st['collect']['상태'] == WAIT
    # ② 분석 (수집과 상관없이 가능)
    if st['analyze']['상태'] != DONE or (col and not job.get('분석_수집반영')):
        rows = trace(job, 'analyze', f"네이버 검색광고 키워드 도구: {job['키워드']} (7일 저장본 우선)", lambda: ctx['naver'](job['키워드'])) or []
        job['analysis'] = kwlab.analyze(job['키워드'], rows, ctx['prices'], ctx['analyze'](job, col))
        job['분석_수집반영'] = bool(col)
        set_step(job, 'analyze', DONE, job['analysis']['데이터'])
    # ③ 마진
    pi = job['analysis'].get('수익') or {}
    if pi.get('순이익') is not None:
        set_step(job, 'margin', DONE, f"1개당 순이익 {pi['순이익']:,}원 · 마진 {pi.get('이익률(%)')}% · 손익분기 {pi.get('손익분기 판매가')}원 ({pi.get('원가 근거', '')})")
    elif not pi.get('상품 원가(관부가세 포함)'):
        set_step(job, 'margin', NEED, '공급가(위안)를 아직 몰라요 → 상세 수집이 끝나면 자동 계산')
    else:
        set_step(job, 'margin', NEED, '판매가가 필요해요 (쿠팡 시세 없음) → [최종 확인]에서 판매가 입력')
    if collecting:
        return job
    f = facts(job, col)
    # ③ 상세페이지
    if st['detail']['상태'] not in (DONE, ERR):   # 오류면 자동 재시도 안 함 (비용 보호) — [다시 시도] 버튼으로만
        if job.get('plan'):
            set_step(job, 'detail', DONE, '기획 있음')
        elif ctx.get('concept_ok') is False:   # 사장님이 상세페이지 컨셉을 확정하기 전에는 AI를 부르지 않음
            set_step(job, 'detail', NEED, CONCEPT_MEMO)
        else:
            a = job['analysis']
            summary = {k: a.get(k) for k in ('키워드', '월 검색수', '구매 의도', '쿠팡 중간가', '쿠팡 리뷰 중간값')}
            summary['롱테일(구매 의도 높은 순)'] = [x['키워드'] for x in a.get('롱테일', [])[:10]]
            summary['예상 판매가'] = (a.get('수익') or {}).get('판매가')
            try:
                plan = trace(job, 'detail', 'GPT: 판매 콘셉트·상품명·검색 키워드·상세페이지 (수집된 사실만)', lambda: ctx['gpt'](f, summary))
            except Exception as e:  # noqa: BLE001
                set_step(job, 'detail', ERR, f'GPT 오류: {e}')
                plan = None
            if plan:
                job['plan'] = plan
                set_step(job, 'detail', DONE, 'GPT 자동 제작 — 채팅으로 수정 가능')
            elif job['steps']['detail']['상태'] != ERR:
                job['manual_prompt'] = dp.build_prompt([{'id': job['id'], '상품명': f['상품명'], '특징 메모': json.dumps(f, ensure_ascii=False),
                                                         '옵션': option_text((col or {}).get('options')), '판매가': summary['예상 판매가']}])
                set_step(job, 'detail', BLOCK, 'GPT API 미연결 — 키·예산을 켜거나, 무료 ChatGPT 복사 방식으로 답 붙여넣기')
    if st['detail']['상태'] != DONE:
        return job
    # ④ 쿠팡 등록 정보
    imgs = (col or {}).get('images') or ([job['목록 정보'].get('사진')] if job['목록 정보'].get('사진') else [])
    sell = (job['analysis'].get('수익') or {}).get('판매가')
    if (job.get('상세 검수') or {}).get('상태'):   # v44: [🛠 자동 제작]으로 검수까지 끝난 상세페이지
        job['html'] = job['상세 검수']['html']
    else:
        job['html'] = ctx['render'](job['plan'], imgs + job.get('images', []), sell)
    row = coupang_row(job, job['plan'], job['html'], col, sell)
    if job.get('대표이미지_수정'):
        row['대표이미지'] = job['대표이미지_수정']
    ctx['save_ready'](row)
    job['ready_id'] = row['id']
    job['스마트스토어 초안'] = {'상품명': row['쿠팡상품명'], '판매가': row['판매가'], '옵션': row['옵션'],
                           '검색 태그': (job['plan'].get('검색키워드') or [])[:10], '대표 이미지': row['대표이미지'],
                           '상태': '정보 작성 완료 — 스마트스토어 등록 API는 미구현 (복사해서 등록)'}
    if st['coupang']['상태'] not in (DONE, ERR):
        try:
            prep = trace(job, 'coupang', f"쿠팡 카테고리 추천 API: {row['쿠팡상품명']}", lambda: ctx['coupang_prepare'](row))
        except Exception as e:  # noqa: BLE001
            set_step(job, 'coupang', ERR, f'쿠팡 조회 오류: {e}')
            prep = None
        if prep:
            job['category'] = prep.get('category')
            set_step(job, 'coupang', DONE, f"카테고리 {((prep.get('category') or {}).get('name') or '')} · 등록 정보 채움")
        elif st['coupang']['상태'] != ERR:
            set_step(job, 'coupang', BLOCK, '쿠팡 API 미연결 — 등록 정보는 채웠고, 키를 넣으면 카테고리를 자동으로 찾아요')
    # ⑥ 최종 확인
    if st['upload']['상태'] not in (DONE, ERR):
        set_step(job, 'upload', NEED, '사장님 최종 확인 후 [승인 → 쿠팡 임시저장]')
    # ⑦ 등록 상태 확인 (등록 후, 10분에 한 번)
    if st['upload']['상태'] == DONE and ctx.get('coupang_status') and job.get('쿠팡 상품ID'):
        if _age_sec(st['status'].get('확인시각')) > 600:
            try:
                info = trace(job, 'status', f"쿠팡 상품 조회 API: seller-products/{job['쿠팡 상품ID']}", lambda: ctx['coupang_status'](job['쿠팡 상품ID']))
                if info is None:
                    set_step(job, 'status', BLOCK, '쿠팡 API 미연결')
                else:
                    stt = info.get('상태') or ''
                    set_step(job, 'status', DONE if ('승인완료' in stt or '판매중' in stt) else WAIT,
                             f"쿠팡 상태: {stt or '확인 불가'}" + ('' if ('승인완료' in stt or '판매중' in stt) else ' — WING에서 [승인 요청] 했는지 확인'))
            except Exception as e:  # noqa: BLE001
                set_step(job, 'status', ERR, f'상태 조회 오류: {e}')
            st['status']['확인시각'] = now()
    return job


def auto_upload_ok(job, row, settings, upload_log):
    """조건을 모두 만족할 때만 자동 임시저장: 첫 시험 등록 성공 · 🟢 우선 검토 · 확인 필요 없음 · 이미지 권한 확인 · 카테고리 있음 · GPT 기획 있음."""
    why = []
    if not any(r.get('결과') == '성공' for r in upload_log):
        why.append('첫 시험 등록 성공 기록 없음')
    if (job['목록 정보'].get('분류') or '') != '🟢 우선 검토':
        why.append('우선 검토 상품 아님')
    if row and row.get('확인필요'):
        why.append('확인 필요 항목 있음')
    if not job.get('이미지_권한_확인'):
        why.append('이미지 권한 미확인')
    if not (job.get('category') or {}).get('code'):
        why.append('카테고리 없음')
    if not job.get('plan'):
        why.append('상세페이지 없음')
    return (not why), why
