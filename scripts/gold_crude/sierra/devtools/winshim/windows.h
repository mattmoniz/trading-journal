#pragma once
#include <cstdint>
#include <cstddef>
typedef uint32_t DWORD; typedef uint32_t COLORREF; typedef void* HWND; typedef void* HANDLE; typedef void* HINSTANCE; typedef void* HMODULE; typedef void* HDC; typedef void* HBRUSH; typedef void* HPEN; typedef void* HFONT; typedef void* HGDIOBJ; typedef void* HBITMAP; typedef void* HICON; typedef void* HMENU; typedef int BOOL; typedef unsigned char BYTE; typedef unsigned short WORD; typedef long LONG; typedef unsigned int UINT; typedef intptr_t LPARAM; typedef uintptr_t WPARAM; typedef intptr_t LRESULT; typedef char* LPSTR; typedef const char* LPCSTR; typedef void* LPVOID; typedef int64_t LONGLONG; typedef uint64_t ULONGLONG; typedef unsigned __int128 __uint128_shim;
typedef struct { LONG left, top, right, bottom; } RECT; typedef struct { LONG x, y; } POINT; typedef struct { LONG cx, cy; } SIZE; typedef union { struct { DWORD LowPart; LONG HighPart; }; LONGLONG QuadPart; } LARGE_INTEGER;
typedef struct { WORD wYear, wMonth, wDayOfWeek, wDay, wHour, wMinute, wSecond, wMilliseconds; } SYSTEMTIME; typedef struct { DWORD dwLowDateTime, dwHighDateTime; } FILETIME;
typedef struct { DWORD Data1; WORD Data2; WORD Data3; BYTE Data4[8]; } GUID;
#define RGB(r,g,b) ((COLORREF)(((BYTE)(r)|((WORD)((BYTE)(g))<<8))|(((DWORD)(BYTE)(b))<<16)))
#define GetRValue(rgb) ((BYTE)(rgb)) 
#define GetGValue(rgb) ((BYTE)(((WORD)(rgb)) >> 8))
#define GetBValue(rgb) ((BYTE)((rgb)>>16))
#define __stdcall
#define __cdecl
#define WINAPI
#define CALLBACK
#define __declspec(x)
#define MAX_PATH 260
#define TRUE 1
#define FALSE 0
#include <cstring>
#include <cstdlib>
#include <cstdarg>
#include <cstdio>
#include <strings.h>
inline int stricmp(const char*a,const char*b){return strcasecmp(a,b);} inline int _stricmp(const char*a,const char*b){return strcasecmp(a,b);}
inline int strnicmp(const char*a,const char*b,size_t n){return strncasecmp(a,b,n);} inline int _strnicmp(const char*a,const char*b,size_t n){return strncasecmp(a,b,n);}
inline HANDLE GetProcessHeap(){return nullptr;} inline void* HeapAlloc(HANDLE,DWORD,size_t n){return malloc(n);} inline BOOL HeapFree(HANDLE,DWORD,void*p){free(p);return 1;}
inline void* HeapReAlloc(HANDLE,DWORD,void*p,size_t n){return realloc(p,n);}
#define HEAP_ZERO_MEMORY 8
inline int _vscprintf(const char* f, va_list a){va_list b; va_copy(b,a); int n=vsnprintf(nullptr,0,f,b); va_end(b); return n;}
#define FW_NORMAL 400
#define FW_BOLD 700
typedef size_t SIZE_T;
#define DT_TOP 0
#define DT_LEFT 0
#define DT_RIGHT 2
#define DT_CENTER 1
#define DT_VCENTER 4
#define DT_BOTTOM 8
#define DT_NOCLIP 0x100
