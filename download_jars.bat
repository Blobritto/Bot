@echo off
setlocal EnableDelayedExpansion
title Download Correct SignalR JAR Files
color 0A

echo ================================================================
echo   Downloading Correct JAR Files for SignalR 5.0
echo ================================================================
echo.

:: Navigate to java_feed/lib
cd /d "%~dp0"
if not exist "java_feed" (
    echo ERROR: java_feed folder not found!
    echo Please run this script from your bot root directory.
    pause
    exit /b 1
)

cd java_feed
if not exist "lib" mkdir lib
cd lib

echo Current directory: %CD%
echo.

:: Backup existing files
echo [STEP 1] Backing up existing JAR files...
if exist "lib_backup" rmdir /s /q lib_backup
mkdir lib_backup
if exist "*.jar" (
    copy *.jar lib_backup\ >nul 2>&1
    echo    Backup created in lib_backup\
) else (
    echo    No existing JAR files to backup
)
echo.

:: Remove incompatible versions
echo [STEP 2] Removing incompatible SignalR and RxJava versions...
if exist "signalr-6.0.0.jar" (
    del signalr-6.0.0.jar
    echo    Removed: signalr-6.0.0.jar
)
if exist "signalr-6.0.jar" (
    del signalr-6.0.jar
    echo    Removed: signalr-6.0.jar
)
if exist "rxjava-3.1.8.jar" (
    del rxjava-3.1.8.jar
    echo    Removed: rxjava-3.1.8.jar
)
if exist "rxjava-3.*.jar" (
    del rxjava-3.*.jar
    echo    Removed: rxjava-3.x.jar
)
echo.

:: Download SignalR 5.0.0
echo [STEP 3] Downloading SignalR 5.0.0...
powershell -Command "& {[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri 'https://repo1.maven.org/maven2/com/microsoft/signalr/signalr/5.0.0/signalr-5.0.0.jar' -OutFile 'signalr-5.0.0.jar' -UseBasicParsing}"
if exist "signalr-5.0.0.jar" (
    echo    SUCCESS: Downloaded signalr-5.0.0.jar
) else (
    echo    ERROR: Failed to download signalr-5.0.0.jar
)
echo.

:: Download RxJava 2.2.21
echo [STEP 4] Downloading RxJava 2.2.21...
powershell -Command "& {[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri 'https://repo1.maven.org/maven2/io/reactivex/rxjava2/rxjava/2.2.21/rxjava-2.2.21.jar' -OutFile 'rxjava-2.2.21.jar' -UseBasicParsing}"
if exist "rxjava-2.2.21.jar" (
    echo    SUCCESS: Downloaded rxjava-2.2.21.jar
) else (
    echo    ERROR: Failed to download rxjava-2.2.21.jar
)
echo.

:: Download remaining libraries if missing
echo [STEP 5] Checking for other required libraries...

if not exist "reactive-streams-1.0.4.jar" (
    echo    Downloading reactive-streams-1.0.4.jar...
    powershell -Command "& {[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri 'https://repo1.maven.org/maven2/org/reactivestreams/reactive-streams/1.0.4/reactive-streams-1.0.4.jar' -OutFile 'reactive-streams-1.0.4.jar' -UseBasicParsing}"
) else (
    echo    OK: reactive-streams-1.0.4.jar already exists
)

if not exist "gson-2.10.1.jar" (
    echo    Downloading gson-2.10.1.jar...
    powershell -Command "& {[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri 'https://repo1.maven.org/maven2/com/google/code/gson/gson/2.10.1/gson-2.10.1.jar' -OutFile 'gson-2.10.1.jar' -UseBasicParsing}"
) else (
    echo    OK: gson-2.10.1.jar already exists
)

if not exist "okhttp-4.9.3.jar" (
    echo    Downloading okhttp-4.9.3.jar...
    powershell -Command "& {[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri 'https://repo1.maven.org/maven2/com/squareup/okhttp3/okhttp/4.9.3/okhttp-4.9.3.jar' -OutFile 'okhttp-4.9.3.jar' -UseBasicParsing}"
) else (
    echo    OK: okhttp-4.9.3.jar already exists
)

if not exist "okio-2.10.0.jar" (
    echo    Downloading okio-2.10.0.jar...
    powershell -Command "& {[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri 'https://repo1.maven.org/maven2/com/squareup/okio/okio/2.10.0/okio-2.10.0.jar' -OutFile 'okio-2.10.0.jar' -UseBasicParsing}"
) else (
    echo    OK: okio-2.10.0.jar already exists
)

if not exist "kotlin-stdlib-1.6.10.jar" (
    echo    Downloading kotlin-stdlib-1.6.10.jar...
    powershell -Command "& {[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri 'https://repo1.maven.org/maven2/org/jetbrains/kotlin/kotlin-stdlib/1.6.10/kotlin-stdlib-1.6.10.jar' -OutFile 'kotlin-stdlib-1.6.10.jar' -UseBasicParsing}"
) else (
    echo    OK: kotlin-stdlib-1.6.10.jar already exists
)

if not exist "slf4j-api-1.7.36.jar" (
    echo    Downloading slf4j-api-1.7.36.jar...
    powershell -Command "& {[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri 'https://repo1.maven.org/maven2/org/slf4j/slf4j-api/1.7.36/slf4j-api-1.7.36.jar' -OutFile 'slf4j-api-1.7.36.jar' -UseBasicParsing}"
) else (
    echo    OK: slf4j-api-1.7.36.jar already exists
)

if not exist "slf4j-simple-1.7.36.jar" (
    echo    Downloading slf4j-simple-1.7.36.jar...
    powershell -Command "& {[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri 'https://repo1.maven.org/maven2/org/slf4j/slf4j-simple/1.7.36/slf4j-simple-1.7.36.jar' -OutFile 'slf4j-simple-1.7.36.jar' -UseBasicParsing}"
) else (
    echo    OK: slf4j-simple-1.7.36.jar already exists
)

echo.
echo ================================================================
echo   Verifying Downloaded Files
echo ================================================================
echo.

set JAR_COUNT=0
set MISSING_JARS=

if exist "signalr-5.0.0.jar" (
    echo [OK] signalr-5.0.0.jar
    set /a JAR_COUNT+=1
) else (
    echo [MISSING] signalr-5.0.0.jar
    set MISSING_JARS=!MISSING_JARS! signalr-5.0.0.jar
)

if exist "rxjava-2.2.21.jar" (
    echo [OK] rxjava-2.2.21.jar
    set /a JAR_COUNT+=1
) else (
    echo [MISSING] rxjava-2.2.21.jar
    set MISSING_JARS=!MISSING_JARS! rxjava-2.2.21.jar
)

if exist "reactive-streams-1.0.4.jar" (
    echo [OK] reactive-streams-1.0.4.jar
    set /a JAR_COUNT+=1
) else (
    echo [MISSING] reactive-streams-1.0.4.jar
    set MISSING_JARS=!MISSING_JARS! reactive-streams-1.0.4.jar
)

if exist "gson-2.10.1.jar" (
    echo [OK] gson-2.10.1.jar
    set /a JAR_COUNT+=1
) else (
    echo [MISSING] gson-2.10.1.jar
    set MISSING_JARS=!MISSING_JARS! gson-2.10.1.jar
)

if exist "okhttp-4.9.3.jar" (
    echo [OK] okhttp-4.9.3.jar
    set /a JAR_COUNT+=1
) else (
    echo [MISSING] okhttp-4.9.3.jar
    set MISSING_JARS=!MISSING_JARS! okhttp-4.9.3.jar
)

if exist "okio-2.10.0.jar" (
    echo [OK] okio-2.10.0.jar
    set /a JAR_COUNT+=1
) else (
    echo [MISSING] okio-2.10.0.jar
    set MISSING_JARS=!MISSING_JARS! okio-2.10.0.jar
)

if exist "kotlin-stdlib-1.6.10.jar" (
    echo [OK] kotlin-stdlib-1.6.10.jar
    set /a JAR_COUNT+=1
) else (
    echo [MISSING] kotlin-stdlib-1.6.10.jar
    set MISSING_JARS=!MISSING_JARS! kotlin-stdlib-1.6.10.jar
)

if exist "slf4j-api-1.7.36.jar" (
    echo [OK] slf4j-api-1.7.36.jar
    set /a JAR_COUNT+=1
) else (
    echo [MISSING] slf4j-api-1.7.36.jar
    set MISSING_JARS=!MISSING_JARS! slf4j-api-1.7.36.jar
)

if exist "slf4j-simple-1.7.36.jar" (
    echo [OK] slf4j-simple-1.7.36.jar
    set /a JAR_COUNT+=1
) else (
    echo [MISSING] slf4j-simple-1.7.36.jar
    set MISSING_JARS=!MISSING_JARS! slf4j-simple-1.7.36.jar
)

echo.
echo ================================================================
echo   Download Summary
echo ================================================================
echo.
echo Total JAR files found: %JAR_COUNT% / 9
echo.

if %JAR_COUNT% EQU 9 (
    echo [SUCCESS] All 9 required JAR files are present!
    echo.
    echo You can now compile and run the bot.
    echo Next steps:
    echo   1. Run: python get_jwt.py
    echo   2. Run: run_bot.bat
    echo.
) else (
    echo [WARNING] Missing %MISSING_JARS%
    echo.
    echo Please download missing files manually from:
    echo https://repo1.maven.org/maven2/
    echo.
    echo Or check your internet connection and run this script again.
    echo.
)

echo Backup of old files: %CD%\lib_backup\
echo.

pause
exit /b 0