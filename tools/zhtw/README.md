# 無限副本手冊繁中分支的更新工具

`zhtw` 分支是作者的 `master` 加上繁中修補，再加上這個資料夾。作者出新版時，執行一個指令就會把修補接到新版上、檢查、備份、裝進遊戲，最後推到自己的 fork。

需要 Windows、PowerShell 7、Git 和 Python 3.12 以上。第一次執行會在 `%LOCALAPPDATA%\DungeonsForever-zhtw` 建立檢查用的 Python 環境，要連網。

## 平常使用

在停在 `zhtw` 的資料夾執行，遊戲可以開著：

```powershell
.\tools\zhtw\update.ps1
```

| 情況 | 指令 |
| --- | --- |
| 作者出新版 | `update.ps1` |
| 只想看看有沒有新版、會不會衝突 | `update.ps1 -Check` |
| CurseForge 蓋掉繁中 | `update.ps1 -Reinstall` |
| 新版有問題，換回上一個 | `update.ps1 -Restore`，再執行一次會換回來 |
| 換回指定的備份 | `update.ps1 -Restore <備份名稱>` |
| 處理衝突或沒過的檢查 | `update.ps1 -Resolve`，改好後再執行一次 |
| 放棄處理 | `update.ps1 -Abort` |

結束時會列出版本、檢查結果、還沒翻譯的文字、備份位置，以及要 `/reload` 還是重開遊戲。已經是最新版時只會說明，不會動遊戲。

結束代碼：0 完成，1 停止或安裝失敗，2 衝突，3 檢查沒過。

## 衝突與沒過的檢查

發生衝突或檢查沒過時，`zhtw`、資料夾、遊戲和 fork 都維持原樣。要處理就：

1. 執行 `update.ps1 -Resolve`。它會留下工作樹並印出位置，列出衝突的檔案。
2. 在工作樹裡改檔案，把衝突標記清掉後存檔。檔案被其中一邊刪除時，用 `git add` 或 `git rm` 決定去留。檢查沒過的直接改，工具會另存成一筆提交。
3. 再執行 `update.ps1 -Resolve`。還有下一處衝突就重複，全部解完會接著檢查、安裝和推送。

解過的衝突由 `git rerere` 記住，下次遇到一樣的會自動套用。

作者把 PR 壓成一筆合併時，修補會從第一筆就衝突。每次都在工作樹執行 `git checkout --ours -- <衝突的檔案>` 採用作者的內容，再執行 `-Resolve`，已經收進去的提交會自動略過。用一般方式合併的會自己處理好。

## 它會做什麼

- **事前檢查。** 資料夾停在 `zhtw`、沒有未提交的內容、沒有做到一半的 rebase、找得到遊戲。任何一項不符就停下。
- **rebase。** 在暫時的工作樹進行，檢查通過才移動 `zhtw`。指到同一批提交的其他分支不會跟著動。
- **檢查。** 衝突標記、Lua 5.1 語法、`.toc` 指到的檔案、繁中文字的缺字方框與 U+2027 與 HTML 符號，再用假的客戶端載入三種語言、開遍主插件各頁，確認簡中和英文的畫面與存檔和作者原版相同、繁中沒有多出錯誤。同樣的內容檢查過就不重跑模擬。
- **未翻譯清單。** 靜態比對，只是提醒。比對名稱用、不會顯示的字串也會列進來。完整清單在 `%LOCALAPPDATA%\DungeonsForever-zhtw\untranslated.txt`；同資料夾的 `visible.txt` 是模擬開過的畫面上真的還看得到的簡體，先處理這份。
- **安裝。** 先備份，再用複製寫入整組插件資料夾。換行格式以外沒有差異的檔案不重寫。作者刪掉或改名的檔案會移除；`Bindings.xml` 和從沒進過 repo 的檔案會保留，快捷鍵和程式對不上時會提醒。中途失敗會自動放回，被強制中斷的話下次執行會先復原。
- **備份。** 在 `%LOCALAPPDATA%\DungeonsForever-zhtw\backups`，只留最近 5 份，只清理自己建立的。
- **推送。** 只推 `fork` 的 `zhtw`，用 `--force-with-lease`。fork 有這台電腦沒有的提交、提交用了真實信箱，或 `fork` 指到作者的 repo，都不會推。推送失敗不影響安裝，下次執行會補推。

只碰名稱是 `DungeonsForever…`、`DF_…` 而且出現在 repo 裡的插件資料夾，不碰存檔、角色設定和其他插件。

## 設定

遊戲位置從 Battle.net 的安裝紀錄自動找。找不到或有好幾個時，用 `-AddOns "<…\_forever_\Interface\AddOns>"` 指定一次，之後會記住。設定、備份和工作樹都在 `%LOCALAPPDATA%\DungeonsForever-zhtw`，不進 repo。

需要的遠端：`origin` 是作者的 repo，`fork` 是自己的 fork。

## 改這個工具

| 檔案 | 內容 |
| --- | --- |
| `update.ps1` | 指令入口，準備 Python 環境 |
| `zhtw.py` | 流程：事前檢查、rebase、檢查、安裝、推送 |
| `game.py` | 找遊戲、備份、寫入、自動放回 |
| `checks.py` | 靜態檢查 |
| `words.py` | 未翻譯清單 |
| `sim/` | 假的客戶端（`mock.lua`）、開遍各頁的腳本（`crawl.lua`）和比對 |
| `test.py` | 沙盒測試 |

改完執行測試。它會在暫存資料夾建立假的作者 repo、fork 和遊戲副本，真正的遊戲只讀不寫：

```powershell
python -X utf8 tools\zhtw\test.py <暫存資料夾> [情境…]
```

出現「模擬環境跟不上作者的新版」時，代表作者用了 `mock.lua` 還沒有的遊戲功能，或 `crawl.lua` 呼叫的函式改名了，補上就好。
