"""🚀 자동 상품등록 (v117) — 체크한 상품을 차례로: 추천 판매가 → 상세페이지(사진 보고 GPT 또는 규칙) → 쿠팡 기준 검사 → '등록 준비 완료'.
마지막 등록은 사장님이 [모두 등록]을 눌러야 실행 (쿠팡 일반/로켓그로스 · 스마트스토어 · 11번가). 진행 상황은 화면에서 실시간으로.
"""
import threading
import time
import traceback
import uuid

HOOKS = {}            # web.py 가 채움: conn, costs, build_one, photo_auto, register, market_register, templates
JOBS = {}             # 진행 중·최근 작업 (메모리 · 프로그램을 다시 켜면 비어요 — 상품 상태는 DB에 남음)
_lock = threading.Lock()
DETAIL_MODES = {'photo': '사진 보고 GPT가 문구 (API 사용)', 'rule': '상품 정보로 기본 문구 (토큰 0)', 'keep': '지금 상세 그대로 (완성된 것만)'}


def _now():
    return time.strftime('%H:%M:%S')


def start(product_ids, opts):
    from . import db
    c = HOOKS['conn']()
    items = []
    for pid in product_ids:
        p = db.get(c, int(pid))
        if p:
            items.append({'video': '', 'pid': p['id'], 'sku': p['sku'], 'name': p.get('coupang_name') or p.get('keyword') or p['sku'], 'img': (p.get('images') or [''])[0],
                          'steps': {'price': '대기', 'detail': '대기', 'check': '대기'}, 'status': '대기', 'msg': '', 'log': []})
    if not items:
        raise ValueError('상품을 체크해 주세요')
    job = {'id': uuid.uuid4().hex[:8], 'created': time.strftime('%Y-%m-%d %H:%M'), 'opts': opts, 'items': items, 'state': 'running', 'result': ''}
    with _lock:
        JOBS[job['id']] = job
        for k in sorted(JOBS)[:-20]:
            JOBS.pop(k, None)
    threading.Thread(target=_run, args=(job,), daemon=True).start()
    return job


def _log(it, msg):
    it['log'].append(f'{_now()} {msg}')
    it['msg'] = msg


def _run(job):
    from . import core, coupang_std, db
    c = HOOKS['conn']()
    opts = job['opts']
    for it in job['items']:
        if job.get('stop'):
            it['status'] = '멈춤'
            continue
        it['status'] = '진행 중'
        try:
            p = db.get(c, it['pid'])
            # ① 판매가
            it['steps']['price'] = '진행'
            if not p.get('sell_price'):
                props = core.price_proposals(p, HOOKS['costs'](c))
                best = next((x for x in props if x.get('추천')), props[-1] if props else None)
                if best and best.get('판매가'):
                    db.update(c, p['id'], {'sell_price': best['판매가']})
                    _log(it, f"추천 판매가 {best['판매가']:,}원 넣음")
                else:
                    _log(it, '원가가 없어 판매가를 못 정했어요')
            it['steps']['price'] = '완료'
            p = db.get(c, p['id'])
            # ② 상세페이지
            it['steps']['detail'] = '진행'
            mode = opts.get('detail') or 'photo'
            if mode == 'keep' and p.get('detail_status') == '완성':
                _log(it, '이미 완성된 상세를 그대로 써요')
            else:
                if mode == 'photo':
                    _log(it, '사진을 보고 장점·문구 만드는 중…')
                    res = HOOKS['photo_auto'](c, p.get('images') or [], '', p)
                    copy = {'concept': (res.get('sub_copy') or '')[:22], 'headline': res.get('main_copy', ''), 'sub': res.get('sub_copy', ''),
                            'points': [{'title': x['title'], 'desc': x['desc']} for x in res.get('adv_copy') or []][:4], 'target': res.get('target', ''),
                            'recommend_for': (res.get('pains') or [])[:3], 'by': res.get('how', '')}
                    upd = {'copy_json': copy}
                    if res.get('coupang_name') and not p.get('coupang_name'):
                        upd['coupang_name'] = res['coupang_name']
                    if res.get('longtail') and not p.get('tags'):
                        upd['tags'] = ', '.join(res['longtail'])
                    db.update(c, p['id'], upd)
                    _log(it, res.get('how', ''))
                    if res.get('cautions'):
                        _log(it, '확인 필요: ' + ' · '.join(res['cautions'][:3]))
                else:
                    copy = p.get('copy_json') or coupang_std.auto_copy(p)
                p = db.get(c, p['id'])
                tid = opts.get('template') or 'auto'
                if tid == 'auto' or tid not in HOOKS['templates']:
                    tid = coupang_std.pick_template(p.get('category'))
                out = HOOKS['build_one'](c, p, copy=p.get('copy_json') or copy, themes=[tid])
                _log(it, f"상세페이지 {out['detail_status']} ({tid})")
            it['steps']['detail'] = '완료'
            # ③ 쿠팡 기준·등록 준비 검사
            it['steps']['check'] = '진행'
            p = db.get(c, p['id'])
            miss = core.readiness(p)
            rep = p.get('detail_report') or {}
            fonts = coupang_std.font_check(p.get('detail_html') or '')
            probs = list(miss) + [f for f in fonts['problems']]
            if (rep.get('coupang') or {}).get('errors'):
                probs += ['쿠팡 기준: ' + e for e in rep['coupang']['errors']]
            it['steps']['check'] = '완료'
            if opts.get('video'):
                vr = HOOKS['make_video'](c, p['id'], opts.get('video_ratio') or 'shorts')
                it['video'] = vr.get('url') if vr.get('ok') else ''
                _log(it, ('🎬 영상: ' if vr.get('ok') else '영상 실패: ') + vr.get('message', ''))
            if p.get('status') == '등록됨':
                it['status'] = '이미 등록됨'
                _log(it, '쿠팡에 이미 등록된 상품이에요')
            elif probs:
                it['status'] = '고칠 것 있음'
                it['problems'] = probs[:6]
                _log(it, '고칠 것: ' + ' / '.join(probs[:3]))
            else:
                it['status'] = '등록 준비 완료'
                _log(it, '✅ 등록 준비 완료')
        except Exception as e:  # noqa: BLE001 — 한 상품이 실패해도 다음 상품 계속
            it['status'] = '실패'
            _log(it, f'오류: {str(e)[:160]}')
            it['trace'] = traceback.format_exc()[-600:]
            for k, v in it['steps'].items():
                if v == '진행':
                    it['steps'][k] = '실패'
    job['state'] = 'ready'


def approve(job_id):
    """[모두 등록] — '등록 준비 완료' 상품만 쿠팡(일반/로켓그로스) + 고른 쇼핑몰에 올림."""
    from . import db
    job = JOBS.get(job_id)
    if not job:
        raise ValueError('작업을 찾을 수 없어요 (프로그램을 다시 켰다면 다시 [자동으로 준비]를 눌러 주세요)')
    if job['state'] == 'running':
        raise ValueError('아직 준비 중이에요')
    c = HOOKS['conn']()
    opts = job['opts']
    ready = [it for it in job['items'] if it['status'] == '등록 준비 완료']
    if not ready:
        raise ValueError('등록 준비 완료된 상품이 없어요')
    job['state'] = 'registering'
    msgs = []
    if opts.get('coupang', True):
        stype = '로켓그로스' if opts.get('sell_type') == '로켓그로스' else '일반'
        for it in ready:
            db.update(c, it['pid'], {'sell_type': stype})
        prods = [db.get(c, it['pid']) for it in ready]
        summ = HOOKS['register'](c, prods)
        msgs.append(f"쿠팡 {stype} [{summ['모드']}] 성공 {summ['성공']} · 실패 {summ['실패']} · 건너뜀 {summ['건너뜀']}" + (f" · ⛔ {summ['멈춤']}" if summ.get('멈춤') else ''))
        for it in ready:
            p = db.get(c, it['pid'])
            it['status'] = '등록됨' if p.get('status') == '등록됨' else ('테스트 통과' if p.get('status') == '준비완료' else ('실패' if p.get('status') == '실패' else it['status']))
            _log(it, f"쿠팡: {p.get('status')}" + (f" · {p.get('last_error')}" if p.get('last_error') else ''))
    for m in opts.get('markets') or []:
        if m in ('naver', 'st11'):
            prods = [db.get(c, it['pid']) for it in ready]
            r = HOOKS['market_register'](c, m, prods)
            msgs.append(f"{r['name']} [{r['mode']}] 성공 {r['ok']} · 실패 {r['bad']}" + (f" · {r['err']}" if r.get('err') else ''))
    job['state'] = 'done'
    job['result'] = ' / '.join(msgs)
    db.log(c, 'INFO', 'autoreg', '자동 등록: ' + job['result'])
    return job


def candidate_to_product(c, idx):
    """AI 상품 찾기 후보 → 상품 목록에 저장."""
    from . import core, db
    lst = sorted(db.get_setting(c, 'agent_candidates', []) or [], key=lambda x: -x.get('profit_mid', 0))
    if not (0 <= idx < len(lst)):
        raise ValueError('후보를 찾을 수 없어요')
    cd = lst[idx]
    kw = (cd.get('keyword') or cd.get('title') or '후보 상품')[:40]
    row = core.from_input({'keyword': kw, 'source_title': cd.get('title') or '', 'source_url': cd.get('source_url') or '', 'cost_cny': cd.get('cost_cny') or 0,
                           'images': cd.get('image') or '', 'comp_prices': ','.join(str(x) for x in [cd.get('coupang_low'), cd.get('coupang_mid')] if x),
                           'category': core.classify(cd.get('title') or kw, kw)[0] or '생활용품'})
    row['data_source'] = 'AI 상품 찾기'
    return db.insert(c, row)
