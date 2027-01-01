@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Efsun Botu

set "PY=python"
where py >nul 2>nul && set "PY=py -3"
py -V:3.12 --version >nul 2>nul && set "PY=py -V:3.12"
py -3.12 --version >nul 2>nul && set "PY=py -3.12"
py -V:3.13 --version >nul 2>nul && set "PY=py -V:3.13"
py -3.13 --version >nul 2>nul && set "PY=py -3.13"
py -V:3.14 --version >nul 2>nul && set "PY=py -V:3.14"
py -3.14 --version >nul 2>nul && set "PY=py -3.14"
%PY% -c "import sys; sys.exit(0 if sys.version_info < (3,15) else 1)" >nul 2>nul || goto surum
%PY% --version >nul 2>nul || goto pythonyok

if not exist ".venv\kuruldu.txt" (
  if exist ".venv" rmdir /s /q ".venv"
  echo Ilk calistirma: gerekli paketler kuruluyor, birkac dakika surebilir...
  %PY% -m venv .venv || goto hata
  call ".venv\Scripts\activate.bat"
  python -m pip install --upgrade pip
  python -m pip install -r requirements.txt || goto hata
  echo tamam> ".venv\kuruldu.txt"
) else (
  call ".venv\Scripts\activate.bat"
)

rem Pencere acik kalmasin: botu konsolsuz (pythonw) baslatip bu pencereyi kapat
if exist ".venv\Scripts\pythonw.exe" (
  start "" ".venv\Scripts\pythonw.exe" efsun_botu.py
  exit /b 0
)
python efsun_botu.py
if errorlevel 1 pause
exit /b 0

:surum
echo Bu Python surumu cok yeni, okuma paketi henuz desteklemiyor.
echo python.org adresinden Python 3.13 kurup bu dosyayi tekrar calistir.
if exist ".venv" rmdir /s /q ".venv"
pause
exit /b 1

:pythonyok
echo Python bulunamadi. KURULUM.md dosyasindaki 1. adima bak.
pause
exit /b 1

:hata
echo Bir hata oldu. Yukaridaki mesaji kontrol et.
pause
exit /b 1
