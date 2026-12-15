@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\san-sang" (
  echo Lan dau chay, dang cai dat, doi vai phut...
  py -3 -m venv .venv || goto loi
  ".venv\Scripts\python.exe" -m pip install -q -r requirements.txt || goto loi
  echo ok> ".venv\san-sang"
)
:lap
echo.
set "LINK="
set /p "LINK=Dan link video roi Enter (de trong de thoat): "
if not defined LINK exit /b 0
set "LINK=%LINK:"=%"
".venv\Scripts\python.exe" doc_video.py --copy "%LINK%"
goto lap
:loi
echo Cai dat bi loi. Kiem tra da cai Python 3.10 tro len chua: https://www.python.org/downloads/
pause
exit /b 1
