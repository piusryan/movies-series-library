@echo off
setlocal

:: ---------------------------------------------------------------
:: One-click build for the Movies & Series Library desktop app.
:: Double-click this file (or run it from any folder). It produces
:: a single standalone .exe (with movie.ico baked in) in .\dist
:: ---------------------------------------------------------------

title Build Movies and Series Library

:: Project locations (relative to this .bat, so it works anywhere).
:: Strip the trailing backslash from %~dp0 so quoted paths are safe.
set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
set "SRC=%ROOT%\src"
set "ENTRY=%SRC%\movie_app.py"
set "ASSETS=%SRC%\assets"
set "MLLIB=%ROOT%\movie_library"
set "ICON=%ASSETS%\movie.ico"
set "APPNAME=MoviesSeriesLibrary"
set "DIST=%ROOT%\dist"
set "WORK=%ROOT%\build"
set "SPEC=%ROOT%\%APPNAME%.spec"

echo ============================================================
echo   Building %APPNAME%
echo ============================================================
echo.

:: --- 1. Sanity checks -----------------------------------------
if not exist "%ENTRY%" (
    echo [ERROR] Entry script not found: "%ENTRY%"
    goto :fail
)
if not exist "%ICON%" (
    echo [ERROR] Icon not found: "%ICON%"
    goto :fail
)
where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not on PATH. Install Python 3.9+ first.
    goto :fail
)
echo [OK] Sources and icon found.
echo [OK] Using:
python --version

:: --- 2. Install / refresh dependencies ------------------------
echo.
echo [1/4] Installing dependencies (first run may take a moment)...
python -m pip install --disable-pip-version-check --quiet pyinstaller customtkinter pillow python-dotenv requests imageio-ffmpeg
if errorlevel 1 (
    echo [ERROR] Failed to install dependencies.
    goto :fail
)
echo [OK] Dependencies ready.

:: --- 3. Clean previous output ---------------------------------
echo.
echo [2/4] Cleaning previous build...
if exist "%DIST%" rmdir /s /q "%DIST%"
if exist "%WORK%" rmdir /s /q "%WORK%"
if exist "%SPEC%" del /q "%SPEC%"
echo [OK] Clean.

:: --- 4. Package the application -------------------------------
echo.
echo [3/4] Packaging application (this can take a few minutes)...
python -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onefile ^
    --windowed ^
    --name "%APPNAME%" ^
    --icon "%ICON%" ^
    --distpath "%DIST%" ^
    --workpath "%WORK%" ^
    --specpath "%ROOT%" ^
    --collect-all customtkinter ^
    --collect-all imageio_ffmpeg ^
    --hidden-import scanner ^
    --exclude-module torch ^
    --exclude-module tensorflow ^
    --exclude-module keras ^
    --exclude-module matplotlib ^
    --exclude-module pandas ^
    --exclude-module scipy ^
    --exclude-module numpy ^
    --exclude-module sympy ^
    --exclude-module sklearn ^
    --exclude-module skimage ^
    --exclude-module cv2 ^
    --exclude-module IPython ^
    --exclude-module jedi ^
    --exclude-module parso ^
    --add-data "%ASSETS%;assets" ^
    --paths "%SRC%" ^
    --paths "%MLLIB%" ^
    "%ENTRY%"
if errorlevel 1 (
    echo [ERROR] PyInstaller failed to build the executable.
    goto :fail
)

:: --- 5. Verify result -----------------------------------------
echo.
echo [4/4] Verifying output...
if not exist "%DIST%\%APPNAME%.exe" (
    echo [ERROR] Build finished but %APPNAME%.exe was not found.
    goto :fail
)

:: Ship the already-scanned library next to the exe so it opens populated.
if exist "%ROOT%\movie_library\data" (
    xcopy "%ROOT%\movie_library\data" "%DIST%\data" /e /i /y >nul
    echo [OK] Bundled existing library database and covers.
)

echo.
echo ============================================================
echo   BUILD SUCCESSFUL
echo ============================================================
echo   Executable : %DIST%\%APPNAME%.exe
echo   Icon       : %ICON%
echo.
echo   Just double-click the .exe to launch the app.
echo ============================================================
echo.
pause
exit /b 0

:fail
echo.
echo *** Build FAILED. Scroll up for the error message. ***
echo.
pause
exit /b 1
