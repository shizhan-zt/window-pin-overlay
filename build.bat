@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0" || exit /b 1
echo 正在打包钉子插件...
python -m PyInstaller --onefile --noconsole --name "钉子插件" --icon "钉子插件_优化版\钉子.ico" --specpath "build" --workpath "build" --distpath "dist" "钉子插件_优化版\钉子插件.pyw"
if errorlevel 1 exit /b 1
echo 打包完成，程序位于 dist\钉子插件.exe
pause
