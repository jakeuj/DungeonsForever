# -*- coding: utf-8 -*-
"""在 Lua 5.1 裡用假的客戶端載入插件並開遍各頁，記下顯示文字、錯誤和存檔。

crawl() 跑多個插件樹和語系，diff() 比較同一組工作在兩個插件樹上的結果。
"""
import base64, collections, ctypes, gc, os, re, struct, sys, zlib
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
MAIN = 'DungeonsForever'
# 這幾個照原本的順序載入，作者新增的子插件排在後面
ORDER = ['DungeonsForeverExplore', 'DungeonsForeverProf', 'DungeonsForeverSpell', 'DungeonsForeverClass',
         'DungeonsForeverGear', 'DungeonsForeverFaction', 'DungeonsForeverPvP', 'DungeonsForeverSearch']
PARTS = 16
MODES = [('det', p) for p in range(PARTS)] + [('raid', None), ('main', None), ('list', None)]
# 副本名稱與地名的繁簡寫法，確認搜尋結果
QUERY = ['厄運', '厄运', '黑石', '斯坦索姆', '修道院', 'Strat', '死亡矿井', '死亡礦坑', '諾姆瑞根', '诺莫瑞根', '監獄', '监狱', '領主大廳', 'xyz']
MOCK_NAMES = ('物品名稱', '法術名稱', '任務名稱', '地圖', '地區', '聲望')

DUMP = b'''function(t) local seen={} local function d(t) if type(t)~="table" then return type(t)=="function" and "f" or tostring(t) end
if seen[t] then return "@" end seen[t]=true local ks,m={},{} for k,v in pairs(t) do ks[#ks+1]=tostring(k) m[tostring(k)]=v end table.sort(ks)
local o={} for _,k in ipairs(ks) do o[#o+1]=k.."="..d(m[k]) end seen[t]=nil return "{"..table.concat(o,",").."}" end return d(t) end'''
LOGIN = b'''DungeonsForeverDB=nil FIRE('ADDON_LOADED','DungeonsForever') local ks={} for k in pairs(META) do if k~='DungeonsForever' then ks[#ks+1]=k end end
table.sort(ks) for _,k in ipairs(ks) do FIRE('ADDON_LOADED',k) end FIRE('PLAYER_LOGIN') FIRE('PLAYER_ENTERING_WORLD',true) NOW=NOW+10 FLUSH() UPD() FLUSH()'''


def read(p):
    with open(p, 'rb') as h:
        return h.read()


def includes(root, path):
    """XML 載入的檔案，照順序。"""
    base = os.path.dirname(path)
    x = re.sub(r'<!--.*?-->', '', read(f'{root}/{path}').decode('utf-8-sig'), flags=re.S)
    for m in re.finditer(r'<(?:Script|Include)\s+file="([^"]+)"', x):
        f = m[1].replace('\\', '/')
        f = next((c for c in (f'{base}/{f}' if base else f, f) if os.path.exists(f'{root}/{c}')), None)
        if f and f.lower().endswith('.xml'):
            yield from includes(root, f)
        elif f:
            yield f


def toc_files(root, toc, loc):
    for l in read(f'{root}/{toc}.toc').decode('utf-8-sig').splitlines():
        m = re.match(r'([^#\s]\S*\.(?:lua|xml))\s*(.*)$', l.strip(), re.I)
        if not m:
            continue
        only = re.search(r'AllowLoadTextLocale ([^\]]+)', m[2])
        if only and loc not in only[1]:
            continue
        f = m[1].replace('\\', '/')
        if f.lower().endswith('.xml'):
            yield from includes(root, f)
        else:
            yield f


def cbor(b, L):
    """插件內嵌資料用的 CBOR，只支援它用到的型別。"""
    p = 0

    def item():
        nonlocal p
        mt, ai = b[p] >> 5, b[p] & 31
        p += 1
        if mt == 7:
            if ai in (20, 21):
                return ai == 21
            if ai in (22, 23):
                return None
            n = {25: 2, 26: 4, 27: 8}[ai]
            x = struct.unpack('>' + {2: 'e', 4: 'f', 8: 'd'}[n], b[p:p + n])[0]
            p += n
            return int(x) if x == int(x) else x
        if ai < 24:
            v = ai
        elif ai == 31:
            v = None
        else:
            n = 1 << (ai - 24)
            v = int.from_bytes(b[p:p + n], 'big')
            p += n
        if mt == 0:
            return v
        if mt == 1:
            return -1 - v
        if mt in (2, 3):
            p += v
            return b[p - v:p]
        if mt == 6:
            raise ValueError('CBOR tag')
        t, i = L.table(), 0
        while v is None or i < v:
            if v is None and b[p] == 255:
                p += 1
                break
            i += 1
            if mt == 4:
                t[i] = item()
            else:
                k = item()
                t[k] = item()
        return t
    return item()


def subs(tree):
    have = [d for d in os.listdir(tree) if d.startswith(MAIN) and d != MAIN and os.path.isfile(f'{tree}/{d}/{d}.toc')]
    return [d for d in ORDER if d in have] + sorted(set(have) - set(ORDER))


def boot(tree, loc):
    """載入主插件和全部子插件。回傳 (Lua 環境, 載入失敗清單, loadstring)。"""
    import lupa.lua51 as lupa
    L = lupa.LuaRuntime(encoding=None, unpack_returned_tuples=True)
    load = L.eval(b'function(s,n) local f,e=loadstring(s,n) if not f then error(e) end return f end')
    G = L.globals()
    G.PY_B64 = lambda x, *a: base64.b64decode(x)
    G.PY_ZIP = lambda x, *a: zlib.decompress(x, -15 if a and a[0] == 0 else 15)
    G.PY_CBOR = lambda x, *a: cbor(x, L)
    mock = read(f'{HERE}/mock.lua')
    if loc == 'zhTW':  # 台服客戶端的名稱會混用 U+2027，模擬時故意帶上
        for w in MOCK_NAMES:
            mock = mock.replace(f'"{w}"'.encode(), f'"{w[:1]}\u2027{w[1:]}"'.encode())
    load(mock, b'=mock')(L.table_from({b'locale': loc.encode()}))
    fail = []
    for a in [MAIN] + subs(tree):
        root = f'{tree}/{a}'
        meta = L.table()
        for l in read(f'{root}/{a}.toc').decode('utf-8-sig').splitlines():
            m = re.match(r'##\s*([^:]+):\s*(.*)$', l)
            if m:
                meta[m[1].strip().encode()] = m[2].encode()
        G.META[a.encode()] = meta
        ns = G.ns if a == MAIN else L.table()
        for f in toc_files(root, a, loc):
            try:
                load(read(f'{root}/{f}').removeprefix(b'\xef\xbb\xbf'), f'@{a}/{f}'.encode())(a.encode(), ns)
            except Exception as e:
                fail.append(f'{a}/{f}: {str(e)[:200]}')
    return L, fail, load


def run(job):
    tree, loc, mode, part = job
    L, fail, load = boot(tree, loc)
    G = L.globals()
    u = lambda x: x.decode('utf-8', 'replace')
    G.CASE, G.PART, G.PARTS = mode.encode(), part, PARTS
    G.QUERY = L.table_from([q.encode() for q in QUERY])
    stop = ''
    try:
        L.execute(LOGIN)
        stat = u(load(read(f'{HERE}/crawl.lua'), b'=crawl')())
    except Exception as e:
        stat, stop = '', str(e)[:300]
    dump = L.eval(DUMP)
    db = ' '.join(f'{a}DB:' + u(dump(G[f'{a}DB'.encode()])) for a in [MAIN] + subs(tree))
    log = collections.Counter(u(x) for x in G.LOG.values())
    out = dict(log=dict(log), err=[u(x)[:300] for x in G.EVERR.values()], fail=fail, stat=stat, stop=stop, db=db)
    del L, G, load, dump
    gc.collect()  # 同一個行程還要跑下一份，先把 Lua 環境還掉
    return out


def _low():
    if sys.platform == 'win32':  # 遊戲可能開著，把優先權調低
        k = ctypes.windll.kernel32
        k.SetPriorityClass(ctypes.c_void_p(k.GetCurrentProcess()), 0x4000)


def workers():
    n = max(2, min(24, (os.cpu_count() or 4) * 3 // 4))
    if sys.platform == 'win32':  # 每個行程最多約用 0.7 GB，記憶體不夠就少開幾個
        class Mem(ctypes.Structure):
            _fields_ = [('len', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [(f'v{i}', ctypes.c_ulonglong) for i in range(7)]
        m = Mem(len=ctypes.sizeof(Mem))
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            n = max(1, min(n, int(m.v1 / 2**30)))
    return n


def crawl(pairs):
    """pairs：[(插件樹, 語系)]。回傳 {(插件樹, 語系): {(模式, 分批): 結果}}。"""
    jobs = [(t, l, m, p) for m, p in MODES for t, l in pairs]
    out = collections.defaultdict(dict)
    with ProcessPoolExecutor(min(len(jobs), workers()), initializer=_low) as ex:
        for (t, l, m, p), r in zip(jobs, ex.map(run, jobs)):
            out[t, l][m, p] = r
    return out


def _steady(log, exact):
    """去掉每次都會變的耗時與記憶體數字。main 依雜湊順序執行，次數會浮動，只比有沒有出現。"""
    out = collections.Counter()
    for k, n in log.items():
        out[re.sub(r'\d+(?:\.\d+)?', 'N', k) if re.search(r'\d\s*(?:ms|MB)', k) else k] += n if exact else 0
    return out


def diff(a, b):
    """同一語系在兩個插件樹上的差異，空清單表示完全相同。"""
    bad = []
    for k in a:
        x, y, name = a[k], b[k], k[0] + ('' if k[1] is None else str(k[1]))
        p, q = _steady(x['log'], k[0] != 'main'), _steady(y['log'], k[0] != 'main')
        if p != q:
            d = [s.split('\t', 2)[-1][:60] for s in list(p) + list(q) if p.get(s, -1) != q.get(s, -1)]
            bad.append(f'{name} 顯示不同 {len(set(d))} 段，例：{"、".join(list(dict.fromkeys(d))[:3])}')
        if x['db'] != y['db']:
            i = next((i for i, (s, t) in enumerate(zip(x['db'], y['db'])) if s != t), 0)
            bad.append(f'{name} 存檔不同：{x["db"][max(0, i - 30):i + 30]} → {y["db"][max(0, i - 30):i + 30]}')
        bad += [f'{name} 多了錯誤：{e}' for e in new_errors(x, y)]
    return bad


def new_errors(x, y):
    """y 有、x 沒有的錯誤（忽略行號）。"""
    n = lambda e: re.sub(r':\d+:', ':', e)
    had = {n(e) for e in x['err'] + x['fail'] + [x['stop']]}
    return list(dict.fromkeys(e for e in y['err'] + y['fail'] + [y['stop']] if e and n(e) not in had))
