# -*- coding: utf-8 -*-
"""遊戲那一側：找插件資料夾、備份、安裝、還原。只碰無限副本手冊這組插件。"""
import datetime, hashlib, json, os, re, shutil, signal, string, time
from pathlib import Path

GROUP = re.compile(r'^(?:DungeonsForever|DF_)\w*$')  # 這組插件的資料夾名稱，其他一律不碰
TOOL = 'dungeonsforever-zhtw'
KEEP = 5
TMP = '.zhtw-tmp'


class Stop(Exception):
    """要告訴使用者的停止原因。"""


def read(p):
    with open(p, 'rb') as h:
        return h.read()


def plain(b):
    """比對用的內容。發佈包和 repo 的換行格式不同，文字檔一律當作 LF。"""
    return b if b'\0' in b else b.replace(b'\r\n', b'\n')


def write_json(p, v):
    t = Path(str(p) + TMP)
    t.write_text(json.dumps(v, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(t, p)


def read_json(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return default


def detect():
    """從 Battle.net 的安裝紀錄、執行中的遊戲和常見位置找 _forever_ 的 AddOns。"""
    roots = []
    db = Path(os.environ.get('ProgramData', 'C:/ProgramData')) / 'Battle.net/Agent/product.db'
    if db.is_file():
        roots += [m.decode() for m in re.findall(rb'[A-Za-z]:[/\\][ -~]+', read(db))]
    for d in string.ascii_uppercase:
        roots += [f'{d}:/{p}World of Warcraft' for p in ('Program Files (x86)/', 'Program Files/', 'Games/', '')]
    found = []
    for r in roots:
        p = Path(r) / '_forever_/Interface/AddOns'
        if p.is_dir() and p.resolve() not in found:
            found.append(p.resolve())
    with_it = [p for p in found if (p / 'DungeonsForever').is_dir()]
    return with_it or found


def files_in(addons, folders):
    """{相對路徑: 實際路徑}，不跟隨連結。"""
    out = {}
    for t in folders:
        for d, ds, fs in os.walk(addons / t):
            for x in ds + fs:
                p = Path(d) / x
                if p.is_symlink() or p.is_junction():
                    raise Stop(f'{p} 是連結，不是一般檔案。這個工具只用複製安裝，請先移除連結。')
            for f in fs:
                p = Path(d) / f
                out[p.relative_to(addons).as_posix()] = p
    return out


def check_folder(addons, folders):
    for t in folders:
        p = addons / t
        if not GROUP.match(t):
            raise Stop(f'{t} 不像這組插件的資料夾，沒有動任何檔案。')
        if p.is_symlink() or p.is_junction():
            raise Stop(f'{p} 是目錄連結。這個工具只用複製安裝，請先換成一般資料夾。')


def _retry(f, *a):
    """防毒或遊戲可能短暫佔用檔案，等一下再試。"""
    for i in range(8):
        try:
            return f(*a)
        except PermissionError:
            if i == 7:
                raise
            time.sleep(0.25)


def put(p, b):
    p.parent.mkdir(parents=True, exist_ok=True)
    t = Path(str(p) + TMP)
    try:
        t.write_bytes(b)
        _retry(os.replace, t, p)
    finally:
        t.unlink(missing_ok=True)


def drop(p, addons):
    """刪檔，順便收掉變空的資料夾。"""
    _retry(os.remove, p)
    d = p.parent
    while d != addons and not any(d.iterdir()):
        d.rmdir()
        d = d.parent


class Store:
    """備份資料夾。只認自己建立的備份，其他檔案和資料夾一律不動。"""

    def __init__(self, home, addons):
        self.home, self.addons = Path(home), Path(addons)
        self.root = self.home / 'backups'
        self.pending = self.home / 'pending.json'

    def all(self):
        """由新到舊：[(資料夾, 說明)]，只列這個 AddOns 的。"""
        out = []
        for d in sorted(self.root.glob('*'), reverse=True) if self.root.is_dir() else []:
            m = read_json(d / 'backup.json') if d.is_dir() else None
            if m and m.get('tool') == TOOL and m.get('addons') == str(self.addons):
                out.append((d, m))
        return out

    def state(self, folders):
        """目前的內容：({路徑: sha256}, 整組的指紋)"""
        f = {k: hashlib.sha256(read(p)).hexdigest() for k, p in files_in(self.addons, folders).items()}
        return f, hashlib.sha256(json.dumps(sorted(f.items())).encode()).hexdigest()

    def save(self, folders, version, note):
        """備份整組插件。內容和舊備份完全相同時，留新的、拿掉舊的。"""
        files, mark = self.state(folders)
        name = f'{datetime.datetime.now():%Y%m%d-%H%M%S}_{version}'
        d = self.root / name
        n = 1
        while d.exists():
            n += 1
            d = self.root / f'{name}_{n}'
        part = self.root / ('.part-' + d.name)
        try:
            for f, sha in files.items():
                t = part / 'AddOns' / f
                t.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(self.addons / f, t)
                if hashlib.sha256(read(t)).hexdigest() != sha:
                    raise Stop(f'備份核對失敗：{f}。遊戲沒有變動。')
            part.mkdir(parents=True, exist_ok=True)
            write_json(part / 'backup.json', dict(tool=TOOL, addons=str(self.addons), version=version, note=note,
                                                  created=f'{datetime.datetime.now():%Y-%m-%d %H:%M:%S}',
                                                  folders=folders, mark=mark, files=files))
            part.rename(d)
        except BaseException:
            shutil.rmtree(part, ignore_errors=True)
            raise
        for old, m in self.all():
            if old != d and m['mark'] == mark:
                shutil.rmtree(old)
        return d

    def prune(self, keep=()):
        """只留最近 KEEP 份。"""
        gone = [d for d, _ in self.all()[KEEP:] if d not in keep]
        for d in gone:
            shutil.rmtree(d)
        return len(gone)

    def change(self, folders, write, delete, backup, verify):
        """寫入 {路徑: 內容}、刪除 [路徑]。folders 是會動到的插件資料夾。中途失敗就用備份把動過的檔案放回去。

        .toc 列出要載入的檔案，所以最後才寫，遊戲剛好在中途重載也不會指到還沒放好的檔案。
        """
        write_json(self.pending, {'backup': str(backup), 'folders': sorted(folders)})
        done = []
        try:
            for f in sorted(write, key=lambda f: (f.lower().endswith('.toc'), f)):
                done.append(f)
                put(self.addons / f, write[f])
            for f in delete:
                done.append(f)
                drop(self.addons / f, self.addons)
            verify()
        except BaseException as e:
            why = f'{type(e).__name__}: {e}' if str(e) else type(e).__name__
            self.rollback(backup, done)
            raise Stop(f'安裝到一半失敗，已自動放回原本的檔案，遊戲維持安裝前的版本。\n原因：{why}') from e
        self.pending.unlink()

    def rollback(self, backup, touched=None):
        """把插件放回備份的樣子。touched 是這次動過的檔案，None 表示上次中斷，整組重新核對。"""
        old = signal.signal(signal.SIGINT, signal.SIG_IGN)
        try:
            m = read_json(Path(backup) / 'backup.json')
            if touched is None:
                folders = set(m['folders']) | set(read_json(self.pending, {}).get('folders', []))
                check_folder(self.addons, folders)
                touched = set(files_in(self.addons, folders)) | set(m['files'])
            bad = []
            for f in sorted(touched, key=lambda f: f.lower().endswith('.toc')):
                p = self.addons / f
                try:
                    if f in m['files']:
                        b = read(Path(backup) / 'AddOns' / f)
                        if not p.is_file() or _retry(read, p) != b:
                            put(p, b)
                    elif p.is_file():
                        drop(p, self.addons)
                except OSError as e:
                    bad.append(f'{f}（{e.strerror or e}）')
            if bad:
                raise Stop('有檔案沒辦法放回去，請關掉佔用它的程式後再執行一次，工具會先把它們復原：\n  '
                           + '\n  '.join(bad) + f'\n備份在 {backup}')
            self.pending.unlink(missing_ok=True)
        finally:
            signal.signal(signal.SIGINT, old)
