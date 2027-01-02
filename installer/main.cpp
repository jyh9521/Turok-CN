// The window. It is drawn like the game's title screen: storm sky, jungle, dark panel, carved menu text.
#include "core.h"
#include "icons.h"
#include "resource.h"
#include "version.h"
#include <windowsx.h>
#include <objidl.h>
#include <shellapi.h>
#include <shlobj.h>
#include <shlwapi.h>
#include <gdiplus.h>
#include <algorithm>
#include <functional>
#include <memory>

using namespace Gdiplus;

namespace {

const float WIDTH = 960, HEIGHT = 600;
const RectF PANEL(220, 222, 520, 322);
const wchar_t TITLE[] = L"恐龙猎人 简体中文汉化";
const wchar_t SITE[] = L"https://github.com/jyh9521/Turok-CN";

struct Link {
    const wchar_t *name, *address;
    const Curve* icon;
    int count;
};
const Link LINKS[] = {{L"作者博客", L"https://blog.blfy.cc/", ICON_BLOG, ARRAYSIZE(ICON_BLOG)},
                      {L"哔哩哔哩", L"https://space.bilibili.com/10119", ICON_BILIBILI, ARRAYSIZE(ICON_BILIBILI)}};

struct Item {
    std::wstring text;
    std::function<void()> action;
    bool enabled = true;
};

HWND window;
float scale = 1;
std::wstring game;
State state = State::NoGame;

bool Gog() { return EditionOf(game) == Edition::Gog; }
std::wstring heading, body;  // shown instead of the folder and its state
std::vector<Item> items;
int chosen = 0, corner = 0;  // corner: 1 minimise, 2 close, 3 blog, 4 bilibili
bool busy = false, elevated = false;
std::unique_ptr<Bitmap> scene, backdrop, logo;
std::unique_ptr<PrivateFontCollection> fonts;
std::unique_ptr<FontFamily> carved, plain;
Bytes font_data;

void ShowHome();

std::unique_ptr<Bitmap> Load(const Bytes& data) {
    IStream* stream = SHCreateMemStream(data.data(), static_cast<UINT>(data.size()));
    std::unique_ptr<Bitmap> out(Bitmap::FromStream(stream));
    if (stream) stream->Release();
    return out;
}

// ---- drawing ----

void Setup(Graphics& g) {
    g.SetSmoothingMode(SmoothingModeAntiAlias);
    g.SetInterpolationMode(InterpolationModeHighQualityBicubic);
    g.SetPixelOffsetMode(PixelOffsetModeHighQuality);
    g.SetTextRenderingHint(TextRenderingHintAntiAlias);
    g.ScaleTransform(scale, scale);
}

void BuildScene() {
    int w = static_cast<int>(WIDTH * scale + .5f), h = static_cast<int>(HEIGHT * scale + .5f);
    scene.reset(new Bitmap(w, h, PixelFormat32bppPARGB));
    Graphics g(scene.get());
    Setup(g);
    ImageAttributes edge;
    edge.SetWrapMode(WrapModeTileFlipXY);
    if (backdrop)
        g.DrawImage(backdrop.get(), RectF(0, 0, WIDTH, HEIGHT), 0, 0, static_cast<REAL>(backdrop->GetWidth()),
                    static_cast<REAL>(backdrop->GetHeight()), UnitPixel, &edge);
    if (logo) {
        float lw = 480, lh = lw * logo->GetHeight() / logo->GetWidth();
        g.DrawImage(logo.get(), RectF((WIDTH - lw) / 2, 20, lw, lh));
    }
    SolidBrush dark(Color(178, 8, 6, 12));
    Pen rim(Color(230, 0, 0, 0), 2);
    g.FillRectangle(&dark, PANEL);
    g.DrawRectangle(&rim, PANEL);
    Pen frame(Color(255, 12, 4, 18), 2);
    g.DrawRectangle(&frame, RectF(0, 0, WIDTH, HEIGHT));
}

// menu lettering of the game: pale stone with a dark rim
void Carved(Graphics& g, const std::wstring& text, float size, const RectF& box, bool lit, bool enabled = true) {
    StringFormat format(StringFormat::GenericTypographic());
    format.SetAlignment(StringAlignmentCenter);
    format.SetLineAlignment(StringAlignmentCenter);
    GraphicsPath path;
    path.AddString(text.c_str(), -1, carved.get(), FontStyleRegular, size, box, &format);
    Pen rim(Color(enabled ? 235 : 130, 10, 8, 6), size * .16f);
    rim.SetLineJoin(LineJoinRound);
    g.DrawPath(&rim, &path);
    float top = box.Y + box.Height / 2 - size * .52f;
    Color high = lit ? Color(255, 255, 250, 214) : Color(255, 222, 216, 178);
    Color low = lit ? Color(255, 214, 184, 84) : Color(255, 134, 126, 84);
    if (!enabled) high = Color(255, 104, 100, 98), low = Color(255, 70, 67, 66);
    LinearGradientBrush fill(PointF(0, top), PointF(0, top + size * 1.08f), high, low);
    fill.SetWrapMode(WrapModeTileFlipXY);
    g.FillPath(&fill, &path);
}

void Plain(Graphics& g, const std::wstring& text, float size, const RectF& box, Color color, bool one_line,
           StringAlignment align = StringAlignmentCenter) {
    Font font(plain.get(), size, FontStyleRegular, UnitPixel);
    StringFormat format;
    format.SetAlignment(align);
    if (one_line) {
        format.SetFormatFlags(StringFormatFlagsNoWrap);
        format.SetTrimming(StringTrimmingEllipsisPath);
    }
    SolidBrush brush(color);
    g.DrawString(text.c_str(), -1, &font, box, &format, &brush);
}

float RowHeight() { return 37; }
RectF Row(int i) {
    float top = PANEL.GetBottom() - 14 - RowHeight() * static_cast<float>(items.size());
    return RectF(PANEL.X, top + RowHeight() * i, PANEL.Width, RowHeight());
}
RectF Corner(int i) {
    if (i <= 2) return RectF(WIDTH - 118 + 38.f * i, 8, 32, 32);
    return RectF(WIDTH - 258 + 50.f * i, HEIGHT - 58, 42, 42);
}
int CornerAt(PointF p) {
    for (int i = 1; i <= 4; i++)
        if (Corner(i).Contains(p)) return i;
    return 0;
}

void Rounded(GraphicsPath& path, const RectF& r, float d) {
    path.AddArc(r.X, r.Y, d, d, 180, 90);
    path.AddArc(r.GetRight() - d, r.Y, d, d, 270, 90);
    path.AddArc(r.GetRight() - d, r.GetBottom() - d, d, d, 0, 90);
    path.AddArc(r.X, r.GetBottom() - d, d, d, 90, 90);
    path.CloseFigure();
}

// a Font Awesome icon on the same dark plate as the menu
void DrawLink(Graphics& g, int i, bool lit) {
    RectF c = Corner(i);
    GraphicsPath plate, icon(FillModeWinding);
    Rounded(plate, c, 14);
    SolidBrush dark(Color(200, 10, 7, 14)), tone(lit ? Color(255, 255, 222, 112) : Color(255, 226, 220, 184));
    Pen rim(lit ? Color(255, 255, 222, 112) : Color(255, 116, 104, 84), 1.6f);
    g.FillPath(&dark, &plate);
    g.DrawPath(&rim, &plate);
    const Link& link = LINKS[i - 3];
    const float size = 24, unit = size / ICON_BOX, x = c.X + (c.Width - size) / 2, y = c.Y + (c.Height - size) / 2;
    for (int k = 0; k < link.count; k++) {
        const Curve& v = link.icon[k];
        if (v.first) icon.StartFigure();
        icon.AddBezier(x + v.p[0] * unit, y + v.p[1] * unit, x + v.p[2] * unit, y + v.p[3] * unit, x + v.p[4] * unit,
                       y + v.p[5] * unit, x + v.p[6] * unit, y + v.p[7] * unit);
        if (v.last) icon.CloseFigure();
    }
    g.FillPath(&tone, &icon);
    if (lit) Carved(g, LINKS[i - 3].name, 18, RectF(WIDTH - 122, c.Y - 30, 120, 26), true);
}

std::wstring StateText(Color& color) {
    const Color good(255, 176, 226, 48), warn(255, 255, 196, 72), calm(255, 232, 226, 206);
    color = calm;
    switch (state) {
    case State::NoGame: color = warn; return L"没有找到游戏，请选择游戏目录";
    case State::Original: return L"版本相符，可以安装";
    case State::Leftover: color = warn; return L"主程序已变回原版，请重新安装";
    case State::Installed: color = good; return L"汉化已安装";
    case State::Older: color = warn; return L"已装有其他版本的汉化，可以更新";
    case State::NoBackup: color = warn; return L"已装有汉化，但找不到原版备份";
    case State::Unsupported: color = warn; return Gog() ? L"版本不符，GOG 版只支持 3.2.1299" : L"版本不符，Steam 版只支持 21138995";
    }
    return {};
}

void Draw(HDC target) {
    if (!scene) BuildScene();
    Bitmap frame(scene->GetWidth(), scene->GetHeight(), PixelFormat32bppPARGB);
    {
        Graphics g(&frame);
        g.DrawImage(scene.get(), 0, 0, scene->GetWidth(), scene->GetHeight());
        Setup(g);

        if (heading.empty()) {
            Color color;
            std::wstring text = StateText(color);
            Plain(g, game.empty() ? L"未选择游戏目录" : game, 14, RectF(PANEL.X + 20, PANEL.Y + 20, PANEL.Width - 40, 22),
                  Color(255, 206, 198, 214), true);
            Plain(g, text, 18, RectF(PANEL.X + 20, PANEL.Y + 46, PANEL.Width - 40, 28), color, false);
        } else {
            Carved(g, heading, 32, RectF(PANEL.X, PANEL.Y + 14, PANEL.Width, 44), true);
            Plain(g, body, 16, RectF(PANEL.X + 34, PANEL.Y + 68, PANEL.Width - 68, 140), Color(255, 232, 226, 206), false);
        }

        for (int i = 0; i < static_cast<int>(items.size()); i++) {
            RectF row = Row(i);
            bool lit = i == chosen && items[i].enabled;
            if (lit) {
                LinearGradientBrush bar(RectF(row.X, row.Y, row.Width, row.Height), Color(0, 0, 0, 0), Color(0, 0, 0, 0),
                                        LinearGradientModeHorizontal);
                Color colors[] = {Color(0, 214, 160, 110), Color(120, 214, 160, 110), Color(0, 214, 160, 110)};
                REAL stops[] = {0, .5f, 1};
                bar.SetInterpolationColors(colors, stops, 3);
                g.FillRectangle(&bar, RectF(row.X + 2, row.Y + 3, row.Width - 4, row.Height - 6));
            }
            Carved(g, items[i].text, 26, row, lit, items[i].enabled);
        }

        Plain(g, L"版本 " VERSION L"　非官方爱好者汉化，游戏及素材的权利归原权利人所有", 12.5f,
              RectF(20, HEIGHT - 32, WIDTH - 40, 20), Color(255, 236, 230, 240), false);

        for (int i = 1; i <= 2; i++) {
            RectF c = Corner(i);
            Pen dark(Color(220, 10, 4, 14), 6), pale(corner == i ? Color(255, 255, 214, 96) : Color(255, 226, 218, 230), 2.4f);
            for (Pen* p : {&dark, &pale}) {
                p->SetStartCap(LineCapRound);
                p->SetEndCap(LineCapRound);
                if (i == 1) g.DrawLine(p, c.X + 9, c.Y + 21, c.X + 23, c.Y + 21);
                else {
                    g.DrawLine(p, c.X + 9, c.Y + 9, c.X + 23, c.Y + 23);
                    g.DrawLine(p, c.X + 23, c.Y + 9, c.X + 9, c.Y + 23);
                }
            }
        }
        for (int i = 3; i <= 4; i++) DrawLink(g, i, corner == i);
    }
    Graphics(target).DrawImage(&frame, 0, 0, frame.GetWidth(), frame.GetHeight());
}

void Repaint(bool now = false) {
    InvalidateRect(window, nullptr, FALSE);
    if (now) UpdateWindow(window);
}

// ---- pages ----

void Select(int start, int step) {
    int n = static_cast<int>(items.size());
    for (int i = 0; i < n; i++) {
        int at = ((start + step * i) % n + n) % n;
        if (items[at].enabled) {
            chosen = at;
            return;
        }
    }
}

void Page(const std::wstring& title, const std::wstring& text, std::vector<Item> list) {
    heading = title;
    body = text;
    items = std::move(list);
    Select(0, 1);
    SetWindowTextW(window, title.empty() ? TITLE : (std::wstring(TITLE) + L"：" + title).c_str());
    Repaint();
}

void Quit() { DestroyWindow(window); }
void Play() {
    if (Launch(window, game)) Quit();
}

void Elevate() {
    wchar_t self[MAX_PATH * 2];
    GetModuleFileNameW(nullptr, self, ARRAYSIZE(self));
    std::wstring args = L"--elevated --game \"" + game + L"\"";
    if (reinterpret_cast<INT_PTR>(ShellExecuteW(window, L"runas", self, args.c_str(), nullptr, SW_SHOWNORMAL)) > 32) Quit();
}

std::wstring Explain(const Outcome& o) {
    switch (o.result) {
    case Result::Ok: return {};
    case Result::Running: return L"游戏正在运行，或者文件被其他程序占用。\n请关闭游戏后再试。";
    case Result::Denied:
        return elevated ? L"系统不允许修改游戏文件。请检查杀毒软件是否拦截，或游戏目录是否有写入权限。"
                        : L"没有权限修改游戏目录。\n可以用管理员身份重新打开安装器再试。";
    case Result::Unsupported: return L"这个主程序不是支持的版本，没有做任何改动。";
    case Result::NoBackup:
        return Gog() ? L"找不到完好的原版备份，没有做任何改动。\n请先在 GOG GALAXY 里验证并修复游戏，或者重新安装游戏，再重新运行安装器。"
                     : L"找不到完好的原版备份，没有做任何改动。\n请先在 Steam 里打开游戏属性，在“已安装文件”中验证游戏文件的完整性，再重新运行安装器。";
    case Result::Failed: break;
    }
    return L"文件写入失败，游戏仍保持原来的状态。\n请检查磁盘空间。错误代码 " + std::to_wstring(o.error);
}

void Run(bool install) {
    Page(install ? L"正在安装" : L"正在还原", L"请稍候", {});
    busy = true;
    Repaint(true);
    Outcome o = install ? Install(game) : Restore(game);
    state = Inspect(game);
    busy = false;
    if (o.result != Result::Ok) {
        std::vector<Item> list;
        if (o.result == Result::Denied && !elevated) list.push_back({L"以管理员身份重新打开", Elevate});
        else list.push_back({L"再试一次", [install] { Run(install); }});
        list.push_back({L"返回", ShowHome});
        Page(install ? L"安装没有完成" : L"还原没有完成", Explain(o), list);
    } else if (install) {
        Page(L"安装完成",
             L"游戏语言请保持 English，它在菜单里会显示为“简体中文”。\n原版主程序已经备份，随时可以用这个安装器还原。",
             {{L"开始游戏", Play}, {L"返回", ShowHome}, {L"退出", Quit}});
    } else if (state == State::Original) {
        Page(L"还原完成", L"汉化已移除，游戏恢复为原版。存档没有改动。", {{L"返回", ShowHome}, {L"退出", Quit}});
    } else {
        Page(L"汉化资源已移除", L"当前主程序不是支持的版本，所以没有替换它。\n如果游戏不正常，请在 Steam 或 GOG GALAXY 里验证游戏文件。",
             {{L"返回", ShowHome}, {L"退出", Quit}});
    }
}

void Choose() {
    IFileOpenDialog* dialog = nullptr;
    if (FAILED(CoCreateInstance(CLSID_FileOpenDialog, nullptr, CLSCTX_ALL, IID_PPV_ARGS(&dialog)))) return;
    DWORD options = 0;
    dialog->GetOptions(&options);
    dialog->SetOptions(options | FOS_PICKFOLDERS | FOS_FORCEFILESYSTEM);
    dialog->SetTitle(L"选择《恐龙猎人》的游戏目录（里面有 game.kpf）");
    IShellItem* item = nullptr;
    wchar_t* path = nullptr;
    if (SUCCEEDED(dialog->Show(window)) && SUCCEEDED(dialog->GetResult(&item)) &&
        SUCCEEDED(item->GetDisplayName(SIGDN_FILESYSPATH, &path))) {
        std::wstring picked(path);
        while (!picked.empty() && picked.back() == L'\\') picked.pop_back();
        if (IsGame(picked)) {
            game = picked;
            ShowHome();
        } else {
            Page(L"不是游戏目录", L"选中的文件夹里没有找到 game.kpf 和游戏主程序。\nSteam 版：右键点击游戏，选“管理”，再选“浏览本地文件”。GOG 版：默认在 C:\\GOG Games\\Turok。",
                 {{L"重新选择", Choose}, {L"返回", ShowHome}});
        }
    }
    CoTaskMemFree(path);
    if (item) item->Release();
    dialog->Release();
}

void ShowHome() {
    state = Inspect(game);
    bool can_install = state == State::Original || state == State::Leftover || state == State::Older;
    bool can_restore = state == State::Installed || state == State::Older || state == State::Leftover;
    Page(L"", L"",
         {{state == State::Older ? L"更新汉化" : state == State::Installed ? L"汉化已安装" : L"安装汉化", [] { Run(true); }, can_install},
          {L"还原原版", [] { Run(false); }, can_restore},
          {L"开始游戏", Play, state == State::Installed},
          {L"选择游戏目录", Choose},
          {L"退出", Quit}});
    if (state == State::Installed) Select(2, 1);
}

// ---- window ----

float FitScale(UINT dpi, HMONITOR monitor) {
    MONITORINFO info = {sizeof info};
    GetMonitorInfoW(monitor, &info);
    float w = static_cast<float>(info.rcWork.right - info.rcWork.left), h = static_cast<float>(info.rcWork.bottom - info.rcWork.top);
    return (std::min)({dpi / 96.f, w * .96f / WIDTH, h * .96f / HEIGHT});
}

void Place(HMONITOR monitor) {
    MONITORINFO info = {sizeof info};
    GetMonitorInfoW(monitor, &info);
    int w = static_cast<int>(WIDTH * scale + .5f), h = static_cast<int>(HEIGHT * scale + .5f);
    scene.reset();
    SetWindowPos(window, nullptr, (info.rcWork.left + info.rcWork.right - w) / 2, (info.rcWork.top + info.rcWork.bottom - h) / 2,
                 w, h, SWP_NOZORDER | SWP_NOACTIVATE);
}

int Hit(PointF p) {
    for (int i = 0; i < static_cast<int>(items.size()); i++)
        if (Row(i).Contains(p)) return i;
    return -1;
}

LRESULT CALLBACK Procedure(HWND w, UINT message, WPARAM wp, LPARAM lp) {
    PointF at(GET_X_LPARAM(lp) / scale, GET_Y_LPARAM(lp) / scale);
    switch (message) {
    case WM_ERASEBKGND: return 1;
    case WM_PAINT: {
        PAINTSTRUCT ps;
        Draw(BeginPaint(w, &ps));
        EndPaint(w, &ps);
        return 0;
    }
    case WM_NCHITTEST: {
        POINT p = {GET_X_LPARAM(lp), GET_Y_LPARAM(lp)};
        ScreenToClient(w, &p);
        PointF c(p.x / scale, p.y / scale);
        if (Hit(c) >= 0 || CornerAt(c)) return HTCLIENT;
        return HTCAPTION;
    }
    case WM_NCMOUSEMOVE:
        if (corner) corner = 0, Repaint();
        break;
    case WM_NCLBUTTONDBLCLK: return 0;
    case WM_MOUSEMOVE: {
        int hit = Hit(at), over = CornerAt(at);
        bool change = over != corner;
        corner = over;
        if (hit >= 0 && items[hit].enabled && hit != chosen) chosen = hit, change = true;
        if (change) Repaint();
        TRACKMOUSEEVENT leave = {sizeof leave, TME_LEAVE, w, 0};
        TrackMouseEvent(&leave);
        return 0;
    }
    case WM_MOUSELEAVE:
        if (corner) corner = 0, Repaint();
        return 0;
    case WM_SETCURSOR: {
        POINT p;
        GetCursorPos(&p);
        ScreenToClient(w, &p);
        PointF c(p.x / scale, p.y / scale);
        int hit = Hit(c);
        bool hand = (hit >= 0 && items[hit].enabled) || CornerAt(c);
        SetCursor(LoadCursorW(nullptr, hand ? IDC_HAND : IDC_ARROW));
        return TRUE;
    }
    case WM_LBUTTONUP: {
        if (busy) return 0;
        int over = CornerAt(at);
        if (over == 1) ShowWindow(w, SW_MINIMIZE);
        else if (over == 2) Quit();
        else if (over) ShellExecuteW(w, L"open", LINKS[over - 3].address, nullptr, nullptr, SW_SHOWNORMAL);
        else {
            int hit = Hit(at);
            if (hit >= 0 && items[hit].enabled) {
                auto action = items[hit].action;  // the action replaces the list
                action();
            }
        }
        return 0;
    }
    case WM_KEYDOWN:
        if (busy) return 0;
        if (wp == VK_DOWN || (wp == VK_TAB && GetKeyState(VK_SHIFT) >= 0)) Select(chosen + 1, 1), Repaint();
        else if (wp == VK_UP || wp == VK_TAB) Select(chosen - 1, -1), Repaint();
        else if (wp == VK_RETURN || wp == VK_SPACE) {
            if (chosen < static_cast<int>(items.size()) && items[chosen].enabled) {
                auto action = items[chosen].action;
                action();
            }
        } else if (wp == VK_ESCAPE) {
            if (heading.empty()) Quit();
            else ShowHome();
        } else if (wp == VK_F1) ShellExecuteW(w, L"open", SITE, nullptr, nullptr, SW_SHOWNORMAL);
        return 0;
    case WM_DPICHANGED: {
        HMONITOR monitor = MonitorFromWindow(w, MONITOR_DEFAULTTONEAREST);
        scale = FitScale(HIWORD(wp), monitor);
        Place(monitor);
        Repaint();
        return 0;
    }
    case WM_CLOSE:
        if (!busy) Quit();
        return 0;
    case WM_DESTROY: PostQuitMessage(0); return 0;
    }
    return DefWindowProcW(w, message, wp, lp);
}

}  // namespace

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE, PWSTR, int show) {
    int count = 0, quiet = 0;  // quiet: 1 install, 2 restore
    wchar_t** args = CommandLineToArgvW(GetCommandLineW(), &count);
    for (int i = 1; i < count; i++) {
        std::wstring a = args[i];
        if (a == L"--game" && i + 1 < count) game = args[++i];
        else if (a == L"--elevated") elevated = true;
        else if (a == L"--install") quiet = 1;
        else if (a == L"--restore") quiet = 2;
    }
    LocalFree(args);
    if (game.empty()) game = FindGame(quiet == 2);
    if (quiet) return static_cast<int>((quiet == 1 ? Install(game) : Restore(game)).result);

    if (FAILED(CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE))) return 1;
    ULONG_PTR token;
    GdiplusStartupInput input;
    GdiplusStartup(&token, &input, nullptr);
    {
        backdrop = Load(Resource(IDR_BACKDROP));
        logo = Load(ZipEntry(Resource(IDR_PACKAGE), "textures/special/turok_logo2.png"));
        font_data = Resource(IDR_FONT);
        fonts.reset(new PrivateFontCollection);
        fonts->AddMemoryFont(font_data.data(), static_cast<INT>(font_data.size()));
        carved.reset(new FontFamily);
        int found = 0;
        fonts->GetFamilies(1, carved.get(), &found);
        plain.reset(new FontFamily(L"Microsoft YaHei UI"));
        if (!plain->IsAvailable()) plain.reset(FontFamily::GenericSansSerif()->Clone());
        if (!found) carved.reset(plain->Clone());

        WNDCLASSEXW wc = {sizeof wc};
        wc.lpfnWndProc = Procedure;
        wc.hInstance = instance;
        wc.lpszClassName = L"TurokCNSetup";
        wc.hIcon = LoadIconW(instance, MAKEINTRESOURCEW(IDI_MAIN));
        wc.hIconSm = static_cast<HICON>(LoadImageW(instance, MAKEINTRESOURCEW(IDI_MAIN), IMAGE_ICON, GetSystemMetrics(SM_CXSMICON),
                                                   GetSystemMetrics(SM_CYSMICON), 0));
        RegisterClassExW(&wc);
        POINT cursor = {};
        GetCursorPos(&cursor);
        HMONITOR monitor = MonitorFromPoint(cursor, MONITOR_DEFAULTTOPRIMARY);
        MONITORINFO info = {sizeof info};
        GetMonitorInfoW(monitor, &info);
        window = CreateWindowExW(WS_EX_APPWINDOW, wc.lpszClassName, TITLE, WS_POPUP | WS_SYSMENU | WS_MINIMIZEBOX,
                                 info.rcWork.left, info.rcWork.top, 100, 100, nullptr, nullptr, instance, nullptr);
        if (window) {
            scale = FitScale(GetDpiForWindow(window), monitor);
            Place(monitor);
            ShowHome();
            ShowWindow(window, show);
            SetForegroundWindow(window);
            MSG m;
            while (GetMessageW(&m, nullptr, 0, 0) > 0) {
                TranslateMessage(&m);
                DispatchMessageW(&m);
            }
        }
        scene.reset(), backdrop.reset(), logo.reset(), carved.reset(), plain.reset(), fonts.reset();
    }
    GdiplusShutdown(token);
    CoUninitialize();
    return 0;
}
