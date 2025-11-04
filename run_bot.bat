@echo off
setlocal EnableDelayedExpansion
title TopstepX Renko-Stoch Trading Bot
color 1F

echo =============================================================
echo      TopstepX Renko-Stoch Trading Bot
echo =============================================================
echo.

cd /d "%~dp0"
echo Current directory: %CD%
echo.

:: -----------------------------------------------------------------------------
:: 1. Ensure Python exists and install requirements
:: -----------------------------------------------------------------------------
echo [SETUP] Checking Python and dependencies...
python --version >nul 2>&1 || (
    echo [ERROR] Python not found. Please install Python 3.10+ and try again.
    pause
    exit /b 1
)

if not exist venv (
    echo [SETUP] Creating Python virtual environment...
    python -m venv venv
)
call venv\Scripts\activate.bat

echo [SETUP] Installing requirements (if missing)...
python -m pip install --upgrade pip >nul
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Failed to install Python dependencies.
    pause
    exit /b 1
)

:: -----------------------------------------------------------------------------
:: 2. Retrieve JWT token using TokenManager
:: -----------------------------------------------------------------------------
echo.
echo [AUTH] Retrieving ProjectX JWT token...

del jwt_output.txt >nul 2>&1
python get_jwt.py > jwt_output.txt 2>&1

set /p JWT_TOKEN=<jwt_output.txt
if "%JWT_TOKEN%"=="" (
    echo [ERROR] JWT token retrieval failed!
    echo --- Output from get_jwt.py ---
    type jwt_output.txt
    echo ------------------------------
    pause
    exit /b 1
)

:: Check if JWT_TOKEN starts with "ERROR"
echo %JWT_TOKEN% | findstr /B "ERROR" >nul
if not errorlevel 1 (
    echo [ERROR] Authentication failed!
    echo --- Output from get_jwt.py ---
    type jwt_output.txt
    echo ------------------------------
    pause
    exit /b 1
)

echo [OK] JWT token retrieved.
echo.

:: -----------------------------------------------------------------------------
:: 3. Compile and run Java Market Feed
:: -----------------------------------------------------------------------------
echo [JAVA] Compiling Market Data Feed...
cd java_feed
if not exist build mkdir build

:: Clean previous build
del /q build\*.class >nul 2>&1
del /q build\com\projectx\*.class >nul 2>&1

:: Compile with correct paths - files are in src/main/java/com/projectx/
javac -cp "lib/*" -d build src/main/java/com/projectx/ProjectXFeed.java src/main/java/com/projectx/FeedBridge.java
if errorlevel 1 (
    echo [ERROR] Java compilation failed.
    echo.
    echo Checking Java files location...
    if exist "src\main\java\com\projectx\ProjectXFeed.java" (
        echo [OK] ProjectXFeed.java found
    ) else (
        echo [ERROR] ProjectXFeed.java not found at expected location
    )
    if exist "src\main\java\com\projectx\FeedBridge.java" (
        echo [OK] FeedBridge.java found
    ) else (
        echo [ERROR] FeedBridge.java not found at expected location
    )
    echo.
    echo Please verify:
    echo 1. Java JDK 11+ is installed
    echo 2. All JAR files are in java_feed\lib\
    echo 3. Java source files are in java_feed\src\main\java\com\projectx\
    pause
    exit /b 1
)

echo [JAVA] Launching ProjectXFeed...
start "JavaFeed" cmd /c "java -cp build;lib/* com.projectx.ProjectXFeed %JWT_TOKEN%"
cd ..

echo [JAVA] Waiting for ProjectXFeed to open port 5678...
set /a attempt=0
:wait_for_feed
set /a attempt+=1
if !attempt! gtr 20 (
    echo [ERROR] Feed not started after 60s.
    echo.
    echo Check the JavaFeed window for errors.
    pause
    exit /b 1
)
timeout /t 3 >nul
netstat -ano | find "5678" >nul
if errorlevel 1 (
    echo [Attempt !attempt!/20] Feed not ready yet...
    goto wait_for_feed
)
echo [OK] Java feed running on port 5678.
echo.

:: -----------------------------------------------------------------------------
:: 4. Run Python trading bot
:: -----------------------------------------------------------------------------
echo =============================================================
echo  Starting Renko Stoch Bot...
echo =============================================================
echo (Press CTRL+C to stop)
echo.

python main.py
if errorlevel 1 (
    echo [ERROR] Bot crashed unexpectedly.
    pause
    exit /b 1
)

echo [DONE] Trading bot stopped cleanly.
pause
exit /b 0