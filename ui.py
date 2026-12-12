"""화면 꾸미기 (SaaS 대시보드 스타일). 숫자·글자는 모두 html.escape 처리."""
import html

CSS = """
<style>
.block-container{padding-top:1.6rem;max-width:1400px}
section[data-testid="stSidebar"]{background:#0f172a}
section[data-testid="stSidebar"] *{color:#e2e8f0}
section[data-testid="stSidebar"] [role="radiogroup"] label{padding:6px 8px;border-radius:8px;margin:2px 0}
section[data-testid="stSidebar"] [role="radiogroup"] label:hover{background:#1e293b}
.sd-h1{font:700 26px/1.25 -apple-system,'Apple SD Gothic Neo',sans-serif;color:#0f172a;margin:0 0 4px}
.sd-sub{color:#64748b;font-size:14px;margin-bottom:18px}
.sd-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:14px;margin:6px 0 20px}
.sd-kpi{background:#fff;border:1px solid #e2e8f0;border-radius:14px;padding:16px 18px;box-shadow:0 1px 2px rgba(15,23,42,.04)}
.sd-kpi .l{color:#64748b;font-size:13px;margin-bottom:6px}
.sd-kpi .v{color:#0f172a;font:700 30px/1.1 -apple-system,sans-serif}
.sd-kpi .s{color:#94a3b8;font-size:12px;margin-top:6px}
.sd-kpi.accent{border-top:4px solid #f97316}.sd-kpi.good{border-top:4px solid #16a34a}.sd-kpi.info{border-top:4px solid #2563eb}
.sd-badge{display:inline-block;padding:2px 9px;border-radius:999px;font-size:12px;font-weight:600;margin:2px 4px 2px 0;white-space:nowrap}
.b-green{background:#dcfce7;color:#166534}.b-orange{background:#ffedd5;color:#9a3412}.b-red{background:#fee2e2;color:#991b1b}
.b-yellow{background:#fef9c3;color:#854d0e}.b-gray{background:#f1f5f9;color:#334155}.b-blue{background:#dbeafe;color:#1e40af}
.sd-card-t{font-weight:700;color:#0f172a;font-size:15px;line-height:1.35;min-height:40px;margin:6px 0}
.sd-card-g{display:grid;grid-template-columns:1fr 1fr;gap:6px 10px;font-size:13px;color:#475569;margin:6px 0}
.sd-card-g b{color:#0f172a;font-size:15px}
.sd-profit{color:#16a34a}.sd-loss{color:#dc2626}
.sd-steps{display:flex;gap:8px;flex-wrap:wrap;margin:4px 0 18px}
.sd-step{flex:1;min-width:120px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:10px 12px;font-size:13px;color:#334155}
.sd-step b{display:block;font-size:20px;color:#0f172a}

.sd-pipe{display:flex;align-items:center;gap:0;margin:6px 0 2px}
.sd-dot{width:22px;height:22px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:700;color:#fff;flex:none}
.sd-bar{height:3px;flex:1;background:#e2e8f0;min-width:10px}
.sd-bar.on{background:#16a34a}
.d-ok{background:#16a34a}.d-run{background:#2563eb}.d-need{background:#f97316}.d-off{background:#dc2626}.d-err{background:#7f1d1d}.d-todo{background:#cbd5e1;color:#475569}
.sd-plabels{display:flex;justify-content:space-between;font-size:10px;color:#64748b;margin-bottom:4px}
.sd-section{font:700 18px/1.3 -apple-system,sans-serif;color:#0f172a;margin:18px 0 8px}
.sd-hint{color:#64748b;font-size:13px;margin:-4px 0 10px}
</style>
"""

STATE_CLASS = {'🟢': 'b-green', '🟠': 'b-orange', '🔴': 'b-red', '🟡': 'b-yellow', '⛔': 'b-red', '⚪': 'b-gray', '🔵': 'b-blue', '🧩': 'b-gray'}


def e(x):
    return html.escape(str(x if x is not None else ''))


def won(n):
    return f'{int(n):,}원' if isinstance(n, (int, float)) else '미확인'


def badge(text):
    t = str(text or '')
    cls = next((c for k, c in STATE_CLASS.items() if t.startswith(k)), 'b-gray')
    return f'<span class="sd-badge {cls}">{e(t)}</span>'


def header(title, sub=''):
    return f'<div class="sd-h1">{e(title)}</div>' + (f'<div class="sd-sub">{e(sub)}</div>' if sub else '')


def kpis(items):
    """items: [(라벨, 값, 보조설명, 'accent'|'good'|'info'|'')]"""
    cells = ''.join(f'<div class="sd-kpi {e(c)}"><div class="l">{e(l)}</div><div class="v">{e(v)}</div>'
                    f'<div class="s">{e(s)}</div></div>' for l, v, s, c in items)
    return f'<div class="sd-kpis">{cells}</div>'


def steps(items):
    return '<div class="sd-steps">' + ''.join(f'<div class="sd-step">{e(l)}<b>{e(v)}</b></div>' for l, v in items) + '</div>'


def competition(r):
    lvl = r.get('쿠팡 경쟁')
    if lvl:
        return f'경쟁 {lvl}'
    if r.get('경쟁'):
        return f"경쟁 {r['경쟁']} (네이버)"
    return '경쟁 미확인'


def product_card(r):
    p = r.get('1개당 순이익')
    pcls = 'sd-profit' if isinstance(p, (int, float)) and p > 0 else 'sd-loss'
    return (f'{badge(r.get("분류"))}{badge("신뢰도 " + str(r.get("신뢰도")))}{badge(competition(r))}'
            f'<div class="sd-card-t">{e(str(r.get("상품명"))[:60])}</div>'
            f'<div class="sd-card-g">'
            f'<div>예상 판매가<br><b>{won(r.get("판매가"))}</b></div>'
            f'<div>확인된 원가<br><b>{won(r.get("총원가"))}</b><br><span style="font-size:11px">{e(r.get("공급가 상태"))}</span></div>'
            f'<div>순이익<br><b class="{pcls}">{won(p)}</b></div>'
            f'<div>마진율<br><b>{e(r.get("마진율(%)")) if r.get("마진율(%)") is not None else "미확인"}{"%" if r.get("마진율(%)") is not None else ""}</b></div>'
            f'</div><div style="font-size:12px;color:#64748b">총점 <b style="color:#0f172a">{e(r.get("총점"))}</b> · {e(r.get("키워드"))} · {e(r.get("추천 구매처"))}</div>')


DOT = {'✅': 'd-ok', '⏳': 'd-run', '👆': 'd-need', '🔴': 'd-off', '⛔': 'd-err', '⏸': 'd-todo'}
SHORT = ['수집', '분석', '마진', '상세', '등록정보', '전송', '확인']


def pipeline(states):
    """7단계 진행을 점과 선으로: states = ['✅ 성공', '⏳ 실행 중', ...]."""
    parts = []
    for i, s in enumerate(states):
        cls = DOT.get(str(s)[:1], 'd-todo')
        if i:
            parts.append(f'<div class="sd-bar {"on" if str(states[i - 1]).startswith("✅") else ""}"></div>')
        parts.append(f'<div class="sd-dot {cls}" title="{e(SHORT[i] if i < len(SHORT) else i)}: {e(s)}">{i + 1}</div>')
    labels = ''.join(f'<span>{e(x)}</span>' for x in SHORT[:len(states)])
    return f'<div class="sd-pipe">{"".join(parts)}</div><div class="sd-plabels">{labels}</div>'


def section(title, hint=''):
    return f'<div class="sd-section">{e(title)}</div>' + (f'<div class="sd-hint">{e(hint)}</div>' if hint else '')
