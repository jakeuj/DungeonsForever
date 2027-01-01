# -*- coding: utf-8 -*-
"""不用執行插件就能做的檢查：語法、載入清單、繁中文字、快捷鍵。每個函式回傳問題清單，空的表示通過。"""
import glob, os, re, struct

FONT = '615974.slug'  # 繁中介面字型 ARKai_T 在遊戲裡的檔案編號
ENTITY = re.compile(r'&(?:lt|gt|amp|quot|apos|nbsp|#\d+);')
MAIN = 'DungeonsForever'


def read(p):
    with open(p, 'rb') as h:
        return h.read().removeprefix(b'\xef\xbb\xbf')


def walk(tree, tops, *ext):
    for t in tops:
        for d, _, fs in os.walk(f'{tree}/{t}'):
            for f in sorted(fs):
                if f.lower().endswith(ext):
                    yield os.path.relpath(f'{d}/{f}', tree).replace('\\', '/')


def lua(tree, tops):
    """每個 .lua 都能用 Lua 5.1 編譯。"""
    import lupa.lua51 as lupa
    load = lupa.LuaRuntime(encoding=None).eval(b'function(s,n) local f,e=loadstring(s,n) return e end')
    bad = []
    for f in walk(tree, tops, '.lua'):
        e = load(read(f'{tree}/{f}'), b'@' + f.encode())
        if e:
            bad.append(e.decode('utf-8', 'replace'))
    return bad


def markers(tree, tops):
    """沒解完的衝突標記。"""
    return [f for f in walk(tree, tops, '.lua', '.toc', '.xml') if re.search(rb'(?m)^(?:<{7} |>{7} )', read(f'{tree}/{f}'))]


def toc(tree, tops):
    """.toc 和 .xml 指到的檔案都存在。"""
    bad = []

    def need(src, root, names):
        f = next((n for n in names if os.path.isfile(f'{tree}/{root}/{n}')), None)
        if not f:
            bad.append(f'{src} 指到不存在的 {names[0]}')
        elif f.lower().endswith('.xml'):
            x = re.sub(r'<!--.*?-->', '', read(f'{tree}/{root}/{f}').decode('utf-8', 'replace'), flags=re.S)
            base = os.path.dirname(f)
            for m in re.finditer(r'<(?:Script|Include)\s+file="([^"]+)"', x):
                g = m[1].replace('\\', '/')
                need(f'{root}/{f}', root, [f'{base}/{g}' if base else g, g])

    for t in walk(tree, tops, '.toc'):
        root = t.split('/')[0]
        for l in read(f'{tree}/{t}').decode('utf-8', 'replace').splitlines():
            l = re.sub(r'\s*\[.*$', '', l.strip())
            if l and not l.startswith('#'):
                need(t, root, [l.replace('\\', '/')])
    return bad


def glyphs(fonts):
    """介面字型畫得出來的碼位。U+2027 在 ARKai_T 對得到字形，但內容是空的，所以也要看外框。"""
    p = os.path.join(fonts, FONT)
    if not os.path.isfile(p):
        raise ValueError(f'遊戲的 Fonts 裡找不到 {FONT}')
    b = read(p)
    try:
        h = 80
        _, pages, idx, maps, count, off = struct.unpack_from('<6i', b, h + 4)
        ok = {0x20, 0x0A, 0x09, 0x3000, 0xA0}
        for page, i in enumerate(struct.unpack_from(f'<{pages}h', b, h + idx)):
            if i < 0:
                continue
            for c, g in enumerate(struct.unpack_from('<256I', b, h + maps + i * 1024)):
                if g and g < count:
                    x0, y0, x1, y1 = struct.unpack_from('<4f', b, h + off + g * 128)
                    if x1 > x0 and y1 > y0:
                        ok.add(page * 256 + c)
    except struct.error:
        ok = set()
    if len(ok) < 10000 or ord('的') not in ok:
        raise ValueError(f'{FONT} 的格式和預期不同')
    return ok


def strings(path, s):
    """繁中檔案裡會顯示的字串：(行號, 內容)。"""
    if os.path.basename(path) == 'zhTW.lua':
        for m in re.finditer(r'^L\[.*?\]\s*=\s*"((?:[^"\\]|\\.)*)"', s, re.M):
            yield s.count('\n', 0, m.start()) + 1, m[1]
        return
    s = re.sub(r'(?m)^\s*--.*$', lambda m: ' ' * len(m[0]), s)
    for m in re.finditer(r'"((?:[^"\\\n]|\\.)*)"|\'((?:[^\'\\\n]|\\.)*)\'|\[\[(.*?)\]\]', s, re.S):
        yield s.count('\n', 0, m.start()) + 1, m[1] or m[2] or m[3] or ''


def defects(text, ok):
    """一段文字的顯示問題。"""
    out = []
    if '\u2027' in text:
        out.append('U+2027「‧」')
    if ENTITY.search(text):
        out.append('HTML 符號')
    miss = sorted({c for c in text if ord(c) >= 0x80 and ord(c) not in ok and c != '\u2027'})
    if miss:
        out.append('字型缺「' + ''.join(miss) + '」')
    return out


def text(tree, ok):
    """主插件的繁中譯文和資料沒有方框字、U+2027 和沒還原的 HTML 符號。"""
    files = [f'{tree}/{MAIN}/Locales/zhTW.lua'] + sorted(glob.glob(f'{tree}/{MAIN}/Core/Data/zhTW/*.lua'))
    bad, n = [], 0
    for p in files:
        for line, t in strings(p, read(p).decode('utf-8')):
            n += 1
            d = defects(t, ok)
            if d:
                bad.append(f'{os.path.basename(p)}:{line} {"、".join(d)}：{t[:40]}')
    return bad if n > 1000 else [f'只讀到 {n} 段繁中文字，檔案位置可能改了']


def bindings(tree, tops):
    """Bindings.xml 和程式對不上的地方。這個檔案只在作者的發佈包，更新時可能跟不上。"""
    code = '\n'.join(read(f'{tree}/{f}').decode('utf-8', 'replace') for f in walk(tree, tops, '.lua'))
    code = re.sub(r'--[^\n]*', '', code)
    made = set(re.findall(r'\bBINDING_NAME_(\w+)"?\]?\s*=', code))
    bad, have = [], set()
    for t in tops:
        p = f'{tree}/{t}/Bindings.xml'
        if not os.path.isfile(p):
            continue
        x = re.sub(r'<!--.*?-->', '', read(p).decode('utf-8', 'replace'), flags=re.S)
        for m in re.finditer(r'<Binding\b([^>]*?)(?:/>|>(.*?)</Binding>)', x, re.S):
            name = (re.search(r'\bname="([^"]+)"', m[1]) or [0, '?'])[1]
            have.add(name)
            if name not in made:
                bad.append(f'快捷鍵 {name} 在程式裡沒有名稱（BINDING_NAME_{name}）')
            for head in re.findall(r'\b(?:category|header)="(BINDING_HEADER_\w+|[^"]+)"', m[1]):
                key = head if head.startswith('BINDING_HEADER_') else f'BINDING_HEADER_{head}'
                if not re.search(rf'\b{re.escape(key)}"?\]?\s*=', code):
                    bad.append(f'快捷鍵分類 {head} 在程式裡沒有名稱')
            for fn in set(re.findall(r'\b([A-Z][A-Z0-9_]{5,})\s*\(', m[2] or '')):
                if not re.search(rf'\b{fn}"?\]?\s*=|function\s+{fn}\b', code):
                    bad.append(f'快捷鍵 {name} 呼叫的 {fn} 在程式裡找不到')
    bad += [f'程式有快捷鍵 {n}，但 Bindings.xml 沒有' for n in sorted(made - have)]
    return bad
