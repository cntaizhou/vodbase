@echo off
setlocal
cd /d "%~dp0"
if exist "runtime\qianmu.pid" (
  set /p PID=<runtime\qianmu.pid
  echo 正在停止千幕，进程 %PID%
  taskkill /PID %PID% /F >nul 2>nul
  del /f /q runtime\qianmu.pid >nul 2>nul
) else (
  echo 没有找到运行中的千幕进程记录。
)
endlocal
