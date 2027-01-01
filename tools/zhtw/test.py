# -*- coding: utf-8 -*-
"""在暫存資料夾裡測 update.ps1：假的作者 repo、假的 fork、一份遊戲插件的副本。真正的遊戲只讀不寫。

用法：python test.py <暫存資料夾> [情境…]。不指定就跑全部；名稱以 real 開頭的會跑完整的模擬比對，各約一分鐘。
"""
import concurrent.futures, hashlib, json, os, re, shutil, stat, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import game

ID = ['-c', 'user.name=jakeuj', '-c', 'user.email=834156+jakeuj@users.noreply.github.com', '-c', 'core.autocrlf=false']
STUB = '''import sys
sys.path.insert(0, __file__ + "/..")
MODES = [("main", None)]
def toc_files(root, toc, loc):
    import re
    for l in open(f"{root}/{toc}.toc", encoding="utf-8-sig"):
        m = re.match(r"([^#\\s]\\S*\\.lua)", l.strip())
        if m: yield m[1].replace("\\\\", "/")
def crawl(pairs): return {p: {("main", None): dict(log={}, err=[], fail=[], stat="", stop="", db="")} for p in pairs}
def diff(a, b): return []
def new_errors(a, b): return []
'''


def git(cwd, *a, ok=True):
    r = subprocess.run(['git', *ID, *a], cwd=cwd, capture_output=True)
    if ok and r.returncode:
        raise RuntimeError(f'git {a}: {r.stderr.decode("utf-8", "replace")}')
    return r.stdout.decode('utf-8', 'replace').strip()


def rmtree(p):
    def again(f, x, e):
        os.chmod(x, stat.S_IWRITE)
        f(x)
    if os.path.isdir(p):
        shutil.rmtree(p, onexc=again)


class Box:
    """一個情境用的沙盒。"""

    def __init__(self, root, name, real=False):
        self.dir = d = Path(root) / name
        rmtree(d)
        d.mkdir(parents=True)
        src = git(HERE, 'rev-parse', '--show-toplevel')
        mine = git(src, 'log', '--format=%H %ae', '-50').splitlines()
        tip = next(x.split()[0] for x in mine if not git(src, 'show', '--format=', '--name-only', x.split()[0]).startswith('tools/'))
        self.base = next(x.split()[0] for x in mine if not x.endswith('834156+jakeuj@users.noreply.github.com'))
        self.up, self.fork, self.repo = d / 'up', d / 'fork.git', d / 'repo'
        for p, a in ((self.up, ()), (self.fork, ('--bare',))):
            git(d, 'clone', '--quiet', '--shared', '--no-checkout', *a, src, str(p))
            for b in git(p, 'for-each-ref', '--format=%(refname)').splitlines():
                git(p, 'update-ref', '--no-deref', '-d', b)
            git(p, 'symbolic-ref', 'HEAD', 'refs/heads/master')
            git(p, 'update-ref', 'refs/heads/master', self.base)
        git(self.up, 'config', 'receive.denyCurrentBranch', 'refuse')
        git(self.fork, 'update-ref', 'refs/heads/zhtw-localization', tip)
        git(self.up, 'reset', '--quiet', '--hard')
        git(d, 'clone', '--quiet', str(self.up), str(self.repo))
        git(self.repo, 'config', 'core.autocrlf', 'true')
        git(self.repo, 'remote', 'add', 'fork', str(self.fork))
        git(self.repo, 'fetch', '--quiet', 'fork')
        git(self.repo, 'switch', '--quiet', '--no-track', '-c', 'zhtw', tip)
        shutil.copytree(HERE, self.repo / 'tools/zhtw', ignore=shutil.ignore_patterns('__pycache__'), dirs_exist_ok=True)
        if not real:
            (self.repo / 'tools/zhtw/sim/sim.py').write_text(STUB, encoding='utf-8')
        self.commit(self.repo, 'tools')
        git(self.repo, 'push', '--quiet', 'fork', 'zhtw')
        # 遊戲副本：目前的插件、一個不相干的插件、角色設定
        live = game.detect()[0]
        self.addons = d / 'game/_forever_/Interface/AddOns'
        for t in os.listdir(live):
            if game.GROUP.match(t):
                shutil.copytree(live / t, self.addons / t)
        fonts = d / 'game/_forever_/Fonts'
        fonts.mkdir()
        shutil.copy2(live.parent.parent / 'Fonts/615974.slug', fonts)
        for f in ('Interface/AddOns/OtherAddon/OtherAddon.toc', 'Interface/AddOns/DF_Other/DF_Other.toc', 'WTF/Account/A/SavedVariables/DungeonsForever.lua'):
            p = d / 'game/_forever_' / f
            p.parent.mkdir(parents=True)
            p.write_text('keep me', encoding='utf-8')
        self.home = d / 'home'
        self.home.mkdir()
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(self.home / 'venv'), str(Path(root).resolve() / 'venv')], capture_output=True, check=True)
        self.out = ''

    def commit(self, where, msg, who=()):
        git(where, 'add', '-A')
        git(where, *who, 'commit', '--quiet', '-m', msg)
        return git(where, 'rev-parse', 'HEAD')

    def release(self, ver, edit, toc=True):
        """作者出新版。"""
        p = self.up / 'DungeonsForever/DungeonsForever.toc'
        if toc:
            p.write_bytes(re.sub(rb'(?m)^## Version: \S+', b'## Version: ' + ver.encode(), p.read_bytes()))
        edit(self.up)
        return self.commit(self.up, f'release: {ver}（測試用的新版）', ('-c', 'user.name=author', '-c', 'user.email=author@example.com'))

    def run(self, *a, **env):
        r = subprocess.run(['pwsh', '-NoProfile', '-File', str(self.repo / 'tools/zhtw/update.ps1'), *a], capture_output=True,
                           env={**os.environ, 'DF_ZHTW_HOME': str(self.home), 'DF_ZHTW_ADDONS': str(self.addons), **env})
        self.out = r.stdout.decode('utf-8', 'replace') + r.stderr.decode('utf-8', 'replace')
        with open(self.dir / 'log.txt', 'a', encoding='utf-8') as h:
            h.write(f'$ update.ps1 {" ".join(a)}  → {r.returncode}\n{self.out}\n')
        return r.returncode

    def files(self, other=False):
        out = {}
        for d, _, fs in os.walk(self.dir / 'game'):
            for f in fs:
                p = Path(d) / f
                k = p.relative_to(self.addons).as_posix() if p.is_relative_to(self.addons) else '../' + p.relative_to(self.dir).as_posix()
                ours = game.GROUP.match(k.split('/')[0]) and not k.startswith('DF_Other/')
                if bool(ours) != other:
                    out[k] = hashlib.sha256(p.read_bytes()).hexdigest()
        return out

    def refs(self):
        return {n: git(p, 'for-each-ref', '--format=%(refname) %(objectname)') for n, p in (('up', self.up), ('fork', self.fork))}

    def snap(self):
        # 抓更新會移動 origin 的紀錄，refs/zhtw 是工具自己的紀錄，都不算使用者的分支
        r = [x for x in git(self.repo, 'for-each-ref', '--format=%(refname) %(objectname)').splitlines()
             if not re.match('refs/(?:remotes/origin|zhtw)/', x)]
        return dict(files=self.files(), other=self.files(True), repo=r, head=git(self.repo, 'symbolic-ref', '-q', 'HEAD', ok=False),
                    status=git(self.repo, '-c', 'core.autocrlf=true', 'status', '--porcelain'), trees=git(self.repo, 'worktree', 'list'), **self.refs())

    def tip(self, where='repo', ref='zhtw'):
        return git({'repo': self.repo, 'fork': self.fork, 'up': self.up}[where], 'rev-parse', ref)

    def matches(self, commit):
        """遊戲裡的內容和提交一致（忽略換行），只多出 Bindings.xml。"""
        want = {}
        for x in git(self.repo, 'ls-tree', '-r', commit).splitlines():
            meta, f = x.split('\t')
            if game.GROUP.match(f.split('/')[0]):
                want[f] = meta.split()[2]
        have = {f: self.addons / f for f in self.files()}
        assert set(have) - set(want) == {'DungeonsForever/Bindings.xml'}, sorted(set(have) ^ set(want))[:5]
        assert set(want) <= set(have), sorted(set(want) - set(have))[:5]
        for f, sha in want.items():
            b = game.plain(have[f].read_bytes())
            got = hashlib.sha1(b'blob %d\0' % len(b) + b).hexdigest()
            assert got == sha, f
        return True

    def says(self, *words):
        for w in words:
            assert w in self.out, f'輸出沒有「{w}」'


def sub(f, a, b, n=1):
    def go(root):
        p = root / f
        s = p.read_text(encoding='utf-8')
        assert a in s, (f, a)
        p.write_text(s.replace(a, b, n), encoding='utf-8', newline='\n')
    return go


def both(*fs):
    return lambda root: [f(root) for f in fs]


def new_version(root):
    """一般的新版：加檔、刪檔、改名、加入沒有翻譯的文字。"""
    d = root / 'DungeonsForever'
    toc = d / 'DungeonsForever.toc'
    (d / 'Core/NewPage.lua').write_text('local _, ns = ...\nlocal L = ns.L\nns.NewPage = { L["全新页面标题测试"], "写死的全新简体测试" }\n', encoding='utf-8', newline='\n')
    (d / 'Core/Data/Data_GravePos.lua').rename(d / 'Core/Data/Data_GraveSpot.lua')
    s = toc.read_text(encoding='utf-8')
    assert 'Data_GravePos.lua' in s
    toc.write_text(s.replace('Data_GravePos.lua', 'Data_GraveSpot.lua').rstrip('\n') + '\nCore\\NewPage.lua\n', encoding='utf-8', newline='\n')


CONFLICT = 'DungeonsForever/Core/ZoneHint.lua'


def conflict_edit(box):
    """改掉繁中修補也改過的同一行。"""
    f = CONFLICT
    old, new = (git(box.repo, 'show', f'{c}:{f}').splitlines() for c in (box.base, 'zhtw'))
    line = next(l for l in old if l.strip() and old.count(l) == 1 and l not in new)
    return f, line


def plain_line(b, f):
    """離繁中修補夠遠、改了不會衝突的一行譯文。"""
    old, new = (git(b.repo, 'show', f'{c}:{f}').splitlines() for c in (b.base, 'zhtw'))
    for i in range(20, len(old) - 20):
        if old[i].startswith('L["') and old.count(old[i]) == 1 and '\n'.join(old[i - 15:i + 16]) in '\n'.join(new):
            return old[i]


# ---------------------------------------------------------------- 情境

def noupdate(b):
    """沒有更新"""
    a = b.snap()
    assert b.run() == 0
    b.says('已經是最新')
    assert b.snap() == a and not (b.home / 'backups').exists()


def check(b):
    """只檢查：有新版也不改任何東西"""
    b.release('9.9.9', new_version)
    a = b.snap()
    assert b.run('-Check') == 0
    b.says('9.9.9', 'release: 9.9.9', '沒有衝突', '作者這次新增 2 段', '全新页面标题测试', '写死的全新简体测试', '都沒有變')
    assert b.snap() == a and not (b.home / 'backups').exists() and not (b.home / 'work').exists()


def _update(b):
    new = b.release('9.9.9', new_version)
    before, a, t0 = b.files(), b.snap(), b.tip()
    assert b.run() == 0
    t = b.tip()
    assert git(b.repo, 'merge-base', '--is-ancestor', new, t) == '' and b.matches(t)
    b.says('9.9.9', '沒有衝突', '已安裝', 'Bindings.xml', '作者這次新增 2 段', '/reload 就好')
    s = b.snap()
    for k, want in (('status', ''), ('head', 'refs/heads/zhtw'), ('other', a['other']), ('up', a['up']), ('trees', a['trees'].replace(t0[:7], t[:7]))):
        assert s[k] == want, (k, s[k], want)
    assert b.tip('fork') == t and b.tip('fork', 'zhtw-localization') == git(b.repo, 'rev-parse', 'fork/zhtw-localization')
    assert not (b.addons / 'DungeonsForever/Core/Data/Data_GravePos.lua').exists()
    assert (b.addons / 'DungeonsForever/Bindings.xml').exists()
    mails = set(git(b.repo, 'log', '--format=%ae %ce', f'{new}..{t}').split())
    assert mails == {'834156+jakeuj@users.noreply.github.com'}, mails
    assert len(git(b.repo, 'worktree', 'list').splitlines()) == 1
    return before


def update(b):
    """正常更新，再還原、換回來"""
    before = _update(b)
    after = b.files()
    assert b.run('-Restore') == 0 and b.files() == before
    b.says('核對一致', '-Reinstall')
    assert b.run('-Restore') == 0 and b.files() == after
    assert b.run('-Reinstall') == 0
    b.says('沒有寫入')


def real_update(b):
    """正常更新，跑完整的模擬比對"""
    _update(b)
    b.says('簡中不受影響', '英文不受影響', '繁中開遍各頁')


def conflict(b):
    """rebase 衝突：什麼都不變；-Resolve 解完後繼續，解過的自動套用"""
    f, line = conflict_edit(b)
    b.release('9.9.8', sub(f, line, line + ' -- 作者改了這行'))
    a = b.snap()
    assert b.run() == 2
    b.says('衝突', f, '維持原樣')
    assert b.snap() == a and not (b.home / 'backups').exists()
    assert b.run('-Check') == 2 and b.snap() == a
    assert b.run('-Resolve') == 2
    s = b.snap()
    assert {k: s[k] for k in s if k not in ('trees', 'repo')} == {k: a[k] for k in a if k not in ('trees', 'repo')} and b.tip() == git(b.fork, 'rev-parse', 'zhtw')
    assert b.run() == 1
    b.says('還沒處理完', '-Abort')
    w = b.home / 'work' / f
    assert b.run('-Resolve') == 2  # 還沒解，照樣停在原處
    x = w.read_text(encoding='utf-8')
    w.write_text(re.sub(r'(?ms)^<{7} [^\n]*\n.*?^={7}\n(.*?)^>{7} [^\n]*\n', r'\1', x), encoding='utf-8', newline='\n')
    while b.run('-Resolve') == 2:
        for g in git(b.home / 'work', 'diff', '--name-only', '--diff-filter=U').splitlines():
            p = b.home / 'work' / g
            p.write_text(re.sub(r'(?ms)^<{7} [^\n]*\n.*?^={7}\n(.*?)^>{7} [^\n]*\n', r'\1', p.read_text(encoding='utf-8')), encoding='utf-8', newline='\n')
    b.says('zhtw 已更新到', '已安裝')
    t = b.tip()
    assert b.matches(t) and b.tip('fork') == t and not (b.home / 'work').exists()
    # 同樣的衝突再來一次：分支退回更新前，這次應該自動解掉
    git(b.repo, 'reset', '--quiet', '--hard', git(b.repo, 'rev-parse', 'zhtw@{1}'))
    assert b.run() == 0, '解過的衝突沒有自動套用'
    assert git(b.repo, 'rev-parse', 'zhtw^{tree}') == git(b.repo, 'rev-parse', f'{t}^{{tree}}')


def abort(b):
    """-Abort 放棄處理到一半的衝突"""
    f, line = conflict_edit(b)
    b.release('9.9.8', sub(f, line, line + ' -- 作者改了這行'))
    a = b.snap()
    assert b.run('-Resolve') == 2 and (b.home / 'work').exists()
    assert b.run('-Reinstall') == 0  # 衝突沒解完也能重裝目前的分支
    rmtree(b.home / 'work')  # 工作樹被手動刪掉也能重新開始
    assert b.run('-Abort') == 0 and not (b.home / 'work').exists()
    assert b.run('-Resolve') == 2 and b.run('-Abort') == 0
    s = b.snap()
    assert s['trees'] == a['trees'] and s['fork'] == a['fork'] and b.tip() == b.tip('fork')


def badcheck(b):
    """檢查失敗：語法錯誤、缺檔、方框字都擋下，什麼都不變；-Resolve 補修正後繼續"""
    zh = 'DungeonsForever/Locales/zhTW.lua'
    line = plain_line(b, zh)
    bad = line, re.sub(r'= "', '= "‧&lt;‹', line)
    b.release('9.9.7', both(sub('DungeonsForeverSpell/Core/SpellStore.lua', 'local', 'local local', 1),
                            sub('DungeonsForever/DungeonsForever.toc', 'Core\\Core.lua', 'Core\\Core.lua\nCore\\Missing.lua'),
                            sub(zh, *bad)))
    a = b.snap()
    assert b.run() == 3
    b.says('SpellStore.lua', 'Missing.lua', 'U+2027', 'HTML', '字型缺「‹」', '維持原樣')
    assert b.snap() == a and not (b.home / 'backups').exists() and not (b.home / 'work').exists()
    assert b.run('-Resolve') == 3
    w = b.home / 'work'
    sub('DungeonsForeverSpell/Core/SpellStore.lua', 'local local', 'local')(w)
    sub('DungeonsForever/DungeonsForever.toc', 'Core\\Missing.lua\n', '')(w)
    sub(zh, *bad[::-1])(w)
    assert b.run('-Resolve') == 0 and b.matches(b.tip())
    assert git(b.repo, 'log', '-1', '--format=%ae %ce').split() == ['834156+jakeuj@users.noreply.github.com'] * 2


def real_zhcn(b):
    """檢查失敗：修補改到簡中顯示（完整模擬比對）"""
    sub('DungeonsForever/Locales/zhCN.lua', 'return s\nend\nns.L', 'return s\nend\nns.L')  # 位置不對時早點發現
    p = b.repo / 'DungeonsForever/Core/MainFrame.lua'
    p.write_text(p.read_text(encoding='utf-8').replace('BINDING_HEADER_DUNGEONSFOREVER = L["无限副本手册"]', 'BINDING_HEADER_DUNGEONSFOREVER = L["无限副本手册"]\nDungeonsForeverDB = DungeonsForeverDB or {}\nlocal _old = ns.L\nns.TR = function(s) return s .. "改" end'),
                 encoding='utf-8', newline='\n')
    b.commit(b.repo, 'break zhCN')
    b.release('9.9.6', lambda r: None)
    a = b.snap()
    assert b.run() == 3
    b.says('簡中不受影響：', '顯示不同', '維持原樣')
    assert b.snap() == a


def dirty(b):
    """工作目錄不乾淨、做到一半的 rebase、不在 zhtw、找不到遊戲"""
    b.release('9.9.9', new_version)
    x = b.repo / 'note.txt'
    x.write_text('x')
    a = b.snap()
    assert b.run() == 1 and b.snap() == a
    b.says('還沒提交', 'note.txt')
    x.unlink()
    p = b.repo / 'DungeonsForever/DungeonsForever.toc'
    p.write_bytes(p.read_bytes() + b'# x\n')
    assert b.run('-Check') == 1 and b.run('-Reinstall') == 1
    b.says('還沒提交')
    git(b.repo, 'checkout', '--', '.')
    assert b.run('-AddOns', str(b.dir / 'nowhere')) == 1
    b.says('找不到遊戲')
    git(b.repo, 'switch', '--quiet', 'master')
    (b.home / 'x').mkdir()
    subprocess.run(['git', *ID, 'checkout', '--quiet', 'zhtw', '--', 'tools'], cwd=b.repo, check=True)
    git(b.repo, 'reset', '--quiet')
    assert b.run() == 1
    b.says('不是 zhtw')
    rmtree(b.repo / 'tools')
    git(b.repo, 'switch', '--quiet', 'zhtw')
    git(b.repo, 'rebase', '--quiet', '--exec', 'false', 'HEAD~1', ok=False)
    a = b.snap()
    assert b.run() == 1 and b.snap() == a
    b.says('進行到一半的 rebase')


def curseforge(b):
    """插件被 CurseForge 蓋掉：更新會提醒，-Reinstall 裝回繁中"""
    want = b.files()
    git(b.repo, 'worktree', 'add', '--quiet', '--detach', str(b.dir / 'cf'), b.base)
    for t in os.listdir(b.dir / 'cf'):
        if game.GROUP.match(t):
            keep = (b.addons / t / 'Bindings.xml').read_bytes() if (b.addons / t / 'Bindings.xml').exists() else None
            rmtree(b.addons / t)
            shutil.copytree(b.dir / 'cf' / t, b.addons / t)
            if keep:
                (b.addons / t / 'Bindings.xml').write_bytes(keep)
    git(b.repo, 'worktree', 'remove', '--force', str(b.dir / 'cf'))
    cf = b.files()
    assert cf != want and b.run() == 0 and b.files() == cf
    b.says('已經是最新', 'CurseForge', '-Reinstall')
    a = b.snap()
    assert b.run('-Reinstall') == 0 and b.matches(b.tip())
    s = b.snap()
    assert s['other'] == a['other'] and s['repo'] == a['repo'] and s['fork'] == a['fork']
    # CurseForge 裝的版本比較新也能換回來，但要提醒
    p = b.addons / 'DungeonsForever/DungeonsForever.toc'
    p.write_bytes(re.sub(rb'(?m)^## Version: \S+', b'## Version: 99.0.0', p.read_bytes()))
    assert b.run('-Reinstall') == 0 and b.matches(b.tip())
    b.says('比較新')


def halfway(b):
    """安裝到一半失敗：自動回復；被強制中斷：下次先復原"""
    b.release('9.9.9', new_version)
    before, a = b.files(), b.snap()
    # 另一個程式佔用其中一個要更新的檔案（.toc 最後才寫，所以這時其他檔案都已經換掉）
    f = b.addons / 'DungeonsForever/DungeonsForever.toc'
    hold = subprocess.Popen(['pwsh', '-NoProfile', '-Command', f"$h=[IO.File]::Open('{f}','Open','Read','Read'); 'ready'; [Console]::In.ReadLine() | Out-Null; $h.Dispose()"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    hold.stdout.readline()
    try:
        assert b.run() == 1
    finally:
        hold.communicate(b'\n')
    b.says('自動放回', '遊戲維持', '-Reinstall', '已推到')
    assert b.files() == before and b.files(True) == a['other'] and not (b.home / 'pending.json').exists()
    assert b.run('-Reinstall') == 0 and b.matches(b.tip())
    # 模擬寫到一半當機：留下紀錄、半套檔案和暫存檔
    good, backup = b.files(), game.Store(b.home, b.addons).all()[0][0]
    (b.home / 'pending.json').write_text(json.dumps({'backup': str(backup), 'folders': ['DungeonsForever', 'DungeonsForeverNew']}), encoding='utf-8')
    f.write_bytes(b'half')
    (b.addons / 'DungeonsForeverNew').mkdir()
    (b.addons / 'DungeonsForeverNew/x.lua.zhtw-tmp').write_bytes(b'half')
    half = b.files()
    assert b.run('-Check') == 1 and b.files() == half
    b.says('上次安裝中斷')
    assert b.run('-Reinstall') == 0
    b.says('先用備份復原')
    assert b.matches(b.tip()) and not (b.home / 'pending.json').exists() and set(b.files()) == set(good)


def backups(b):
    """備份只留 5 份，不是這個工具建立的不動；指定名稱還原；壞掉的備份不用"""
    other = b.home / 'backups/my-own-backup'
    other.mkdir(parents=True)
    (other / 'x.txt').write_text('keep')
    f = b.addons / 'DungeonsForeverSpell/Core/SpellStore.lua'
    first = None
    for i in range(7):
        f.write_bytes(b'-- cf %d\n' % i)
        mark = b.files()
        assert b.run('-Reinstall') == 0 and b.matches(b.tip())
        if i == 4:
            first = (game.Store(b.home, b.addons).all()[0][0].name, mark)
        time.sleep(1.1)
    have = game.Store(b.home, b.addons).all()
    assert len(have) == 5 and (other / 'x.txt').read_text() == 'keep'
    assert b.run('-Restore', first[0]) == 0 and b.files() == first[1]
    assert b.run('-Restore', 'nope') == 1
    b.says('沒有叫 nope')
    assert len(game.Store(b.home, b.addons).all()) == 5
    d, m = game.Store(b.home, b.addons).all()[0]
    (d / 'AddOns/DungeonsForeverSpell/Core/SpellStore.lua').write_bytes(b'broken')
    a = b.files()
    assert b.run('-Restore', d.name) == 1 and b.files() == a
    b.says('備份的內容和紀錄不符')


def pushing(b):
    """推送失敗不影響安裝；別處的提交、真實信箱、指到作者 repo 都不推"""
    git(b.repo, 'remote', 'set-url', 'fork', str(b.dir / 'gone.git'))
    b.release('9.9.9', new_version)
    old = b.tip('fork')
    assert b.run() == 0 and b.matches(b.tip()) and b.tip('fork') == old
    b.says('推送失敗', '已安裝')
    git(b.repo, 'remote', 'set-url', 'fork', str(b.fork))
    assert b.run() == 0 and b.tip('fork') == b.tip()  # 沒有更新也會補推
    b.says('已推到')
    alien = git(b.up, 'commit-tree', '-m', 'from elsewhere', b.base + '^{tree}')
    git(b.up, 'push', '--quiet', '--force', str(b.fork), f'{alien}:refs/heads/zhtw')
    b.release('9.9.10', lambda r: None)
    assert b.run() == 0 and b.tip('fork') == alien and b.matches(b.tip())
    b.says('這台電腦沒有的提交')
    git(b.fork, 'update-ref', '-d', 'refs/heads/zhtw')
    git(b.repo, '-c', 'user.email=someone@example.com', 'commit', '--quiet', '--allow-empty', '-m', 'x')
    assert b.run('-Reinstall') == 0 and git(b.fork, 'for-each-ref', 'refs/heads/zhtw') == ''
    b.says('真實信箱')
    mine = git(b.repo, 'log', '--format=%s', 'origin/master..zhtw')
    b.release('9.9.11', lambda r: None)
    assert b.run() == 0 and git(b.fork, 'for-each-ref', 'refs/heads/zhtw') == ''
    b.says('真實信箱')
    assert git(b.repo, 'log', '--format=%s', 'origin/master..zhtw') == mine and 'x' in mine.split()  # 自己的提交一筆都沒少
    git(b.repo, 'reset', '--quiet', '--hard', 'HEAD~1')
    up = b.refs()['up']
    git(b.repo, 'remote', 'set-url', 'fork', str(b.up))
    assert b.run('-Reinstall') == 0 and b.refs()['up'] == up
    b.says('指到作者的 repo')


def rewritten(b):
    """作者改寫歷史（強制推送）：只接自己的提交，不把作者的舊提交帶過來"""
    assert b.run() == 0
    mine = git(b.repo, 'log', '--format=%s', 'origin/master..zhtw')
    git(b.up, '-c', 'user.name=author', '-c', 'user.email=author@example.com', 'commit', '--quiet', '--amend', '-m', 'rewritten')
    b.release('9.9.9', new_version)
    assert b.run() == 0 and b.matches(b.tip())
    assert git(b.repo, 'log', '--format=%s', 'origin/master..zhtw') == mine


def merged(b):
    """作者合併了 PR：已經收進去的提交自動略過，只剩工具的提交"""
    git(b.up, 'fetch', '--quiet', str(b.repo), 'zhtw')
    git(b.up, '-c', 'user.name=author', '-c', 'user.email=author@example.com', 'merge', '--quiet', '--no-ff', '-m', 'merge PR', 'FETCH_HEAD~1')
    b.release('9.9.9', new_version)
    assert b.run() == 0 and b.matches(b.tip())
    assert git(b.repo, 'log', '--first-parent', '--format=%s', 'origin/master..zhtw') == 'tools'


def squashed(b):
    """作者把 PR 壓成一筆收進去：會衝突，每次都採用作者的內容就能接完"""
    git(b.up, 'fetch', '--quiet', str(b.repo), 'zhtw')
    git(b.up, '-c', 'user.name=author', '-c', 'user.email=author@example.com', 'merge', '--quiet', '--squash', 'FETCH_HEAD~1')
    b.release('9.9.9', new_version)
    assert b.run('-Resolve') == 2
    for _ in range(20):
        files = git(b.home / 'work', 'diff', '--name-only', '--diff-filter=U').splitlines()
        git(b.home / 'work', 'checkout', '--ours', '--', *files)
        code = b.run('-Resolve')
        if code != 2:
            break
    assert code == 0 and b.matches(b.tip())
    assert git(b.repo, 'log', '--format=%s', 'origin/master..zhtw') == 'tools'


def folders(b):
    """作者移除、改名插件資料夾：舊的拿掉並提醒重開；同開頭的別人插件不動；連結資料夾拒絕"""
    def edit(r):
        (r / 'DungeonsForeverSpell').rename(r / 'DungeonsForeverMagic')
        (r / 'DungeonsForeverMagic/DungeonsForeverSpell.toc').rename(r / 'DungeonsForeverMagic/DungeonsForeverMagic.toc')
    b.release('9.9.9', edit)
    (b.addons / 'DungeonsForeverSpell/mine.txt').write_text('不在 repo 歷史裡的檔案')
    other = b.files(True)
    assert b.run() == 0
    b.says('要重開遊戲', 'DungeonsForeverSpell.toc', 'mine.txt')
    assert (b.addons / 'DungeonsForeverMagic/DungeonsForeverMagic.toc').exists() and b.files(True) == other
    assert sorted(os.listdir(b.addons / 'DungeonsForeverSpell')) == ['mine.txt']
    (b.addons / 'DungeonsForeverFaction').rename(b.dir / 'real')
    subprocess.run(['cmd', '/c', 'mklink', '/J', str(b.addons / 'DungeonsForeverFaction'), str(b.dir / 'real')], capture_output=True, check=True)
    assert b.run('-Reinstall') == 1
    b.says('目錄連結')


ALL = [noupdate, check, update, conflict, abort, badcheck, dirty, curseforge, halfway, backups, pushing, folders, rewritten, merged, squashed, real_update, real_zhcn]


def one(root, name):
    f = next(x for x in ALL if x.__name__ == name)
    t = time.time()
    b = None
    try:
        b = Box(root, name, name.startswith('real'))
        f(b)
        rmtree(b.dir)
        return name, f.__doc__, None, time.time() - t
    except Exception as e:
        import traceback
        return name, f.__doc__, traceback.format_exc(limit=-2) + (b.out[-3000:] if b else ''), time.time() - t


if __name__ == '__main__':
    root, pick = sys.argv[1], sys.argv[2:] or [f.__name__ for f in ALL]
    os.makedirs(root, exist_ok=True)
    # 各情境共用一份測試自己的 Python 環境，不碰正式使用的那份。在這裡執行只會建好環境，接著因為不在 zhtw 或沒事可做而結束
    subprocess.run(['pwsh', '-NoProfile', '-File', str(HERE / 'update.ps1'), '-Abort'], capture_output=True,
                   env={**os.environ, 'DF_ZHTW_HOME': str(Path(root).resolve())})
    bad = 0
    with concurrent.futures.ThreadPoolExecutor(6) as ex:
        for name, doc, err, sec in ex.map(lambda n: one(root, n), pick):
            bad += bool(err)
            print(f'{"✗" if err else "✓"} {name}：{doc}（{sec:.0f} 秒）', flush=True)
            if err:
                print(err, flush=True)
    print(f'{len(pick) - bad}/{len(pick)} 通過')
    sys.exit(bool(bad))
