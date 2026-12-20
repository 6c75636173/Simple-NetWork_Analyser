@echo off
REM Construit dist\NetScope.exe (Windows). Lance d'abord les tests.
python -m venv .venv-build || exit /b 1
call .venv-build\Scripts\activate || exit /b 1
pip install -r requirements.txt -r requirements-dev.txt || exit /b 1
python -m pyflakes app.py tests || exit /b 1
python -m pytest -q || exit /b 1
pyinstaller --clean --noconfirm NetScope.spec || exit /b 1
echo.
echo Termine : dist\NetScope.exe
echo Teste-le avant de publier une release.
