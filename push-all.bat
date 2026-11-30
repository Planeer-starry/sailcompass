@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ==========================================
echo   出海罗盘 SailCompass · 双仓推送
echo   GitHub（主仓） + CodeArts Repo（镜像）
echo ==========================================
echo.

echo [1/2] 推送到 GitHub...
git push origin --all
if errorlevel 1 goto :gh_fail
git push origin --tags
echo.

echo [2/2] 推送到 CodeArts（镜像）...
set "GIT_SSH_COMMAND=ssh -o BatchMode=yes -o ConnectTimeout=20"
git push codearts --all
if errorlevel 1 goto :ca_fail
git push codearts --tags
echo.

echo ==========================================
echo   全部推送完成
echo ==========================================
git log --oneline -1
echo.
pause
exit /b 0

:gh_fail
echo.
echo [失败] 推送到 GitHub 出错，请看上面的信息。
pause
exit /b 1

:ca_fail
echo.
echo [失败] 推送到 CodeArts 出错。常见原因：
echo   1. SSH key 未添加或已失效
echo   2. 网络问题
pause
exit /b 1
