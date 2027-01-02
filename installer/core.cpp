#include "core.h"
#include "resource.h"
#include <bcrypt.h>
#include <shellapi.h>
#include <cstring>

namespace {

const wchar_t PACKAGE[] = L"TurokCN.kpf";
const wchar_t TEMP[] = L".turokcn.tmp";
const wchar_t APP_ID[] = L"405820";
const wchar_t GOG_KEY[] = L"SOFTWARE\\WOW6432Node\\GOG.com\\Games\\1444038183";
const size_t HASH = 32;

std::wstring Join(const std::wstring& folder, const std::wstring& name) { return folder + L"\\" + name; }

bool Exists(const std::wstring& path) {
    DWORD a = GetFileAttributesW(path.c_str());
    return a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY);
}

struct Handle {
    HANDLE h;
    explicit Handle(HANDLE handle) : h(handle) {}
    Handle(const Handle&) = delete;
    Handle& operator=(const Handle&) = delete;
    ~Handle() { Close(); }
    bool Ok() const { return h != INVALID_HANDLE_VALUE; }
    void Close() {
        if (Ok()) CloseHandle(h);
        h = INVALID_HANDLE_VALUE;
    }
};

bool Read(const std::wstring& path, Bytes& out) {
    Handle f(CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING,
                         FILE_FLAG_SEQUENTIAL_SCAN, nullptr));
    LARGE_INTEGER size;
    if (!f.Ok() || !GetFileSizeEx(f.h, &size) || size.QuadPart > (256 << 20)) return false;
    out.resize(static_cast<size_t>(size.QuadPart));
    DWORD done = 0;
    return out.empty() || (ReadFile(f.h, out.data(), static_cast<DWORD>(out.size()), &done, nullptr) && done == out.size());
}

Bytes Digest(const Bytes& data) {
    Bytes hash(HASH);
    BCRYPT_ALG_HANDLE alg = nullptr;
    if (BCryptOpenAlgorithmProvider(&alg, BCRYPT_SHA256_ALGORITHM, nullptr, 0) < 0) return {};
    NTSTATUS s = BCryptHash(alg, nullptr, 0, const_cast<PUCHAR>(data.data()), static_cast<ULONG>(data.size()),
                            hash.data(), HASH);
    BCryptCloseAlgorithmProvider(alg, 0);
    return s < 0 ? Bytes() : hash;
}

DWORD U32(const Bytes& b, size_t at) {
    DWORD v = 0;
    if (at + 4 <= b.size()) memcpy(&v, &b[at], 4);
    return v;
}

WORD U16(const Bytes& b, size_t at) {
    WORD v = 0;
    if (at + 2 <= b.size()) memcpy(&v, &b[at], 2);
    return v;
}

// original hash, patched hash, patched size, then (offset, length, bytes) records
struct Delta {
    Bytes raw, original, patched;

    explicit Delta(int id)
        : raw(Resource(id)), original(raw.begin(), raw.begin() + HASH), patched(raw.begin() + HASH, raw.begin() + 2 * HASH) {}

    bool Apply(Bytes& program) const {
        program.resize(U32(raw, 2 * HASH));
        for (size_t at = 2 * HASH + 4; at < raw.size();) {
            size_t where = U32(raw, at), size = U32(raw, at + 4);
            at += 8;
            if (at + size > raw.size() || where + size > program.size()) return false;
            memcpy(&program[where], &raw[at], size);
            at += size;
        }
        return Digest(program) == patched;
    }
};

struct Build {
    const wchar_t *program, *kept;
    Delta delta;
};

const Build& BuildOf(const std::wstring& folder) {
    static const Build steam = {L"sobek_Shipping_Steam_x64.exe", L"sobek_Shipping_Steam_x64.original.exe", Delta(IDR_DELTA_STEAM)};
    static const Build gog = {L"sobek_Shipping_Galaxy_x64.exe", L"sobek_Shipping_Galaxy_x64.original.exe", Delta(IDR_DELTA_GOG)};
    return EditionOf(folder) == Edition::Gog ? gog : steam;
}

// every version of the translation adds a section with this name
bool Translated(const Bytes& program) {
    size_t pe = U32(program, 0x3c);
    size_t table = pe + 24 + U16(program, pe + 20);
    for (int i = 0, n = U16(program, pe + 6); i < n; i++) {
        size_t at = table + 40 * static_cast<size_t>(i);
        if (at + 8 <= program.size() && !memcmp(&program[at], ".cntext\0", 8)) return true;
    }
    return false;
}

struct Look {
    Bytes live, live_hash, package = Resource(IDR_PACKAGE);
    bool original, patched, translated, kept, has_package, same_package = false;

    Look(const std::wstring& folder, const Build& build) {
        Bytes data;
        Read(Join(folder, build.program), live);
        live_hash = Digest(live);
        original = live_hash == build.delta.original;
        patched = live_hash == build.delta.patched;
        translated = patched || Translated(live);
        kept = Read(Join(folder, build.kept), data) && Digest(data) == build.delta.original;
        has_package = Exists(Join(folder, PACKAGE));
        if (has_package) same_package = Read(Join(folder, PACKAGE), data) && data == package;
    }
};

Outcome Fail(DWORD error = GetLastError()) {
    Result r = Result::Failed;
    if (error == ERROR_ACCESS_DENIED) r = Result::Denied;
    if (error == ERROR_SHARING_VIOLATION || error == ERROR_USER_MAPPED_FILE) r = Result::Running;
    return {r, error};
}

// Windows does not let a running program be opened for writing
Outcome CanChange(const std::wstring& path) {
    DWORD a = GetFileAttributesW(path.c_str());
    if (a != INVALID_FILE_ATTRIBUTES && (a & FILE_ATTRIBUTE_READONLY))
        SetFileAttributesW(path.c_str(), a & ~FILE_ATTRIBUTE_READONLY);
    Handle f(CreateFileW(path.c_str(), GENERIC_READ | GENERIC_WRITE | DELETE, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr));
    return f.Ok() ? Outcome() : Fail();
}

Outcome WriteTemp(const std::wstring& path, const Bytes& data) {
    std::wstring temp = path + TEMP;
    DWORD error = 0, done = 0;
    {
        Handle f(CreateFileW(temp.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr));
        if (!f.Ok()) return Fail();
        if (!WriteFile(f.h, data.data(), static_cast<DWORD>(data.size()), &done, nullptr) || done != data.size() ||
            !FlushFileBuffers(f.h))
            error = GetLastError() ? GetLastError() : ERROR_WRITE_FAULT;
    }
    Bytes back;
    if (!error && (!Read(temp, back) || back != data)) error = ERROR_CRC;
    if (!error) return {};
    DeleteFileW(temp.c_str());
    return Fail(error);
}

bool Replace(const std::wstring& path) {
    return MoveFileExW((path + TEMP).c_str(), path.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH);
}

std::wstring Registry(HKEY root, const wchar_t* key, const wchar_t* name) {
    wchar_t text[MAX_PATH * 2];
    DWORD size = sizeof text;
    if (RegGetValueW(root, key, name, RRF_RT_REG_SZ, nullptr, text, &size)) return {};
    return text;
}

std::wstring Wide(const std::string& s) {
    int n = MultiByteToWideChar(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), nullptr, 0);
    std::wstring out(n, 0);
    MultiByteToWideChar(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), &out[0], n);
    return out;
}

// all values of a key in one of Steam's text files
std::vector<std::wstring> SteamValues(const std::wstring& path, const std::string& key) {
    Bytes data;
    std::vector<std::wstring> out;
    if (!Read(path, data)) return out;
    std::string text(data.begin(), data.end()), quoted = "\"" + key + "\"";
    for (size_t at = 0; (at = text.find(quoted, at)) != std::string::npos;) {
        at = text.find('"', at + quoted.size());
        if (at == std::string::npos) break;
        std::string value;
        for (at++; at < text.size() && text[at] != '"'; at++) {
            if (text[at] == '\\' && at + 1 < text.size()) at++;
            value += text[at];
        }
        out.push_back(Wide(value));
    }
    return out;
}

}  // namespace

Bytes Resource(int id) {
    HRSRC found = FindResourceW(nullptr, MAKEINTRESOURCEW(id), RT_RCDATA);
    if (!found) return {};
    auto* data = static_cast<const BYTE*>(LockResource(LoadResource(nullptr, found)));
    return Bytes(data, data + SizeofResource(nullptr, found));
}

Edition EditionOf(const std::wstring& folder) {
    return Exists(Join(folder, L"sobek_Shipping_Galaxy_x64.exe")) ? Edition::Gog : Edition::Steam;
}

bool IsGame(const std::wstring& folder) {
    return !folder.empty() && Exists(Join(folder, L"game.kpf")) && Exists(Join(folder, BuildOf(folder).program));
}

bool Launch(HWND window, const std::wstring& folder) {
    bool gog = EditionOf(folder) == Edition::Gog;
    std::wstring target = gog ? Join(folder, BuildOf(folder).program) : std::wstring(L"steam://rungameid/") + APP_ID;
    return reinterpret_cast<INT_PTR>(ShellExecuteW(window, L"open", target.c_str(), nullptr, gog ? folder.c_str() : nullptr,
                                                   SW_SHOWNORMAL)) > 32;
}

std::wstring FindGame(bool installed) {
    wchar_t self[MAX_PATH * 2] = {};
    GetModuleFileNameW(nullptr, self, ARRAYSIZE(self) - 1);
    std::wstring here(self);
    here.resize(here.find_last_of(L'\\') == std::wstring::npos ? 0 : here.find_last_of(L'\\'));
    if (IsGame(here)) return here;

    std::vector<std::wstring> found, steam = {
        Registry(HKEY_LOCAL_MACHINE, L"SOFTWARE\\WOW6432Node\\Valve\\Steam", L"InstallPath"),
        Registry(HKEY_LOCAL_MACHINE, L"SOFTWARE\\Valve\\Steam", L"InstallPath"),
        Registry(HKEY_CURRENT_USER, L"Software\\Valve\\Steam", L"SteamPath")};
    for (auto& root : steam) {
        if (root.empty() || !found.empty()) continue;
        for (auto& c : root)
            if (c == L'/') c = L'\\';
        std::vector<std::wstring> libraries = SteamValues(root + L"\\steamapps\\libraryfolders.vdf", "path");
        libraries.insert(libraries.begin(), root);
        for (auto& library : libraries) {
            std::wstring apps = library + L"\\steamapps\\";
            std::vector<std::wstring> names = SteamValues(apps + L"appmanifest_" + APP_ID + L".acf", "installdir");
            names.push_back(L"Turok");
            for (auto& name : names)
                if (found.empty() && IsGame(apps + L"common\\" + name)) found.push_back(apps + L"common\\" + name);
        }
    }
    std::wstring gog = Registry(HKEY_LOCAL_MACHINE, GOG_KEY, L"path");
    while (!gog.empty() && gog.back() == L'\\') gog.pop_back();
    if (IsGame(gog)) found.push_back(gog);

    if (found.empty()) return {};
    if (found.size() > 1)
        for (auto& folder : found)
            if ((Inspect(folder) == State::Installed) == installed) return folder;
    return found[0];
}

State Inspect(const std::wstring& folder) {
    if (!IsGame(folder)) return State::NoGame;
    Look now(folder, BuildOf(folder));
    if (now.original) return now.has_package ? State::Leftover : State::Original;
    if (now.patched && now.same_package) return State::Installed;
    if (now.translated) return now.kept || now.patched ? State::Older : State::NoBackup;
    return State::Unsupported;
}

Outcome Install(const std::wstring& folder) {
    if (!IsGame(folder)) return {Result::Unsupported, 0};
    const Build& build = BuildOf(folder);
    std::wstring live = Join(folder, build.program), kept = Join(folder, build.kept), package = Join(folder, PACKAGE);
    Look now(folder, build);
    if (!now.original && !now.translated) return {Result::Unsupported, 0};
    if (!now.original && !now.patched && !now.kept) return {Result::NoBackup, 0};

    Outcome o = CanChange(live);
    if (o.result != Result::Ok) return o;
    if (now.has_package && (o = CanChange(package)).result != Result::Ok) return o;

    if (now.original && !now.kept) {
        o = WriteTemp(kept, now.live);
        if (o.result != Result::Ok) return o;
        if (!Replace(kept)) {
            o = Fail();
            DeleteFileW((kept + TEMP).c_str());
            return o;
        }
    }
    if (!now.patched) {
        Bytes program = now.live;
        if (!now.original && !Read(kept, program)) return Fail();
        if (!build.delta.Apply(program)) return {Result::Unsupported, 0};
        o = WriteTemp(live, program);
    }
    if (o.result == Result::Ok) o = WriteTemp(package, now.package);
    // both files are complete on disk before the first one is put in place
    bool program_done = false;
    if (o.result == Result::Ok) {
        if (!now.patched && !Replace(live)) o = Fail();
        else {
            program_done = !now.patched;
            if (!Replace(package)) o = Fail();
        }
    }
    if (o.result != Result::Ok) {
        DeleteFileW((package + TEMP).c_str());
        if (program_done && WriteTemp(live, now.live).result == Result::Ok) Replace(live);
        DeleteFileW((live + TEMP).c_str());
    }
    return o;
}

Outcome Restore(const std::wstring& folder) {
    if (!IsGame(folder)) return {Result::Unsupported, 0};
    const Build& build = BuildOf(folder);
    std::wstring live = Join(folder, build.program), kept = Join(folder, build.kept), package = Join(folder, PACKAGE);
    Look now(folder, build);
    if (now.translated && !now.kept) return {Result::NoBackup, 0};

    Outcome o = CanChange(live);
    if (o.result != Result::Ok) return o;
    if (now.has_package && (o = CanChange(package)).result != Result::Ok) return o;
    if (now.translated) {
        SetFileAttributesW(kept.c_str(), FILE_ATTRIBUTE_NORMAL);
        if (!MoveFileExW(kept.c_str(), live.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) return Fail();
    } else if (now.original && now.kept) {
        SetFileAttributesW(kept.c_str(), FILE_ATTRIBUTE_NORMAL);
        DeleteFileW(kept.c_str());
    }
    if (now.has_package && !DeleteFileW(package.c_str())) return Fail();
    return {};
}

Bytes ZipEntry(const Bytes& zip, const std::string& name) {
    for (size_t at = 0; U32(zip, at) == 0x04034b50;) {
        size_t size = U32(zip, at + 18), length = U16(zip, at + 26), data = at + 30 + length + U16(zip, at + 28);
        if (data + size > zip.size()) break;
        if (length == name.size() && !memcmp(&zip[at + 30], name.data(), length))
            return Bytes(zip.begin() + data, zip.begin() + data + size);
        at = data + size;
    }
    return {};
}
