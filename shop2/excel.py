"""📊 엑셀 대량 등록 · 내보내기 (무료 · openpyxl).
양식 = 상품 한 줄. 'SKU' 칸이 있으면 그 상품을 고치고, 비어 있으면 새로 만듦 → 내보내기 → 엑셀에서 고치기 → 다시 올리기."""
import io

from . import core

COLS = ['SKU', '카테고리', '키워드', '1688링크', '원문상품명', '매입가(위안)', '국내도매가(원)', '도매처', '중국배송비(위안)', '무게(kg)', '최소수량',
        '옵션', '이미지', '경쟁가격', '특징', '소재', '판매가', '사이즈표', '색상사진', '제조국', '쿠팡상품명']
HELP = {'SKU': '비우면 새 상품 · 있으면 그 상품 고침', '카테고리': '요가복/필라테스복/운동바지/과일/생활용품 (비우면 자동)', '키워드': '필수',
        '1688링크': '차이나꾹·1688 상품 주소', '매입가(위안)': '해외(1688) 상품', '국내도매가(원)': '국내 도매 상품 (둘 중 하나 필수)',
        '옵션': '색상=블랙,그레이; 사이즈=S,M,L', '이미지': '사진 주소 여러 개는 줄바꿈 또는 쉼표', '경쟁가격': '29900, 32900',
        '사이즈표': '사이즈,허리,총장 / S,60,88 / M,64,90', '색상사진': '블랙=https://… / 그레이=https://…'}


def _row_out(p):
    imgs = '\n'.join(p.get('images') or [])
    comp = ', '.join(str(x) for x in (p.get('comp_prices') or []))
    return [p.get('sku', ''), p.get('category', ''), p.get('keyword', ''), p.get('source_url', ''), p.get('source_title', ''),
            p.get('cost_cny') or '', p.get('cost_krw') or '', p.get('supplier', ''), p.get('cn_ship_cny') or '', p.get('weight_kg') or '',
            p.get('moq') or 1, p.get('options', ''), imgs, comp, p.get('features', ''), p.get('material', ''), p.get('sell_price') or '',
            (p.get('size_table') or '').replace('\n', ' / '), (p.get('color_images') or '').replace('\n', ' / '), p.get('origin', ''), p.get('coupang_name', '')]


def export_xlsx(products):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = '상품'
    ws.append(COLS)
    ws.append([HELP.get(c, '') for c in COLS])
    for p in products:
        ws.append(_row_out(p))
    for i, c in enumerate(COLS, start=1):
        ws.cell(1, i).font = Font(bold=True, color='FFFFFF')
        ws.cell(1, i).fill = PatternFill('solid', fgColor='F97316')
        ws.cell(2, i).font = Font(italic=True, color='64748B', size=9)
        ws.column_dimensions[ws.cell(1, i).column_letter].width = 14 if c not in ('이미지', '원문상품명', '쿠팡상품명', '옵션', '1688링크') else 34
    for row in ws.iter_rows(min_row=3):
        for cell in row:
            cell.alignment = Alignment(wrap_text=False, vertical='top')
    ws.freeze_panes = 'C3'
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def read_any(data, filename=''):
    """엑셀(.xlsx) 또는 CSV → [(SKU, products 행)], 오류 목록."""
    if filename.lower().endswith('.xlsx') or data[:2] == b'PK':
        from openpyxl import load_workbook
        ws = load_workbook(io.BytesIO(data), data_only=True).active
        it = ws.iter_rows(values_only=True)
        head = [str(h or '').strip() for h in next(it, [])]
        dicts = [dict(zip(head, ['' if v is None else v for v in r])) for r in it]
    else:
        import csv
        dicts = list(csv.DictReader(io.StringIO(data.decode('utf-8-sig'))))
    out, errs = [], []
    for i, d in enumerate(dicts, start=2):
        vals = [str(v or '').strip() for v in d.values()]
        if not any(vals) or str(d.get('키워드') or '').startswith('(예시)') or str(d.get('SKU') or '').startswith('비우면'):
            continue
        d = {k: (str(int(v)) if isinstance(v, float) and v.is_integer() else str(v)) for k, v in d.items() if k}
        try:
            row = core.from_input(d)
            if d.get('쿠팡상품명', '').strip():
                row['coupang_name'] = d['쿠팡상품명'].strip()[:100]
            out.append((d.get('SKU', '').strip(), row))
        except ValueError as e:
            errs.append(f'{i}행: {e}')
    return out, errs


def template_xlsx():
    ex = {'카테고리': '요가복', '키워드': '(예시) 요가복 세트', '1688링크': 'https://chinaggook.domeggook.com/mob/product/view.php?id=000&ss=1688',
          '매입가(위안)': 35, '옵션': '색상=블랙,그레이; 사이즈=S,M,L', '이미지': 'https://…/1.jpg', '경쟁가격': '29900, 32900', '특징': '하이웨스트'}
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(export_xlsx([])))
    wb.active.append([ex.get(c, '') for c in COLS])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
