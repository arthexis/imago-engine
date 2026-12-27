// Linux host for Blood. No model, world database, network or wall clock.
#include "atlas.h"
#include <SDL2/SDL.h>
#include <cairo/cairo.h>
#include <cstdio>
#include <cstring>
#include <charconv>
#include <fstream>
#include <string>
#include <vector>

static constexpr int width = 1140, height = 820;
static cairo_t *ctx;
static SDL_Renderer *renderer;
static SDL_Texture *texture;
static const char *keys;
static int mx, my;
static bool failed;

static void color(int64_t rgb) {
    cairo_set_source_rgb(ctx, ((rgb >> 16) & 255) / 255.,
                         ((rgb >> 8) & 255) / 255., (rgb & 255) / 255.);
}

extern "C" void atlas_rect(int64_t x, int64_t y, int64_t w, int64_t h,
                            int64_t rgb, int64_t line) {
    color(rgb);
    cairo_rectangle(ctx, x, y, w, h);
    if (line) {
        cairo_set_line_width(ctx, line);
        cairo_stroke(ctx);
    } else {
        cairo_fill(ctx);
    }
}

extern "C" void atlas_text(int64_t x, int64_t y, int64_t size, int64_t rgb,
                           const uint8_t *ptr, size_t len) {
    const std::string text(reinterpret_cast<const char *>(ptr), len);
    color(rgb);
    cairo_set_font_size(ctx, size);
    cairo_move_to(ctx, x, y);
    cairo_show_text(ctx, text.c_str());
}

extern "C" int64_t atlas_x() { return mx; }
extern "C" int64_t atlas_y() { return my; }

extern "C" int64_t atlas_event() {
    auto surface = cairo_get_target(ctx);
    cairo_surface_flush(surface);
    if (SDL_UpdateTexture(texture, nullptr, cairo_image_surface_get_data(surface),
                          cairo_image_surface_get_stride(surface)) ||
        SDL_RenderCopy(renderer, texture, nullptr, nullptr)) {
        failed = true;
        return 0;
    }
    SDL_RenderPresent(renderer);
    if (keys) {
        if (!*keys) return 0;
        const char key = *keys++;
        return key == '@' ? 1 : key;
    }
    SDL_Event event;
    while (SDL_WaitEvent(&event)) {
        switch (event.type) {
        case SDL_QUIT: return 0;
        case SDL_MOUSEBUTTONDOWN:
            mx = event.button.x;
            my = event.button.y;
            return 1;
        case SDL_MOUSEWHEEL: return event.wheel.y > 0 ? '+' : '-';
        case SDL_WINDOWEVENT:
            if (event.window.event == SDL_WINDOWEVENT_EXPOSED) return -1;
            break;
        case SDL_KEYDOWN:
            switch (event.key.keysym.sym) {
            case SDLK_ESCAPE: return 0;
            case SDLK_EQUALS: return '+';
            default: return event.key.keysym.sym;
            }
        }
    }
    failed = true;
    return 0;
}

static bool coordinate(const char *value, int limit, int &out) {
    const char *end = value + std::strlen(value);
    auto result = std::from_chars(value, end, out);
    return result.ec == std::errc{} && result.ptr == end && out >= 0 && out < limit;
}

int main(int argc, char **argv) {
    if (argc != 2 && argc != 4 && argc != 6) {
        std::fprintf(stderr, "usage: atlas TRACE.json [--capture KEYS [X Y] > frame.png]\n");
        return 2;
    }
    if (argc >= 4) {
        if (std::string(argv[2]) != "--capture" || std::strlen(argv[3]) > 128) return 2;
        keys = argv[3];
        if ((std::strchr(keys, '@') != nullptr) != (argc == 6)) return 2;
        if (argc == 6 && (!coordinate(argv[4], width, mx) || !coordinate(argv[5], height, my)))
            return 2;
    }
    std::ifstream input(argv[1], std::ios::binary | std::ios::ate);
    const auto size = input.tellg();
    if (size <= 0 || size > 2 * 1024 * 1024) return 2;
    std::vector<uint8_t> bytes(size);
    if (!input.seekg(0).read(reinterpret_cast<char *>(bytes.data()), size)) return 2;
    if (SDL_Init(SDL_INIT_VIDEO)) return 3;
    auto window = SDL_CreateWindow("Imago / Atlas", SDL_WINDOWPOS_CENTERED,
        SDL_WINDOWPOS_CENTERED, width, height, keys ? SDL_WINDOW_HIDDEN : SDL_WINDOW_SHOWN);
    renderer = window ? SDL_CreateRenderer(window, -1, SDL_RENDERER_SOFTWARE) : nullptr;
    texture = renderer ? SDL_CreateTexture(renderer, SDL_PIXELFORMAT_ARGB8888,
        SDL_TEXTUREACCESS_STREAMING, width, height) : nullptr;
    if (!texture) {
        std::fprintf(stderr, "%s\n", SDL_GetError());
        return 3;
    }
    auto surface = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, width, height);
    ctx = cairo_create(surface);
    cairo_select_font_face(ctx, "DejaVu Sans", CAIRO_FONT_SLANT_NORMAL, CAIRO_FONT_WEIGHT_NORMAL);
    auto revision = imago_draw(bytes.data(), bytes.size());
    failed |= revision <= 0 || cairo_status(ctx) != CAIRO_STATUS_SUCCESS;
    if (!failed && keys) {
        failed = cairo_surface_write_to_png_stream(surface,
            [](void *, const unsigned char *p, unsigned n) {
                return std::fwrite(p, 1, n, stdout) == n ? CAIRO_STATUS_SUCCESS : CAIRO_STATUS_WRITE_ERROR;
            }, nullptr) != CAIRO_STATUS_SUCCESS;
    }
    std::fprintf(stderr, "revision=%lld\n", static_cast<long long>(revision));
    cairo_destroy(ctx);
    cairo_surface_destroy(surface);
    SDL_DestroyTexture(texture);
    SDL_DestroyRenderer(renderer);
    SDL_DestroyWindow(window);
    SDL_Quit();
    return failed ? 1 : 0;
}
