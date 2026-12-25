// Exercise the actual callbacks without a SoundFont, audio device or host file.
#include <cassert>
#include <cstdio>
#include <limits>
#include <string>

using fluid_long_long_t = long long;
constexpr int FLUID_OK = 0, FLUID_FAILED = -1;
struct fluid_settings_t {};
struct fluid_synth_t {};
struct PHYSFS_File { long long pos; } file;

namespace mkxp_retro {
struct Files {
    std::string normalize(const char *path, bool, bool, const char *root) {
        return std::string(root) + "/" + path;
    }
} files, *fs = &files;
}

int opens, closes, loads;
PHYSFS_File *PHYSFS_openRead(const std::string &path) {
    ++opens;
    file.pos = 0;
    return path == "/Game/Audio/custom.sf2" ? &file : nullptr;
}
long long PHYSFS_fileLength(PHYSFS_File *) { return 4; }
long long PHYSFS_tell(PHYSFS_File *f) { return f->pos; }
int PHYSFS_seek(PHYSFS_File *f, long long pos) { f->pos = pos; return 1; }
int PHYSFS_close(PHYSFS_File *) { ++closes; return 1; }
long long PHYSFS_readBytes(PHYSFS_File *f, void *buf, long long n) {
    std::string("test").copy(static_cast<char *>(buf), n, f->pos);
    f->pos += n;
    return n;
}

struct Loader {
    void *(*open)(const char *);
    int (*read)(void *, long long, void *);
    int (*seek)(void *, long long, int);
    long long (*tell)(void *);
    int (*close)(void *);
} loader;
Loader *new_fluid_defsfloader(fluid_settings_t *) { return &loader; }
void delete_fluid_sfloader(Loader *) {}
template<class... Args> int fluid_sfloader_set_callbacks(Loader *l, Args... args) {
    *l = Loader{args...};
    return FLUID_OK;
}
void fluid_synth_add_sfloader(fluid_synth_t *, Loader *) {}
struct Fluid {
    int synth_sfload(fluid_synth_t *, const char *name, int) {
        ++loads;
        assert(std::string(name).find("/dev/null/") == 0);
        auto f = loader.open(name);
        if (!f)
            return FLUID_FAILED;
        char buf[4];
        assert(loader.read(buf, 4, f) == FLUID_OK && std::string(buf, 4) == "test");
        assert(loader.seek(f, -2, SEEK_END) == FLUID_OK && loader.tell(f) == 2);
        assert(loader.seek(f, std::numeric_limits<long long>::max(), SEEK_CUR) == FLUID_FAILED);
        assert(loader.seek(f, -1, SEEK_SET) == FLUID_FAILED);
        assert(loader.read(buf, 3, f) == FLUID_FAILED);
        assert(loader.close(f) == FLUID_OK);
        return 1;
    }
} fluid;

#include "external_sf.h"

int main() {
    imago_sf::load(nullptr, nullptr, "");
    assert(!loads && !opens);
    imago_sf::load(nullptr, nullptr, "GMGSx.sf2");
    assert(loads == 1 && opens == 1 && !closes);
    imago_sf::load(nullptr, nullptr, "Audio/custom.sf2");
    assert(loads == 2 && opens == 2 && closes == 1);
}
