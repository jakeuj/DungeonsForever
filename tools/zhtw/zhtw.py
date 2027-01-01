# -*- coding: utf-8 -*-
"""無限副本手冊繁中分支（zhtw）的更新工具，由 update.ps1 呼叫。用法與原理見 README.md。"""
import argparse, collections, hashlib, io, json, msvcrt, os, re, shutil, subprocess, sys, tarfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / 'sim')]
import checks, game, sim, words
from game import Stop

BRANCH = 'zhtw'
ORIGIN, UPSTREAM = 'origin', 'refs/heads/master'  # 作者的 repo，只讀
FORK = 'fork'  # 自己的 fork，只推 zhtw
BASE = 'refs/zhtw/base'  # 只在本機：上次接在作者的哪一筆後面
AUTHOR, MAIL = 'jakeuj', '834156+jakeuj@users.noreply.github.com'  # 公開分支上的提交身分
HOME = Path(os.environ.get('DF_ZHTW_HOME') or Path(os.environ['LOCALAPPDATA']) / 'DungeonsForever-zhtw')
WORK = HOME / 'work'  # rebase 用的暫時工作樹
RESOLVE = HOME / 'resolve.json'  # 有這個檔案表示 WORK 留著等人處理
WORDS = HOME / 'untranslated.txt'
VISIBLE = HOME / 'visible.txt'
MAIN = 'DungeonsForever'
CMD = str(HERE / 'update.ps1')
ENV = {**os.environ, 'GIT_COMMITTER_NAME': AUTHOR, 'GIT_COMMITTER_EMAIL': MAIL, 'GIT_EDITOR': 'true', 'LC_ALL': 'C',
       'GIT_TERMINAL_PROMPT': '0'}
RERERE = ['-c', 'rerere.enabled=true', '-c', 'rerere.autoUpdate=true']


def say(*a):
    print(*a, flush=True)


# ---------------------------------------------------------------- git

def run(*a, cwd=None, timeout=None):
    return subprocess.run(['git', *a], cwd=cwd or REPO, env=ENV, capture_output=True, timeout=timeout)


def git(*a, cwd=None, timeout=None):
    r = run(*a, cwd=cwd, timeout=timeout)
    if r.returncode:
        raise Stop(f'git {" ".join(a[:3])} 失敗：\n{(r.stderr or r.stdout).decode("utf-8", "replace").strip()}')
    return r.stdout.decode('utf-8', 'replace').strip()


def rev(name):
    r = run('rev-parse', '--verify', '--quiet', name + '^{commit}')
    return r.stdout.decode().strip() or None


def is_ancestor(a, b):
    return run('merge-base', '--is-ancestor', a, b).returncode == 0


def paths(commit, *spec):
    """{路徑: (模式, blob)}"""
    out = {}
    for x in git('ls-tree', '-r', '-z', commit, '--', *spec).split('\0'):
        if x:
            head, f = x.split('\t', 1)
            out[f] = head.split()[0::2]
    return out


class Blobs:
    """一次讀很多檔案內容。"""

    def __enter__(self):
        self.p = subprocess.Popen(['git', 'cat-file', '--batch'], cwd=REPO, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        return self

    def __exit__(self, *e):
        self.p.stdin.close()
        self.p.wait()

    def __call__(self, name):
        self.p.stdin.write(name.encode() + b'\n')
        self.p.stdin.flush()
        head = self.p.stdout.readline().split()
        if head[-1] == b'missing':
            return None
        b = self.p.stdout.read(int(head[2]))
        self.p.stdout.read(1)
        return b


def addons_of(names):
    """插件資料夾：資料夾裡有同名 .toc 的。"""
    tops = sorted({f.split('/')[0] for f in names if re.match(r'([^/]+)/\1[^/]*\.toc$', f)})
    odd = [t for t in tops if not game.GROUP.match(t)]
    if odd:
        raise Stop(f'repo 裡有名稱不像這組插件的資料夾：{"、".join(odd)}。為了不動到其他插件，先停在這裡。')
    return tops


def version(commit):
    r = run('show', f'{commit}:{MAIN}/{MAIN}.toc')
    m = re.search(rb'(?m)^## Version:\s*(\S+)', r.stdout)
    return m[1].decode() if m else '未知'


def toc_version(addons):
    p = addons / MAIN / f'{MAIN}.toc'
    m = re.search(rb'(?m)^## Version:\s*(\S+)', game.read(p)) if p.is_file() else None
    return m[1].decode() if m else None


def short(c):
    return c[:7]


def own_base(tip, upstream):
    """自己的提交接在作者的哪一筆後面：和作者分支的共同祖先。

    作者改寫過歷史時，共同祖先會太早，把作者的舊提交也當成自己的，所以另外參考上次更新時記下的位置。
    """
    base, last = git('merge-base', tip, upstream), rev(BASE)
    return last if last and is_ancestor(base, last) and is_ancestor(last, tip) else base


def remember_base(tip, upstream):
    git('update-ref', BASE, own_base(tip, upstream))


# ---------------------------------------------------------------- 事前檢查

def find_addons(given):
    conf = HOME / 'config.json'
    saved = game.read_json(conf, {})
    p = given or os.environ.get('DF_ZHTW_ADDONS') or saved.get('addons')
    if p:
        p = Path(p)
        if not p.is_dir() or p.name.lower() != 'addons':
            raise Stop(f'找不到遊戲的插件資料夾：{p}\n用 -AddOns 指定 _forever_\\Interface\\AddOns 的位置。')
        p = p.resolve()
    else:
        found = game.detect()
        if len(found) != 1:
            raise Stop(('找不到遊戲的插件資料夾。' if not found else '找到不只一個遊戲資料夾：\n  ' + '\n  '.join(map(str, found)))
                       + '\n用 -AddOns 指定 _forever_\\Interface\\AddOns 的位置，之後會記住。')
        p = found[0]
    if given and saved.get('addons') != str(p):
        game.write_json(conf, {**saved, 'addons': str(p)})
    return p


def check_repo():
    """資料夾停在 zhtw、沒有未提交的內容、沒有做到一半的 rebase 或合併。"""
    for n, what in (('rebase-merge', 'rebase'), ('rebase-apply', 'rebase'), ('MERGE_HEAD', '合併'),
                    ('CHERRY_PICK_HEAD', 'cherry-pick'), ('REVERT_HEAD', 'revert')):
        if (REPO / git('rev-parse', '--git-path', n)).exists():
            raise Stop(f'{REPO} 有進行到一半的 {what}，請先完成或放棄它。')
    at = run('symbolic-ref', '--short', '-q', 'HEAD').stdout.decode().strip()
    if at != BRANCH:
        raise Stop(f'{REPO} 目前在 {at or "沒有分支的狀態"}，不是 {BRANCH}。請先執行 git switch {BRANCH}。')
    dirty = git('status', '--porcelain', '--untracked-files=all').splitlines()
    if dirty:
        raise Stop(f'{REPO} 有 {len(dirty)} 個還沒提交的檔案，請先提交或移走：\n  ' + '\n  '.join(dirty[:10]))


def recover(store, change):
    """上次安裝被強制中斷（當機、關視窗）時，先把遊戲放回安裝前的樣子。"""
    p = game.read_json(store.pending)
    if not p:
        return
    if not change:
        raise Stop('上次安裝中斷，遊戲裡的插件可能不完整。執行一次不加參數的更新、-Reinstall 或 -Restore，會先自動復原。')
    say(f'上次安裝中斷，先用備份復原：{p["backup"]}')
    store.rollback(p['backup'])


# ---------------------------------------------------------------- 安裝

def history(*tips):
    """這些分支歷史上出現過的檔案。用來分辨作者刪掉的檔案和只在發佈包裡的檔案。"""
    return set(git('log', '--format=', '--name-only', '--no-renames', '-z', *tips).replace('\n', '').split('\0'))


class Plan:
    """把某個提交裝進遊戲要做的事。"""

    def __init__(self, store, commit):
        self.store, self.commit, self.version = store, commit, version(commit)
        tree = paths(commit)
        self.tops = addons_of(tree)
        if MAIN not in self.tops:
            raise Stop(f'{short(commit)} 裡沒有 {MAIN}，停止安裝。')
        tree = {f: v for f, v in tree.items() if f.split('/')[0] in self.tops}
        odd = [f for f, (mode, _) in tree.items() if mode not in ('100644', '100755')]
        if odd:
            raise Stop(f'repo 裡有連結或子模組，停止安裝：{"、".join(odd[:3])}')
        known = history(commit, *filter(None, [rev(f'refs/remotes/{ORIGIN}/master')]))
        before = {t for t in {f.split('/')[0] for f in known if re.match(r'([^/]+)/\1[^/]*\.toc$', f)} if game.GROUP.match(t)}
        here = [t for t in os.listdir(store.addons) if (store.addons / t).is_dir()]
        self.folders = sorted(set(self.tops) | (before & set(here)))  # 目前的插件，加上作者已經移除但還裝著的
        game.check_folder(store.addons, self.folders)
        self.have = game.files_in(store.addons, self.folders)
        low = {f.lower(): f for f in self.have}
        self.write, self.same = {}, 0
        with Blobs() as blob:
            for f, (_, sha) in tree.items():
                b, old = blob(sha), low.get(f.lower())
                if old and game.plain(game.read(self.have[old])) == game.plain(b):
                    self.same += 1
                else:
                    self.write[f] = b
        want = {f.lower() for f in tree}
        extra = [f for f in self.have if f.lower() not in want]
        names = {f.lower() for f in known}
        # 快捷鍵檔在 repo 裡已經刪掉，但發佈包一直都有，遊戲也不靠 .toc 載入它，所以一律保留
        self.delete = [f for f in extra if (f.lower() in names and not re.fullmatch(r'[^/]+/Bindings\.xml', f, re.I)) or f.endswith(game.TMP)]
        self.keep = [f for f in extra if f not in self.delete]

    @property
    def same_as_game(self):
        return not self.write and not self.delete

    def brief(self):
        return f'{len(self.write)} 個檔案要更新、{len(self.delete)} 個要移除' if not self.same_as_game else '內容一致'

    def verify(self):
        now = Plan(self.store, self.commit)
        if not now.same_as_game or sorted(now.keep) != sorted(self.keep):
            raise Stop(f'寫入後核對不一致（{now.brief()}）')

    def install(self, note):
        if self.same_as_game:
            return None
        s = self.store
        s.root.mkdir(parents=True, exist_ok=True)
        backup = s.save([t for t in self.folders if (s.addons / t).is_dir()], toc_version(s.addons) or '無', note)
        s.change(self.folders, self.write, self.delete, backup, self.verify)
        s.prune([backup])
        return backup


def report_install(plan, backup):
    """安裝後要告訴使用者的事。"""
    s = plan.store
    if backup:
        say(f'  已安裝：更新 {len(plan.write)} 個檔案、移除 {len(plan.delete)} 個，核對後和 {BRANCH} 一致')
        for f in plan.delete[:10]:
            say(f'    移除 {f}')
        say(f'  備份：{backup}')
    else:
        say(f'  遊戲裡的內容已經和 {BRANCH} 一致，沒有寫入')
    if plan.keep:
        say(f'  保留只在發佈包裡的檔案：{"、".join(plan.keep[:5])}' + (f' 等 {len(plan.keep)} 個' if len(plan.keep) > 5 else ''))
    for w in checks.bindings(str(s.addons), plan.tops):
        say(f'  注意：{w}')
    return reload_hint(plan.delete if backup else [], plan.write if backup else {}, plan.have)


def reload_hint(deleted, written, had):
    tocs = [f for f in deleted if f.lower().endswith('.toc')]
    if tocs:
        return f'要重開遊戲：{"、".join(tocs)} 被移除或改名'
    new = sorted({f.split('/')[0] for f in written} - {f.split('/')[0] for f in had})
    if new:
        return f'在遊戲內 /reload。有新的插件資料夾（{"、".join(new)}），插件列表沒看到它再重開遊戲'
    return '在遊戲內 /reload 就好，不用重開' if written or deleted else '不用重載'


# ---------------------------------------------------------------- 檢查

def export(commit, to):
    """把某個提交的程式檔（不含圖片音效）放到暫存資料夾，給模擬檢查用。"""
    shutil.rmtree(to, ignore_errors=True)
    spec = [':(glob)*/**/*' + e for e in ('.lua', '.xml', '.toc')]
    r = run('-c', 'core.autocrlf=false', 'archive', '--format=tar', commit, '--', *spec)
    if r.returncode:
        raise Stop('匯出檔案失敗：' + r.stderr.decode('utf-8', 'replace'))
    with tarfile.open(fileobj=io.BytesIO(r.stdout)) as t:
        t.extractall(to, filter='data')
    return str(to).replace('\\', '/')


def loaded(tree, tops):
    """繁中客戶端會載入的檔案。"""
    return {f'{t}/{f}' for t in tops for f in sim.toc_files(f'{tree}/{t}', t, 'zhTW')}


def run_checks(tip, base, addons):
    """檢查 tip。base 是它底下的作者版本，拿來比對簡中和英文。回傳 (是否通過, 報告行)。"""
    tmp = HOME / 'tmp'
    tree = export(tip, tmp / 'new')
    tops = addons_of(paths(tip))
    lines, good = [], True

    def note(name, bad, done='通過'):
        nonlocal good
        good &= not bad
        lines.append(f'  {"✗" if bad else "✓"} {name}：' + (f'{len(bad)} 個問題' if bad else done))
        say(lines[-1])
        for x in bad[:15]:
            say(f'      {x}')
        if len(bad) > 15:
            say(f'      …其餘 {len(bad) - 15} 個省略')

    say('檢查：')
    try:
        note('衝突標記', checks.markers(tree, tops))
        note('Lua 5.1 語法', checks.lua(tree, tops))
        note('.toc 指到的檔案', checks.toc(tree, tops))
        try:
            ok = checks.glyphs(addons.parent.parent / 'Fonts')
            note('缺字方框、U+2027、HTML 符號', checks.text(tree, ok))
        except ValueError as e:
            note('缺字方框、U+2027、HTML 符號', [f'沒辦法檢查：{e}'])
        if not good:
            lines.append('  前面的檢查沒過，沒有跑模擬比對')
            say(lines[-1])
            return False, lines
        code = b''.join(game.read(HERE / f) for f in ('sim/sim.py', 'sim/mock.lua', 'sim/crawl.lua', 'words.py'))
        key = hashlib.sha256(json.dumps([base, sorted(x[1] for x in paths(tip, *tops).values())]).encode() + code).hexdigest()
        seen = game.read_json(HOME / 'checked.json', {})
        if key in seen:
            VISIBLE.write_text('\n'.join(seen[key]['visible']), encoding='utf-8-sig')
            for x in seen[key]['lines']:
                lines.append(x)
                say(x + '（同樣內容先前已檢查）')
            return True, lines
        start = len(lines)
        say('  模擬載入三種語言並開遍各頁，約一分鐘…')
        up = export(base, tmp / 'base')
        r = sim.crawl([(up, 'zhCN'), (tree, 'zhCN'), (up, 'enUS'), (tree, 'enUS'), (tree, 'zhTW')])
        for loc, name in (('zhCN', '簡中'), ('enUS', '英文')):
            note(f'{name}不受影響', sim.diff(r[up, loc], r[tree, loc]), f'{len(sim.MODES)} 組畫面和存檔都和作者原版相同')
        tw = r[tree, 'zhTW']
        bad = {k for k, x in tw.items() if x['err'] or x['fail'] or x['stop']}
        errs = []
        if bad:  # 作者原版在模擬環境裡也有同樣錯誤的，不算繁中修補的問題
            a = sim.crawl([(up, 'zhTW')])[up, 'zhTW']
            errs = [f'{k[0]}：{e}' for k in bad for e in sim.new_errors(a[k], tw[k])]
        note('繁中開遍各頁', errs, '沒有多出錯誤')
        rows = {tuple(k.split('\t', 2)[1:]) for x in tw.values() for k in x['log'] if k.count('\t') > 1 and not re.match('Chat|Print', k)}
        vis = sorted(f'{f}\t{t}' for f, t in rows if words.simplified(t))
        VISIBLE.write_text('\n'.join(vis), encoding='utf-8-sig')
        own = [v.split('\t', 1)[1] for v in vis if v.startswith(MAIN + '/')]
        lines.append(f'  · 模擬開過的畫面還有簡體：主插件 {len(own)} 段、子插件 {len(vis) - len(own)} 段，清單在 {VISIBLE}')
        say(lines[-1])
        up_bad = [x['stop'] or (x['fail'] + x['err'])[0] for x in r[up, 'zhCN'].values() if x['stop'] or x['fail'] or x['err']]
        if up_bad:
            lines.append(f'  ! 模擬環境跟不上作者的新版，有 {len(up_bad)} 組畫面只比對到一部分，例：{up_bad[0][:120]}')
            say(lines[-1])
        if good:
            seen[key] = {'lines': lines[start:], 'visible': vis}
            game.write_json(HOME / 'checked.json', dict(list(seen.items())[-20:]))
        return good, lines
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def untranslated(tip, old, new):
    """列出還沒有繁中的文字。old → new 是作者這次的更新，兩者相同時只列總數。"""
    tree = export(tip, HOME / 'tmp-words')
    try:
        tops = addons_of(paths(tip))
        names = loaded(tree, tops)
        text = lambda f: checks.read(f'{tree}/{f}').decode('utf-8', 'replace')
        known = words.table(text(words.LOCALE))
        every = words.scan(names, text, known)
        fresh = []
        if old != new:
            changed = set(git('diff', '--name-only', '--no-renames', '-z', old, new).split('\0'))
            with Blobs() as blob:
                before = lambda f: (blob(f'{old}:{f}') or b'').removeprefix(b'\xef\xbb\xbf').decode('utf-8', 'replace')
                fresh = words.added(names, text, before, changed, known)
    finally:
        shutil.rmtree(HOME / 'tmp-words', ignore_errors=True)
    with open(WORDS, 'w', encoding='utf-8-sig') as h:
        for title, items in (('作者這次新增', fresh), ('目前全部', every)):
            h.write(f'== {title}：{len(items)} 段\n' + ''.join(
                f'{i.path}:{i.line}\t{words.KINDS[i.kind]}\t{i.text}\n' for i in items) + '\n')
    say('還沒有繁中的文字（只是提醒，不影響安裝；比對名稱用的字串也會算進來）：')
    if old != new:
        say(f'  作者這次新增 {len(fresh)} 段')
        for i in fresh[:12]:
            say(f'    {words.KINDS[i.kind]}  {i.text[:50]}（{i.path.split("/")[-1]}:{i.line}）')
        if len(fresh) > 12:
            say(f'    …其餘 {len(fresh) - 12} 段見清單')
    say(f'  目前共 {len(every)} 段：')
    for x in words.summary(every):
        say(f'    {x}')
    say(f'  完整清單：{WORDS}')
    return fresh, every


# ---------------------------------------------------------------- rebase

def drop_work():
    """拿掉暫時的工作樹。"""
    RESOLVE.unlink(missing_ok=True)
    run('worktree', 'remove', '--force', str(WORK))  # 只動自己的，不用 prune，以免清掉暫時連不到的其他工作樹
    shutil.rmtree(WORK, ignore_errors=True)


def in_rebase():
    return any((WORK / git('rev-parse', '--git-path', n, cwd=WORK)).exists() for n in ('rebase-merge', 'rebase-apply'))


def unmerged():
    return [x for x in git('diff', '--name-only', '--diff-filter=U', '-z', cwd=WORK).split('\0') if x]


def advance(*step):
    """執行或繼續 rebase，rerere 認得的衝突自動解掉。回傳還沒解的檔案。"""
    for _ in range(200):
        r = run(*RERERE, *step, cwd=WORK)
        if not in_rebase():
            if r.returncode:
                raise Stop('rebase 失敗：\n' + r.stderr.decode('utf-8', 'replace').strip())
            return []
        left = unmerged()
        if left:
            return left
        clean = not git('status', '--porcelain', '--untracked-files=no', cwd=WORK)
        step = ('rebase', '--skip') if clean else ('rebase', '--continue')  # 解完變成空的，表示作者已經有了
    raise Stop('rebase 一直沒有進展，停止。')


def start_rebase(tip, new):
    drop_work()
    HOME.mkdir(parents=True, exist_ok=True)
    git('-c', 'core.autocrlf=false', 'worktree', 'add', '--force', '--detach', '--quiet', str(WORK), tip)
    # 不帶 --update-refs，指到同一批提交的其他分支（PR 分支）才不會跟著被移動
    return advance('-c', 'core.autocrlf=false', 'rebase', '--no-update-refs', '--no-autostash', '--empty=drop',
                   '--onto', new, own_base(tip, new))


def show_conflict(tip, new, left):
    at = run('log', '-1', '--format=%s', 'REBASE_HEAD', cwd=WORK).stdout.decode('utf-8', 'replace').strip()
    say(f'rebase 發生衝突，停在「{at}」。衝突的檔案：')
    for f in left:
        say(f'  {f}')
    r = run('merge-tree', '--write-tree', '--name-only', '--no-messages', new, tip).stdout.decode('utf-8', 'replace').splitlines()
    more = [f for f in r[1:] if f and f not in left]
    if more:
        say('後面的提交還可能在這些檔案衝突：')
        for f in more:
            say(f'  {f}')


def keep_work(tip, new, why):
    game.write_json(RESOLVE, {'repo': str(REPO), 'tip': tip, 'new': new})
    say(f'\n{why}\n  工作樹：{WORK}\n  改好存檔後再執行一次：{CMD} -Resolve\n  放棄：{CMD} -Abort')


def unchanged(tip):
    say(f'\n{BRANCH} 分支、{REPO} 和遊戲都維持原樣。')
    say(f'要處理的話執行 {CMD} -Resolve，會留下工作樹讓你改；解過的衝突會記住，下次自動套用。')


# ---------------------------------------------------------------- 推送

def same_repo(a, b):
    n = lambda u: re.sub(r'^(?:\w+://)?(?:[^@/]+@)?', '', u.replace('\\', '/')).replace(':', '/').removesuffix('/').removesuffix('.git').lower()
    return n(a) == n(b)


def last_line(r):
    """git 錯誤訊息裡最有用的一行。"""
    x = [l.strip() for l in r.stderr.decode('utf-8', 'replace').splitlines() if re.match(r'\s*(?:fatal|error|remote|!)', l)]
    return x[0][:200] if x else '沒有說明原因'


def push(tip, upstream):
    """推到 fork 的 zhtw。推不上去只說明，不影響已完成的安裝。"""
    url = run('remote', 'get-url', '--push', FORK).stdout.decode().strip()
    if not url:
        return f'沒有推送：找不到 {FORK} 遠端'
    if any(same_repo(url, u) for u in git('remote', 'get-url', '--all', ORIGIN).splitlines()):
        return f'沒有推送：{FORK} 指到作者的 repo'
    mails = set(git('log', '--format=%ae%n%ce', f'{upstream}..{tip}').split())
    if any(not m.endswith('@users.noreply.github.com') for m in mails):
        return f'沒有推送：{BRANCH} 有提交用了真實信箱，fork 是公開的。請先把作者和提交者改成 {MAIL}'
    try:
        r = run('ls-remote', FORK, f'refs/heads/{BRANCH}', timeout=60)
        if r.returncode:
            return '推送失敗：連不到 fork。' + last_line(r)
        there = r.stdout.decode().split()[0] if r.stdout else ''
        if there == tip:
            return f'{FORK} 的 {BRANCH} 已經是最新'
        mine = set(git('log', '-g', '--format=%H', BRANCH).split())
        if there and there not in mine and not (rev(there) and is_ancestor(there, tip)):
            return f'沒有推送：{FORK} 的 {BRANCH} 有這台電腦沒有的提交（{short(there)}），請先確認再處理'
        r = run('push', f'--force-with-lease=refs/heads/{BRANCH}:{there}', FORK, f'{tip}:refs/heads/{BRANCH}', timeout=300)
    except subprocess.TimeoutExpired:
        return '推送失敗：連線逾時'
    if r.returncode:
        return '推送失敗：' + last_line(r)
    return f'已推到 {FORK} 的 {BRANCH}（{short(tip)}）'


# ---------------------------------------------------------------- 各個指令

def fetch(change):
    """抓作者最新的 master。只檢查時連遠端分支的紀錄都不更新。"""
    say('向作者的 repo 查詢最新版…')
    try:
        new = git('ls-remote', ORIGIN, UPSTREAM, timeout=60).split()
        if not new:
            raise Stop('作者的 repo 沒有 master 分支。')
        spec = [f'+{UPSTREAM}:refs/remotes/{ORIGIN}/master'] if change else ['--refmap=', '--no-write-fetch-head', UPSTREAM]
        opts = [x for x in spec if x.startswith('--')]
        git('fetch', '--quiet', '--no-tags', *opts, ORIGIN, *[x for x in spec if not x.startswith('--')], timeout=300)
    except subprocess.TimeoutExpired:
        raise Stop('連不到作者的 repo（逾時），什麼都沒有變。')
    return rev(f'refs/remotes/{ORIGIN}/master') if change else new[0]


def show_update(tip, new, plan):
    base = own_base(tip, new)
    say(f'  目前：{version(tip)}（作者的 {short(base)}，加上 {git("rev-list", "--count", f"{base}..{tip}")} 筆自己的提交）')
    say(f'  遊戲：{toc_version(plan.store.addons) or "沒有安裝"}，和 {BRANCH} {plan.brief()}')
    if is_ancestor(new, tip):
        say(f'  作者：{version(new)}（{short(new)}），已經是最新')
        return False
    log = git('log', '--first-parent', '--format=%s', f'{base}..{new}').splitlines()
    say(f'  作者：{version(new)}（{short(new)}），有 {len(log)} 筆新提交')
    for x in log[:15]:
        say(f'    - {x[:160]}')
    if len(log) > 15:
        say(f'    …其餘 {len(log) - 15} 筆省略')
    return True


def finish(store, tip, new, old, lines, fresh_from, note):
    """zhtw 已經移到 tip：安裝、推送、列出結果。"""
    plan = Plan(store, tip)
    was = toc_version(store.addons)
    say('安裝：')
    error = None
    try:
        hint = report_install(plan, plan.install(note))
    except Stop as e:
        error, hint = e, None
        say(f'  {e}')
    say('推送：')
    sent = push(tip, new)
    say(f'  {sent}')
    fresh, every = untranslated(tip, fresh_from, new)
    say('\n結果')
    say(f'  版本：{was or "沒有安裝"} → {plan.version}（作者的 {short(new)}）' if was != plan.version or old != tip
        else f'  版本：{plan.version}（作者的 {short(new)}）')
    say(f'  檢查：{sum("✓" in x for x in lines)} 項通過' + ('，' + next(x for x in lines if '!' in x).strip(' !') if any('  !' in x for x in lines) else ''))
    say('  未翻譯：' + (f'作者這次新增 {len(fresh)} 段，' if fresh_from != new else '') + f'目前共 {len(every)} 段，清單在 {WORDS}')
    b = store.all()
    say(f'  備份：{b[0][0] if b else "沒有"}（共 {len(b)} 份，還原用 -Restore）')
    say(f'  推送：{sent}')
    if error:
        say(f'  安裝：失敗，遊戲維持 {was}。{BRANCH} 已經更新，排除原因後執行 {CMD} -Reinstall')
        return 1
    say(f'  接下來：{hint}')
    return 0


def land(store, tip, old, new, lines):
    """檢查通過，把 zhtw 和使用者的資料夾移到 tip，再安裝。"""
    check_repo()
    if rev(BRANCH) != old:
        raise Stop(f'檢查期間 {BRANCH} 有了新的提交，這次不更新，請再執行一次。')
    base = own_base(old, new)
    git('reset', '--keep', '--quiet', tip)
    git('update-ref', BASE, new)
    drop_work()
    say(f'{BRANCH} 已更新到 {short(tip)}')
    return finish(store, tip, new, old, lines, base, '更新前')


def update(store, change=True):
    check_repo()
    if RESOLVE.exists():
        raise Stop(f'上次的衝突還沒處理完，工作樹在 {WORK}。\n改好後執行 {CMD} -Resolve，放棄執行 {CMD} -Abort。')
    recover(store, change)
    tip = rev(BRANCH)
    new = fetch(change)
    plan = Plan(store, tip)
    if not show_update(tip, new, plan):
        if change:
            remember_base(tip, new)
        else:
            untranslated(tip, new, new)
        if change and rev(f'refs/remotes/{FORK}/{BRANCH}') != tip:
            say(f'  {push(tip, new)}')
        if not plan.same_as_game:
            say(f'\n遊戲裡的插件和 {BRANCH} 不同，可能被 CurseForge 蓋掉了。要裝回繁中版執行：{CMD} -Reinstall')
        return 0
    say('在暫時的工作樹 rebase…')
    keep = False
    try:
        left = start_rebase(tip, new)
        if left:
            show_conflict(tip, new, left)
            unchanged(tip)
            return 2
        done = git('rev-parse', 'HEAD', cwd=WORK)
        say(f'  沒有衝突，{git("rev-list", "--count", f"{new}..{done}")} 筆自己的提交接在 {short(new)} 後面')
        good, lines = run_checks(done, new, store.addons)
        if not good:
            say('\n檢查沒過。')
            unchanged(tip)
            return 3
        if not change:
            untranslated(done, own_base(tip, new), new)
            say(f'\n可以更新到 {version(done)}。這次只檢查，{BRANCH}、資料夾、遊戲和 fork 都沒有變。')
            return 0
        return land(store, done, tip, new, lines)
    finally:
        drop_work()


def resolve(store):
    check_repo()
    recover(store, True)
    tip = rev(BRANCH)
    st = game.read_json(RESOLVE)
    if st:
        if st['repo'] != str(REPO) or st['tip'] != tip or not WORK.is_dir():
            raise Stop(f'{BRANCH} 在這段期間變過，或工作樹不見了。執行 {CMD} -Abort 後重新開始。')
        new = st['new']
        if in_rebase():
            ready = []
            for f in unmerged():
                p, both = WORK / f, len(git('ls-files', '-u', '--', f, cwd=WORK).splitlines()) >= 2
                if both and p.is_file() and not re.search(rb'(?m)^(?:<{7} |={7}\r?$|>{7} )', game.read(p)):
                    ready.append(f)  # 標記都清掉了，當作已經解完
            if ready:
                git('add', '--', *ready, cwd=WORK)
            left = unmerged() or advance('-c', 'core.autocrlf=false', 'rebase', '--continue')
        else:
            left = []
            if git('status', '--porcelain', cwd=WORK):  # 檢查沒過後補的修正
                git('add', '--all', cwd=WORK)
                git('-c', f'user.name={AUTHOR}', '-c', f'user.email={MAIL}', 'commit', '--quiet',
                    '-m', f'fix(zhTW): 補齊作者 {version(new)} 更新後的繁中', cwd=WORK)
    else:
        new = fetch(True)
        if not show_update(tip, new, Plan(store, tip)):
            return 0
        left = start_rebase(tip, new)
    if left:
        show_conflict(tip, new, left)
        keep_work(tip, new, '請在工作樹裡解掉上面的衝突。檔案被一邊刪除時，用 git add 或 git rm 決定去留。')
        return 2
    done = git('rev-parse', 'HEAD', cwd=WORK)
    good, lines = run_checks(done, new, store.addons)
    if not good:
        keep_work(tip, new, '檢查沒過。請直接在工作樹裡修正，不用自己提交。')
        return 3
    return land(store, done, tip, new, lines)


def abort():
    had = RESOLVE.exists() or WORK.exists()
    drop_work()
    say('已放棄，暫時的工作樹移除了。' if had else '沒有處理到一半的更新。')
    say(f'{BRANCH} 分支和遊戲都沒有變。')
    return 0


def reinstall(store):
    check_repo()
    recover(store, True)
    tip = rev(BRANCH)
    up = rev(f'refs/remotes/{ORIGIN}/master')
    if not up:
        raise Stop('還沒有抓過作者的 repo，請先執行一次不加參數的更新。')
    base = own_base(tip, up)
    was, mine = toc_version(store.addons), version(tip)
    say(f'重新安裝 {BRANCH}：{mine}（{short(tip)}）。遊戲裡是 {was or "沒有安裝"}，{Plan(store, tip).brief()}')
    num = lambda v: [int(x) for x in re.findall(r'\d+', v or '')]
    if num(was) > num(mine):
        say(f'  注意：遊戲裡的版本比較新，會換回 {mine}。想要新版的繁中，改執行不加參數的更新。')
    good, lines = run_checks(tip, base, store.addons)
    if not good:
        say('\n檢查沒過，遊戲沒有變動。')
        return 3
    return finish(store, tip, base, tip, lines, base, '重新安裝前')


def restore(store, name):
    recover(store, True)
    have = store.all()
    if not have:
        raise Stop(f'還沒有備份。備份會放在 {store.root}')
    folders = sorted({t for _, m in have for t in m['folders']} & set(os.listdir(store.addons)))
    game.check_folder(store.addons, folders)
    now, mark = store.state(folders)
    if name:
        pick = [x for x in have if x[0].name == name]
        if not pick:
            raise Stop(f'沒有叫 {name} 的備份。目前有：\n  ' + '\n  '.join(d.name for d, _ in have))
    else:
        pick = [x for x in have if x[1]['mark'] != mark]
    if not pick or pick[0][1]['mark'] == mark:
        say('遊戲裡的插件已經和備份一致，沒有變動。')
        return 0
    src, m = pick[0]
    was = toc_version(store.addons)
    say(f'還原到 {src.name}（{m["version"]}，{m["created"]} 的{m["note"]}備份）')
    write = {f: game.read(src / 'AddOns' / f) for f, sha in m['files'].items() if now.get(f) != sha}
    if any(hashlib.sha256(b).hexdigest() != m['files'][f] for f, b in write.items()):
        raise Stop(f'備份的內容和紀錄不符，沒有還原：{src}')
    low = {f.lower() for f in m['files']}
    delete = [f for f in now if f.lower() not in low]

    def verify():
        if store.state(sorted(set(folders) | set(m['folders'])))[1] != m['mark']:
            raise Stop('還原後核對不一致')

    saved = store.save(folders, was or '無', '還原前')
    store.change(set(folders) | set(m['folders']), write, delete, saved, verify)
    store.prune([saved, src])
    say(f'  已還原：{was} → {m["version"]}，寫入 {len(write)} 個檔案、移除 {len(delete)} 個，核對一致')
    say(f'  還原前的內容也備份了：{saved}（再執行一次 -Restore 會換回來）')
    say(f'  {BRANCH} 分支沒有變，要裝回繁中分支執行 {CMD} -Reinstall')
    say(f'  接下來：{reload_hint(delete, write, now)}')
    return 0


def main():
    global REPO
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument('mode', choices=['update', 'check', 'reinstall', 'restore', 'resolve', 'abort'])
    a.add_argument('--addons')
    a.add_argument('--backup')
    o = a.parse_args()
    REPO = HERE
    REPO = Path(git('rev-parse', '--show-toplevel'))
    HOME.mkdir(parents=True, exist_ok=True)
    with open(HOME / 'lock', 'a+') as lock:
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise Stop('另一個更新正在執行，等它結束再試。')
        if o.mode == 'abort':
            return abort()
        store = game.Store(HOME, find_addons(o.addons))
        return {'update': lambda: update(store), 'check': lambda: update(store, False), 'resolve': lambda: resolve(store),
                'reinstall': lambda: reinstall(store), 'restore': lambda: restore(store, o.backup)}[o.mode]()


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Stop as e:
        say(f'停止：{e}')
        sys.exit(1)
    except KeyboardInterrupt:
        say('已取消。')
        sys.exit(130)
