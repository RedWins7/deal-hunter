/*
 * Deal Hunter.exe - starts the app.
 *
 * It runs:  <install folder>\python\pythonw.exe  <install folder>\app\main.py
 * and waits. If the app stops with an error, it shows that error in a message
 * box instead of failing silently. The error is also kept in
 * %LOCALAPPDATA%\DealHunter\data\logs\startup-errors.log
 *
 * Built on Linux with:  x86_64-w64-mingw32-gcc -municode -mwindows ...
 */
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#include <windows.h>
#include <shlobj.h>
#include <wchar.h>

static void show_error(const wchar_t *text) {
    MessageBoxW(NULL, text, L"Deal Hunter", MB_OK | MB_ICONERROR);
}

int WINAPI wWinMain(HINSTANCE inst, HINSTANCE prev, LPWSTR args, int show) {
    wchar_t dir[MAX_PATH], python[MAX_PATH], script[MAX_PATH], cmd[3 * MAX_PATH];
    wchar_t logdir[MAX_PATH], logfile[MAX_PATH], local[MAX_PATH];

    /* Folder this exe lives in */
    DWORD n = GetModuleFileNameW(NULL, dir, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) { show_error(L"Could not find the Deal Hunter folder."); return 1; }
    wchar_t *slash = wcsrchr(dir, L'\\');
    if (slash) *slash = 0;

    swprintf(python, MAX_PATH, L"%ls\\python\\pythonw.exe", dir);
    swprintf(script, MAX_PATH, L"%ls\\app\\main.py", dir);
    if (GetFileAttributesW(python) == INVALID_FILE_ATTRIBUTES ||
        GetFileAttributesW(script) == INVALID_FILE_ATTRIBUTES) {
        show_error(L"Some Deal Hunter files are missing.\n\nPlease run DealHunter-Setup.exe again to repair the installation.");
        return 1;
    }

    /* Keep the bundled Python separate from any other Python on this PC */
    SetEnvironmentVariableW(L"PYTHONPATH", NULL);
    SetEnvironmentVariableW(L"PYTHONHOME", NULL);
    SetEnvironmentVariableW(L"PYTHONNOUSERSITE", L"1");
    SetEnvironmentVariableW(L"PYTHONUTF8", L"1");

    /* Startup error log */
    HANDLE log = INVALID_HANDLE_VALUE;
    logfile[0] = 0;
    if (GetEnvironmentVariableW(L"LOCALAPPDATA", local, MAX_PATH) > 0) {
        swprintf(logdir, MAX_PATH, L"%ls\\DealHunter\\data\\logs", local);
        SHCreateDirectoryExW(NULL, logdir, NULL);
        swprintf(logfile, MAX_PATH, L"%ls\\startup-errors.log", logdir);
        SECURITY_ATTRIBUTES sa = { sizeof(sa), NULL, TRUE };
        log = CreateFileW(logfile, GENERIC_WRITE, FILE_SHARE_READ, &sa, CREATE_ALWAYS,
                          FILE_ATTRIBUTE_NORMAL, NULL);
    }

    swprintf(cmd, 3 * MAX_PATH, L"\"%ls\" \"%ls\"", python, script);
    STARTUPINFOW si;
    PROCESS_INFORMATION pi;
    ZeroMemory(&si, sizeof(si));
    ZeroMemory(&pi, sizeof(pi));
    si.cb = sizeof(si);
    if (log != INVALID_HANDLE_VALUE) {
        si.dwFlags = STARTF_USESTDHANDLES;
        si.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
        si.hStdOutput = log;
        si.hStdError = log;
    }
    wchar_t appdir[MAX_PATH];
    swprintf(appdir, MAX_PATH, L"%ls\\app", dir);
    if (!CreateProcessW(python, cmd, NULL, NULL, TRUE, 0, NULL, appdir, &si, &pi)) {
        show_error(L"Deal Hunter could not be started.\n\nPlease run DealHunter-Setup.exe again to repair the installation.");
        return 1;
    }
    WaitForSingleObject(pi.hProcess, INFINITE);
    DWORD code = 0;
    GetExitCodeProcess(pi.hProcess, &code);
    CloseHandle(pi.hProcess);
    CloseHandle(pi.hThread);
    if (log != INVALID_HANDLE_VALUE) CloseHandle(log);

    if (code != 0 && logfile[0]) {
        /* Show the end of the error log */
        char buf[3000] = {0};
        HANDLE f = CreateFileW(logfile, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL,
                               OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
        if (f != INVALID_HANDLE_VALUE) {
            LARGE_INTEGER size;
            DWORD got = 0;
            if (GetFileSizeEx(f, &size) && size.QuadPart > (LONGLONG)sizeof(buf) - 1) {
                LARGE_INTEGER pos;
                pos.QuadPart = size.QuadPart - (sizeof(buf) - 1);
                SetFilePointerEx(f, pos, NULL, FILE_BEGIN);
            }
            ReadFile(f, buf, sizeof(buf) - 1, &got, NULL);
            buf[got] = 0;
            CloseHandle(f);
        }
        wchar_t wbuf[3000];
        MultiByteToWideChar(CP_UTF8, 0, buf, -1, wbuf, 3000);
        wchar_t msg[4000];
        swprintf(msg, 4000,
                 L"Deal Hunter stopped because of a problem (code %lu).\n\n%ls\n\n"
                 L"These details are saved in:\n%ls\nPlease send them to your developer.",
                 code, wbuf[0] ? wbuf : L"(no details were recorded)", logfile);
        show_error(msg);
    }
    return (int)code;
}
