// Included by the libretro build after the FluidSynth and PhysFS declarations.
#pragma once
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>

namespace imago_sf {
// FluidSynth tries its host loaders if ours rejects a bank. On Linux this
// prefix cannot be traversed as a directory. Only our callback removes it.
constexpr char prefix[] = "/dev/null/";

inline void *open(const char *filename)
{
    if (std::strncmp(filename, prefix, sizeof(prefix) - 1) != 0)
        return nullptr;
    auto path = mkxp_retro::fs->normalize(filename + sizeof(prefix) - 1, false, true, "/Game");
    return PHYSFS_openRead(path.c_str());
}

inline int read(void *buf, fluid_long_long_t count, void *handle)
{
    auto file = static_cast<PHYSFS_File *>(handle);
    auto pos = PHYSFS_tell(file);
    if (pos < 0 || count < 0 || count > PHYSFS_fileLength(file) - pos)
        return FLUID_FAILED;
    return PHYSFS_readBytes(file, buf, count) == count ? FLUID_OK : FLUID_FAILED;
}

inline int seek(void *handle, fluid_long_long_t offset, int origin)
{
    auto file = static_cast<PHYSFS_File *>(handle);
    auto end = PHYSFS_fileLength(file);
    auto base = origin == SEEK_SET ? 0 : origin == SEEK_CUR ? PHYSFS_tell(file) :
                origin == SEEK_END ? end : -1;
    if (end < 0 || base < 0 || offset < -base || offset > end - base)
        return FLUID_FAILED;
    return PHYSFS_seek(file, base + offset) ? FLUID_OK : FLUID_FAILED;
}

inline fluid_long_long_t tell(void *handle)
{
    return PHYSFS_tell(static_cast<PHYSFS_File *>(handle));
}

inline int close(void *handle)
{
    return PHYSFS_close(static_cast<PHYSFS_File *>(handle)) ? FLUID_OK : FLUID_FAILED;
}

inline void load(fluid_synth_t *syn, fluid_settings_t *settings, const std::string &bank)
{
    if (bank.empty())
        return;
    auto loader = new_fluid_defsfloader(settings);
    if (!loader)
        return;
    if (fluid_sfloader_set_callbacks(loader, open, read, seek, tell, close) != FLUID_OK) {
        delete_fluid_sfloader(loader);
        return;
    }
    fluid_synth_add_sfloader(syn, loader);
    fluid.synth_sfload(syn, (prefix + bank).c_str(), 1);
}
}
