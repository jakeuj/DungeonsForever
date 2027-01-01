#Requires -Version 7
<#
.SYNOPSIS
無限副本手冊繁中分支的更新工具。

.DESCRIPTION
不加參數：抓作者最新版，把繁中修補接上去，檢查、備份、裝進遊戲，再推到 fork。
詳細說明見同資料夾的 README.md。

.PARAMETER Check
只檢查有沒有新版、接上去會不會衝突，不改分支、資料夾、遊戲和 fork。
.PARAMETER Reinstall
不抓更新，把目前的 zhtw 重新裝進遊戲。CurseForge 蓋掉繁中時用。
.PARAMETER Restore
把遊戲裡的插件換回上一個備份，可以接備份名稱指定其中一份。
.PARAMETER Resolve
留下有衝突或檢查沒過的工作樹；改好後再執行一次就會繼續。
.PARAMETER Abort
放棄處理到一半的更新。
.PARAMETER AddOns
遊戲的 _forever_\Interface\AddOns。平常會自動找，指定過就會記住。
#>
[CmdletBinding(DefaultParameterSetName = 'update')]
param(
    [Parameter(ParameterSetName = 'check', Mandatory)][switch]$Check,
    [Parameter(ParameterSetName = 'reinstall', Mandatory)][switch]$Reinstall,
    [Parameter(ParameterSetName = 'restore', Mandatory)][switch]$Restore,
    [Parameter(ParameterSetName = 'restore', Position = 0)][string]$Backup,
    [Parameter(ParameterSetName = 'resolve', Mandatory)][switch]$Resolve,
    [Parameter(ParameterSetName = 'abort', Mandatory)][switch]$Abort,
    [string]$AddOns
)

$ErrorActionPreference = 'Stop'
$root = $env:DF_ZHTW_HOME ? $env:DF_ZHTW_HOME : (Join-Path $env:LOCALAPPDATA 'DungeonsForever-zhtw')
$venv = Join-Path $root 'venv'
$python = Join-Path $venv 'Scripts\python.exe'
$need = Join-Path $PSScriptRoot 'requirements.txt'
$stamp = Join-Path $venv 'requirements.txt'

function Test-Env {
    if (-not (Test-Path $python) -or -not (Test-Path $stamp)) { return $false }
    if (Compare-Object (Get-Content $stamp) (Get-Content $need)) { return $false }
    & $python -I -c 'import lupa.lua51, opencc' 2>$null
    return $LASTEXITCODE -eq 0
}

function Install-Env {
    Write-Host '第一次執行或需要的套件變了，準備檢查用的 Python 環境…'
    $base = foreach ($c in @('py', '-3'), @('python')) {
        if (Get-Command $c[0] -ErrorAction Ignore) {
            $exe = & $c[0] @($c | Select-Object -Skip 1) -I -c 'import sys; print(sys.executable if sys.version_info >= (3, 12) else "")' 2>$null
            if ($LASTEXITCODE -eq 0 -and $exe) { $exe; break }
        }
    }
    if (-not $base) { return }
    & $base -m venv --clear $venv | Out-Host
    if ($LASTEXITCODE -eq 0) { & $python -m pip install --quiet --disable-pip-version-check --only-binary=:all: -r $need | Out-Host }
    if ($LASTEXITCODE -eq 0) { Copy-Item $need $stamp }
}

$params = @($PSCmdlet.ParameterSetName)
if ($AddOns) { $params += '--addons', $AddOns }
if ($Backup) { $params += '--backup', $Backup }
$encoding = [Console]::OutputEncoding
$env:PYTHONUTF8 = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
$code = 1
try {
    [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
    # 檢查要用 Lua 5.1 和簡繁對照表，裝在自己的 Python 環境，不動系統的 Python
    if (-not (Test-Env)) { Install-Env }
    if (Test-Env) {
        & $python (Join-Path $PSScriptRoot 'zhtw.py') @params
        $code = $LASTEXITCODE
    } else {
        Write-Host '停止：檢查用的 Python 環境沒有準備好，什麼都沒有變。需要 Python 3.12 以上，第一次執行要連網。'
    }
} finally {
    [Console]::OutputEncoding = $encoding
    Remove-Item Env:PYTHONUTF8, Env:PYTHONDONTWRITEBYTECODE -ErrorAction Ignore
}
exit $code
