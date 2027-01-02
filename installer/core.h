// Finding the game, checking it and changing its files. No user interface here.
#pragma once
#include <windows.h>
#include <string>
#include <vector>

using Bytes = std::vector<BYTE>;

enum class State {
    NoGame,       // no folder chosen, or the folder does not hold the game
    Original,     // supported original
    Leftover,     // original program, but the package is still there (Steam replaced the program)
    Installed,    // this version is installed
    Older,        // another version of the translation, or an incomplete one
    NoBackup,     // translated program without a usable backup
    Unsupported,  // some other program
};

enum class Result { Ok, Running, Denied, Unsupported, NoBackup, Failed };

enum class Edition { Steam, Gog };

struct Outcome {
    Result result = Result::Ok;
    DWORD error = 0;
};

Bytes Resource(int id);
// with both editions on the computer: the one that still can be installed, or for "installed" the one that is
std::wstring FindGame(bool installed = false);
bool IsGame(const std::wstring& folder);
Edition EditionOf(const std::wstring& folder);
bool Launch(HWND window, const std::wstring& folder);
State Inspect(const std::wstring& folder);
Outcome Install(const std::wstring& folder);
Outcome Restore(const std::wstring& folder);
Bytes ZipEntry(const Bytes& zip, const std::string& name);
