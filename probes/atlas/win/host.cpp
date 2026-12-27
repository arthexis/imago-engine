// Native x64 display host. All scene semantics and navigation stay in view.blood.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <windowsx.h>
#include <cstdint>
#include <cstdio>
#include <fcntl.h>
#include <filesystem>
#include <fstream>
#include <io.h>
#include <string>
#include <type_traits>
#include <vector>

using Draw = int64_t (*)(const uint8_t *, size_t);
#ifdef CHECK_ABI
#include "atlas.h"
static_assert(std::is_same_v<Draw, decltype(&imago_draw)>);
#endif

constexpr int width = 1140, height = 820;
static HWND window;
static HDC canvas;
static int mx, my;
static const wchar_t *keys;
static bool failed;

static COLORREF color(int64_t rgb) {
    return RGB(rgb >> 16, rgb >> 8, rgb);
}

extern "C" __declspec(dllexport) void atlas_rect(
    int64_t x, int64_t y, int64_t w, int64_t h, int64_t rgb, int64_t line) {
    RECT r{LONG(x), LONG(y), LONG(x+w), LONG(y+h)};
    HBRUSH brush = CreateSolidBrush(color(rgb));
    if (!line) {
        if (!FillRect(canvas, &r, brush)) failed = true;
    } else {
        for (int n = 0; n < line && !IsRectEmpty(&r); ++n) {
            FrameRect(canvas, &r, brush);
            InflateRect(&r, -1, -1);
        }
    }
    DeleteObject(brush);
}

extern "C" __declspec(dllexport) void atlas_text(
    int64_t x, int64_t y, int64_t size, int64_t rgb, const uint8_t *ptr, size_t len) {
    if (len == 0) return;
    std::wstring text(len, L' ');
    int count = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS,
        reinterpret_cast<const char *>(ptr), int(len), text.data(), int(len));
    HFONT font = CreateFontW(-int(size), 0, 0, 0, FW_NORMAL, FALSE, FALSE, FALSE,
        DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS, ANTIALIASED_QUALITY,
        DEFAULT_PITCH, L"Segoe UI");
    auto old = SelectObject(canvas, font);
    SetTextColor(canvas, color(rgb));
    if (!font || !count || !TextOutW(canvas, int(x), int(y), text.data(), count)) failed = true;
    SelectObject(canvas, old);
    DeleteObject(font);
}

extern "C" __declspec(dllexport) int64_t atlas_x() { return mx; }
extern "C" __declspec(dllexport) int64_t atlas_y() { return my; }

static LRESULT CALLBACK process(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    if (msg == WM_PAINT) {
        PAINTSTRUCT ps;
        auto dc = BeginPaint(hwnd, &ps);
        if (!BitBlt(dc, 0, 0, width, height, canvas, 0, 0, SRCCOPY)) failed = true;
        EndPaint(hwnd, &ps);
        return 0;
    }
    if (msg == WM_DESTROY) {
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(hwnd, msg, wp, lp);
}

extern "C" __declspec(dllexport) int64_t atlas_event() {
    if (failed) return 0;
    if (keys) {
        if (!*keys) return 0;
        wchar_t key = *keys++;
        return key == L'@' ? 1 : key;
    }
    InvalidateRect(window, nullptr, FALSE);
    UpdateWindow(window);
    MSG msg{};
    for (;;) {
        int rc = GetMessageW(&msg, nullptr, 0, 0);
        if (rc < 0) failed = true;
        if (rc <= 0) return 0;
        if (msg.message == WM_LBUTTONDOWN) {
            mx = GET_X_LPARAM(msg.lParam);
            my = GET_Y_LPARAM(msg.lParam);
            return 1;
        }
        if (msg.message == WM_MOUSEWHEEL)
            return GET_WHEEL_DELTA_WPARAM(msg.wParam) > 0 ? '+' : '-';
        if (msg.message == WM_KEYDOWN) {
            switch (msg.wParam) {
            case VK_ESCAPE: return 0;
            case VK_TAB: return 9;
            case VK_OEM_4: return '[';
            case VK_OEM_6: return ']';
            case VK_ADD: case VK_OEM_PLUS: return '+';
            case VK_SUBTRACT: case VK_OEM_MINUS: return '-';
            }
            if (msg.wParam >= 'A' && msg.wParam <= 'Z') return msg.wParam + 32;
        }
        DispatchMessageW(&msg);
    }
}

static bool point_arg(const wchar_t *arg, int limit, int &out) {
    wchar_t *end;
    long value = wcstol(arg, &end, 10);
    if (arg == end || *end || value < 0 || value >= limit) return false;
    out = int(value);
    return true;
}

int wmain(int argc, wchar_t **argv) {
    bool smoke = argc == 3 && std::wstring(argv[2]) == L"--window-smoke";
    if (!smoke && argc != 2) {
        if ((argc != 4 && argc != 6) || std::wstring(argv[2]) != L"--capture") return 2;
        keys = argv[3];
        if (wcslen(keys) > 128 || (wcschr(keys, L'@') != nullptr) != (argc == 6)) return 2;
        if (argc == 6 && (!point_arg(argv[4], width, mx) || !point_arg(argv[5], height, my))) return 2;
    }
    std::ifstream input(argv[1], std::ios::binary | std::ios::ate);
    auto size = input.tellg();
    if (size <= 0 || size > 2 * 1024 * 1024) return 2;
    std::vector<uint8_t> bytes(static_cast<size_t>(size));
    if (!input.seekg(0).read(reinterpret_cast<char *>(bytes.data()), size)) return 2;
    wchar_t path[32768];
    DWORD n = GetModuleFileNameW(nullptr, path, 32768);
    if (!n || n >= 32768) return 3;
    auto dll = std::filesystem::path(path).parent_path() / L"atlas.dll";
    HMODULE module = LoadLibraryExW(dll.c_str(), nullptr,
        LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32);
    if (!module) {
        std::fprintf(stderr, "Cannot load atlas.dll (%lu)\n", GetLastError());
        return 3;
    }
    auto draw = reinterpret_cast<Draw>(GetProcAddress(module, "imago_draw"));
    if (!draw) return 3;
    BITMAPINFO info{};
    auto &header = info.bmiHeader;
    header.biSize = sizeof(header);
    header.biWidth = width;
    header.biHeight = -height;
    header.biPlanes = 1;
    header.biBitCount = 32;
    header.biSizeImage = width * height * 4;
    canvas = CreateCompatibleDC(nullptr);
    void *pixels = nullptr;
    HBITMAP bitmap = CreateDIBSection(canvas, &info, DIB_RGB_COLORS, &pixels, nullptr, 0);
    if (!canvas || !bitmap) return 3;
    auto old = SelectObject(canvas, bitmap);
    SetBkMode(canvas, TRANSPARENT);
    SetTextAlign(canvas, TA_BASELINE);
    if (!keys) {
        WNDCLASSW wc{};
        wc.lpfnWndProc = process;
        wc.hInstance = GetModuleHandleW(nullptr);
        wc.lpszClassName = L"ImagoAtlas";
        wc.hCursor = LoadCursorW(nullptr, IDC_ARROW);
        DWORD style = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX;
        RECT bounds{0,0,width,height};
        if (!RegisterClassW(&wc) || !AdjustWindowRect(&bounds, style, FALSE)) return 3;
        window = CreateWindowW(wc.lpszClassName, L"Imago / Atlas", style, CW_USEDEFAULT,
            CW_USEDEFAULT, bounds.right-bounds.left, bounds.bottom-bounds.top,
            nullptr, nullptr, wc.hInstance, nullptr);
        if (!window) return 3;
        ShowWindow(window, SW_SHOW);
        if (smoke) {
            if (!PostMessageW(window, WM_LBUTTONDOWN, MK_LBUTTON, MAKELPARAM(280,548))) return 3;
            for (int key : {VK_OEM_6, VK_OEM_6, VK_ADD, VK_TAB, VK_ESCAPE})
                if (!PostMessageW(window, WM_KEYDOWN, key, 0)) return 3;
        }
    }
    auto revision = draw(bytes.data(), bytes.size());
    if (revision <= 0 || (smoke && revision != 12)) failed = true;
    if (!failed && keys) {
        GdiFlush();
        BITMAPFILEHEADER file{};
        file.bfType = 0x4d42;
        file.bfOffBits = sizeof(file) + sizeof(header);
        file.bfSize = file.bfOffBits + header.biSizeImage;
        if (_setmode(_fileno(stdout), _O_BINARY) == -1 ||
            !fwrite(&file, sizeof(file), 1, stdout) || !fwrite(&header, sizeof(header), 1, stdout) ||
            !fwrite(pixels, header.biSizeImage, 1, stdout) || fflush(stdout)) failed = true;
    }
    std::fprintf(stderr, "revision=%lld\n", static_cast<long long>(revision));
    if (window && IsWindow(window)) DestroyWindow(window);
    SelectObject(canvas, old);
    DeleteObject(bitmap);
    DeleteDC(canvas);
    return failed ? 1 : 0;
}
