# scripts/setup.ps1 —— 一键安装（Windows PowerShell）
# 步骤：创建 .venv → 安装 backend/requirements.txt → frontend npm ci（失败回退 npm install）→ npm run build
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
Write-Host "[setup] 仓库根: $Root"

$Py = $null
foreach ($candidate in @('python', 'py')) {
    if (Get-Command $candidate -ErrorAction SilentlyContinue) { $Py = $candidate; break }
}
if (-not $Py) { throw '[setup] 错误: 未找到 python，请先安装 Python 3.10+ 并加入 PATH' }

if (-not (Test-Path '.venv')) {
    Write-Host '[setup] 创建虚拟环境 .venv'
    & $Py -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw '[setup] 错误: 创建 .venv 失败' }
}

if (Test-Path '.venv/Scripts/python.exe') { $Vpy = '.venv/Scripts/python.exe' }
elseif (Test-Path '.venv/bin/python') { $Vpy = '.venv/bin/python' }
else { throw '[setup] 错误: .venv 中未找到 python 解释器' }

Write-Host '[setup] 升级 pip'
& $Vpy -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw '[setup] 错误: pip 升级失败' }

Write-Host '[setup] 安装后端依赖 backend/requirements.txt'
& $Vpy -m pip install -r backend/requirements.txt
if ($LASTEXITCODE -ne 0) { throw '[setup] 错误: 安装后端依赖失败' }

if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    throw '[setup] 错误: 未找到 npm，请先安装 Node.js 20+ 并加入 PATH'
}

Push-Location frontend
try {
    if (Test-Path 'package-lock.json') {
        Write-Host '[setup] npm ci'
        npm ci
        if ($LASTEXITCODE -ne 0) {
            Write-Host '[setup] npm ci 失败，回退 npm install'
            npm install
            if ($LASTEXITCODE -ne 0) { throw '[setup] 错误: npm install 失败' }
        }
    } else {
        Write-Host '[setup] npm install'
        npm install
        if ($LASTEXITCODE -ne 0) { throw '[setup] 错误: npm install 失败' }
    }

    Write-Host '[setup] npm run build'
    npm run build
    if ($LASTEXITCODE -ne 0) { throw '[setup] 错误: 前端构建失败' }
} finally {
    Pop-Location
}

Write-Host '[setup] 完成。后端启动示例: .venv\Scripts\python -m uvicorn app.main:app --app-dir backend'
Write-Host '[setup] 前端产物: frontend/dist'