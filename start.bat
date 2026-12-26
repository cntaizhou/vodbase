@echo off
setlocal
cd /d "%~dp0"

set "ROOT=%~dp0"
set "TEMP=%ROOT%runtime\tmp"
set "TMP=%ROOT%runtime\tmp"
set "PIP_CACHE_DIR=%ROOT%runtime\pip-cache"
set "npm_config_cache=%ROOT%runtime\npm-cache"
set "PYTHONUTF8=1"
set "QIANMU_ROOT=%ROOT%"

if not exist "%ROOT%runtime\tmp" mkdir "%ROOT%runtime\tmp"
if not exist "%ROOT%logs" mkdir "%ROOT%logs"
if not exist "%ROOT%data" mkdir "%ROOT%data"
if not exist "%ROOT%projects" mkdir "%ROOT%projects"
if not exist "%ROOT%outputs" mkdir "%ROOT%outputs"
if not exist "%ROOT%watermarks" mkdir "%ROOT%watermarks"

where node >nul 2>nul
if errorlevel 1 (
  echo 未找到 Node.js，请先安装 Node 22 或更高版本。
  pause
  exit /b 1
)
where python >nul 2>nul
if errorlevel 1 (
  echo 未找到 Python，请先安装 Python 3.11 或更高版本。
  pause
  exit /b 1
)
where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo 未找到 FFmpeg，请先安装 FFmpeg 7 或更高版本。
  pause
  exit /b 1
)

if not exist "%ROOT%.venv\Scripts\python.exe" (
  echo 正在创建 Python 虚拟环境...
  python -m venv "%ROOT%.venv"
)
"%ROOT%.venv\Scripts\python.exe" -m pip install -q -r "%ROOT%requirements.txt"
if errorlevel 1 (
  echo Python 依赖安装失败。
  pause
  exit /b 1
)
"%ROOT%.venv\Scripts\python.exe" -m pip install -q -r "%ROOT%requirements-jianying.txt"
if errorlevel 1 (
  echo 剪映草稿依赖没有装上。原来的成片导出仍可使用。
)

if not exist "%ROOT%app\web\node_modules" (
  echo 正在安装前端依赖...
  pushd "%ROOT%app\web"
  call npm install
  if errorlevel 1 (
    echo 前端依赖安装失败。
    popd
    pause
    exit /b 1
  )
  popd
)

echo 正在构建前端...
pushd "%ROOT%app\web"
call npm run build
if errorlevel 1 (
  echo 前端构建失败。
  popd
  pause
  exit /b 1
)
popd

echo 正在启动千幕...
start "" "http://127.0.0.1:8765"
"%ROOT%.venv\Scripts\python.exe" -m app.server
endlocal
