# -*- coding: utf-8 -*-
"""找出繁中客戶端仍會看到的簡體文字。靜態比對，只當提醒：拿來比對名稱、沒有顯示的字串也會列進來。"""
import collections, os, re

KINDS = {'L': '翻譯表缺譯文', 'code': '寫死在程式裡', 'data': '資料檔沒有繁中'}
Item = collections.namedtuple('Item', 'addon kind text path line')
TOKEN = re.compile(r'--\[(=*)\[.*?\]\1\]|--[^\n]*|"((?:[^"\\]|\\.)*)"|\'((?:[^\'\\]|\\.)*)\'|\[(=*)\[(.*?)\]\4\]', re.S)
CJK = re.compile('[\u3400-\u9fff]')
SKIP = re.compile(r'/(?:zhTW|enUS|Libs|Locales)/|^DF_CNLocale/')  # 各語言自己的檔案與強制簡體的模組
LOCALE = 'DungeonsForever/Locales/zhTW.lua'
SAME = set('群秘峰床粽痴灶晒霉雇昵肴洒')  # 對照表當成簡體，但台灣也這樣寫的字
_cc = {}


def _table():
    """只有簡體才會用的字。「後」的簡體「后」在繁中也是正字（皇后），這類字單看一個字分不出來，不算。"""
    import opencc
    with open(os.path.join(os.path.dirname(opencc.__file__), 'dictionary', 'STCharacters.txt'), encoding='utf-8') as h:
        for l in h:
            k, _, v = l.strip().partition('\t')
            _cc[k] = bool(v) and k not in v.split() and k not in SAME


def simplified(s):
    """含有簡體字。"""
    if not _cc:
        _table()
    for c in CJK.findall(s):
        if c not in _cc:
            try:
                c.encode('cp950')
                _cc[c] = False
            except UnicodeEncodeError:
                _cc[c] = True
        if _cc[c]:
            return True
    return False


def literals(src):
    """(行號, 是不是查翻譯表, 字串)"""
    line, at = 1, 0
    for m in TOKEN.finditer(src):
        s = next((m[i] for i in (2, 3, 5) if m[i] is not None), None)
        if s is None or not CJK.search(s):
            continue
        line += src.count('\n', at, m.start())
        at = m.start()
        yield line, bool(re.search(r'(?:\bD?L\s*[\[(]|\b(?:TR|DL)\()\s*$', src[max(0, at - 12):at])), s


def table(zhtw):
    """翻譯表有譯文的原文。"""
    return {m[1] or m[2] for m in re.finditer(r'^L\[(?:"((?:[^"\\]|\\.)*)"|\'((?:[^\'\\]|\\.)*)\')\]\s*=', zhtw, re.M)}


def localized(path):
    """同一份資料的繁中檔。"""
    d, b = os.path.split(path)
    return f'{d}/zhTW/{b}'


def scan(names, read, known):
    """names：要看的檔案，read(path) 回傳文字，known：table() 的結果。同一插件裡相同的文字只列一次。"""
    have, out, seen = set(names), [], set()
    for f in sorted(have):
        if not f.endswith('.lua') or '/' not in f or SKIP.search(f) or localized(f) in have:
            continue
        addon, data = f.split('/')[0], re.search(r'/Data[/_]', f)
        for line, lookup, s in literals(read(f)):
            if s in known or (addon, s) in seen or not simplified(s):
                continue
            seen.add((addon, s))
            out.append(Item(addon, 'L' if lookup else 'data' if data else 'code', s, f, line))
    return out


def added(names, new, old, changed, known):
    """作者這次新增、還沒有繁中的文字。new／old(path) 讀新舊內容（沒有就回傳空字串），changed 是這次改過的檔案。

    有繁中檔的資料：作者同時改了繁中檔就當作有譯文，只改簡體那份才列出來。
    """
    have, out, seen = set(names), [], set()
    for f in sorted(changed & have):
        if not f.endswith('.lua') or '/' not in f or SKIP.search(f) or localized(f) in changed:
            continue
        addon, data = f.split('/')[0], re.search(r'/Data[/_]', f)
        was = {s for _, _, s in literals(old(f))}
        for line, lookup, s in literals(new(f)):
            if s in was or s in known or (addon, s) in seen or not simplified(s):
                continue
            seen.add((addon, s))
            out.append(Item(addon, 'L' if lookup else 'data' if data else 'code', s, f, line))
    return out


def summary(items):
    """每個插件各類別的數量，多的在前。"""
    c = collections.defaultdict(collections.Counter)
    for i in items:
        c[i.addon][i.kind] += 1
    return [f'{a} {sum(k.values())}（' + '、'.join(f'{KINDS[x]} {k[x]}' for x in KINDS if k[x]) + '）'
            for a, k in sorted(c.items(), key=lambda x: -sum(x[1].values()))]
