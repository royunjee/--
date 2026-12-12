"""SQLite 저장소 (표준 라이브러리 sqlite3 · 무료). 파일 하나: shop2.sqlite3"""
import json
import sqlite3
from datetime import datetime
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent.parent / 'shop2.sqlite3'

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  sku TEXT UNIQUE,
  category TEXT DEFAULT '',
  keyword TEXT DEFAULT '',
  source_url TEXT DEFAULT '',
  source_title TEXT DEFAULT '',
  features TEXT DEFAULT '',
  material TEXT DEFAULT '',
  cost_cny REAL DEFAULT 0,
  cn_ship_cny REAL DEFAULT 0,
  weight_kg REAL DEFAULT 0,
  moq INTEGER DEFAULT 1,
  options TEXT DEFAULT '',
  images TEXT DEFAULT '[]',
  comp_prices TEXT DEFAULT '[]',
  sell_price INTEGER DEFAULT 0,
  coupang_name TEXT DEFAULT '',
  tags TEXT DEFAULT '',
  detail_html TEXT DEFAULT '',
  status TEXT DEFAULT '입력',
  seller_product_id TEXT DEFAULT '',
  vendor_item_ids TEXT DEFAULT '[]',
  last_error TEXT DEFAULT '',
  data_source TEXT DEFAULT '사장님 입력',
  size_table TEXT DEFAULT '',
  color_images TEXT DEFAULT '',
  origin TEXT DEFAULT '',
  detail_status TEXT DEFAULT '',
  detail_report TEXT DEFAULT '{}',
  detail_variants TEXT DEFAULT '{}',
  copy_json TEXT DEFAULT '{}',
  theme TEXT DEFAULT '',
  video_path TEXT DEFAULT '',
  main_nobg TEXT DEFAULT '',
  detail_imgs TEXT DEFAULT '[]',
  supplier_imgs TEXT DEFAULT '[]',
  img_rights TEXT DEFAULT '',
  cg_code TEXT DEFAULT '',
  cg_info TEXT DEFAULT '{}',
  cost_krw INTEGER DEFAULT 0,
  supplier TEXT DEFAULT '',
  market_ids TEXT DEFAULT '{}',
  sell_type TEXT DEFAULT '일반',
  created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, level TEXT, action TEXT, sku TEXT, message TEXT
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
"""
JSON_COLS = ('images', 'comp_prices', 'vendor_item_ids', 'detail_report', 'detail_variants', 'copy_json', 'detail_imgs', 'supplier_imgs', 'cg_info', 'market_ids')
DICT_COLS = ('detail_report', 'detail_variants', 'copy_json', 'cg_info', 'market_ids')
COLS = ('sku', 'category', 'keyword', 'source_url', 'source_title', 'features', 'material', 'cost_cny', 'cn_ship_cny', 'weight_kg',
        'moq', 'options', 'images', 'comp_prices', 'sell_price', 'coupang_name', 'tags', 'detail_html', 'status',
        'seller_product_id', 'vendor_item_ids', 'last_error', 'data_source', 'size_table', 'color_images', 'origin',
        'detail_status', 'detail_report', 'detail_variants', 'copy_json', 'theme', 'video_path', 'main_nobg', 'detail_imgs', 'supplier_imgs', 'img_rights', 'cg_code', 'cg_info', 'stock', 'cost_krw', 'supplier', 'market_ids', 'sell_type')
ADDED = {'size_table': "TEXT DEFAULT ''", 'color_images': "TEXT DEFAULT ''", 'origin': "TEXT DEFAULT ''", 'detail_status': "TEXT DEFAULT ''",
         'detail_report': "TEXT DEFAULT '{}'", 'detail_variants': "TEXT DEFAULT '{}'", 'copy_json': "TEXT DEFAULT '{}'",
         'theme': "TEXT DEFAULT ''", 'video_path': "TEXT DEFAULT ''", 'main_nobg': "TEXT DEFAULT ''",
         'detail_imgs': "TEXT DEFAULT '[]'", 'supplier_imgs': "TEXT DEFAULT '[]'", 'img_rights': "TEXT DEFAULT ''",
         'cg_code': "TEXT DEFAULT ''", 'cg_info': "TEXT DEFAULT '{}'", 'stock': 'INTEGER DEFAULT 0',
         'cost_krw': 'INTEGER DEFAULT 0', 'supplier': "TEXT DEFAULT ''", 'market_ids': "TEXT DEFAULT '{}'", 'sell_type': "TEXT DEFAULT '일반'"}   # v43에서 추가된 칸 (예전 DB에 자동으로 붙임)


def now():
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def connect(path=None):
    c = sqlite3.connect(str(path or DEFAULT_PATH))
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    have = {r[1] for r in c.execute('PRAGMA table_info(products)')}
    for k, t in ADDED.items():
        if k not in have:
            c.execute(f'ALTER TABLE products ADD COLUMN {k} {t}')
    c.commit()
    return c


def _row(r):
    if r is None:
        return None
    d = dict(r)
    for k in JSON_COLS:
        try:
            d[k] = json.loads(d.get(k) or ('{}' if k in DICT_COLS else '[]'))
        except ValueError:
            d[k] = {} if k in DICT_COLS else []
    return d


def _enc(k, v):
    return json.dumps(v, ensure_ascii=False) if k in JSON_COLS else v


def next_sku(c, category):
    pre = {'요가복': 'Y', '필라테스복': 'P', '운동바지': 'T'}.get(category, 'X')
    n = c.execute("SELECT COUNT(*) FROM products WHERE sku LIKE ?", (pre + '-%',)).fetchone()[0]
    while True:
        n += 1
        sku = f'{pre}-{n:03d}'
        if not c.execute('SELECT 1 FROM products WHERE sku=?', (sku,)).fetchone():
            return sku


def insert(c, data):
    d = {k: data[k] for k in COLS if k in data}
    d.setdefault('sku', next_sku(c, d.get('category', '')))
    d['created_at'] = d['updated_at'] = now()
    keys = list(d)
    cur = c.execute(f"INSERT INTO products ({','.join(keys)}) VALUES ({','.join('?' * len(keys))})", [_enc(k, d[k]) for k in keys])
    c.commit()
    return cur.lastrowid


def update(c, pid, data):
    d = {k: data[k] for k in COLS if k in data and k != 'sku'}
    if not d:
        return
    d['updated_at'] = now()
    c.execute(f"UPDATE products SET {','.join(k + '=?' for k in d)} WHERE id=?", [_enc(k, v) for k, v in d.items()] + [pid])
    c.commit()


def get(c, pid):
    return _row(c.execute('SELECT * FROM products WHERE id=?', (pid,)).fetchone())


def all_products(c, category=None, keyword=None):
    q, a = 'SELECT * FROM products WHERE 1=1', []
    if category:
        q += ' AND category=?'
        a.append(category)
    if keyword:
        q += ' AND keyword=?'
        a.append(keyword)
    return [_row(r) for r in c.execute(q + ' ORDER BY id', a).fetchall()]


def delete(c, pid):
    c.execute('DELETE FROM products WHERE id=?', (pid,))
    c.commit()


def log(c, level, action, message, sku=''):
    c.execute('INSERT INTO logs (ts, level, action, sku, message) VALUES (?,?,?,?,?)', (now(), level, action, sku, str(message)[:2000]))
    c.commit()
    print(f'[{now()}] {level} {action} {sku} {message}', flush=True)   # 터미널·로그 파일에도 출력


def logs(c, limit=200):
    return [dict(r) for r in c.execute('SELECT * FROM logs ORDER BY id DESC LIMIT ?', (limit,)).fetchall()]


def get_setting(c, key, default=None):
    r = c.execute('SELECT value FROM settings WHERE key=?', (key,)).fetchone()
    if not r:
        return default
    try:
        return json.loads(r[0])
    except ValueError:
        return default


def set_setting(c, key, value):
    c.execute('INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',
              (key, json.dumps(value, ensure_ascii=False)))
    c.commit()
