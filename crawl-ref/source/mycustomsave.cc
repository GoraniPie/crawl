#include "mycustomsave.h"
#include "files.h"
#include "player.h"
#include "level-id.h"
#include <fstream>
#include <string>
#include <cstdio>
#include <glob.h>
#include <vector>
#include <algorithm>

void save_every_20_turns(int num_turns) {
    if (num_turns % 20 != 0)
        return;

    std::string orig_path = get_savedir_filename(you.your_name);
    std::string tmpfs_dir = "/dev/shm/";
    std::string snap_name = you.your_name + "_turn_" + std::to_string(num_turns) + ".cs";
    std::string snap_path = tmpfs_dir + snap_name;

    // save level (map data) + game state to .cs FIRST
    save_level(level_id::current());
    save_game(false);

    // THEN copy the freshly-updated .cs to tmpfs
    std::ifstream src(orig_path, std::ios::binary);
    if (src.is_open()) {
        std::ofstream dst(snap_path, std::ios::binary);
        dst << src.rdbuf();
    }

    // keep maximum 20 snapshots — glob-based cleanup for robustness
    std::string pattern = tmpfs_dir + you.your_name + "_turn_*.cs";
    glob_t glob_result;
    if (glob(pattern.c_str(), 0, nullptr, &glob_result) == 0) {
        if (glob_result.gl_pathc > 20) {
            // sort paths lexicographically (turn numbers are zero-padded? no,
            // but filenames sort correctly for same-length numbers).
            // For safety, collect and sort by turn number.
            std::vector<std::pair<int, std::string>> snaps;
            for (size_t i = 0; i < glob_result.gl_pathc; i++) {
                std::string path = glob_result.gl_pathv[i];
                std::string base = path.substr(path.rfind('/') + 1);
                size_t pos = base.find("_turn_");
                if (pos != std::string::npos) {
                    std::string turn_str = base.substr(pos + 6);
                    turn_str = turn_str.substr(0, turn_str.size() - 3); // remove .cs
                    try {
                        int turn = std::stoi(turn_str);
                        snaps.push_back({turn, path});
                    } catch (...) {}
                }
            }
            std::sort(snaps.begin(), snaps.end());
            // delete oldest snapshots, keep only the newest 20
            int to_delete = (int)snaps.size() - 20;
            for (int i = 0; i < to_delete; i++) {
                std::remove(snaps[i].second.c_str());
            }
        }
        globfree(&glob_result);
    }
}
