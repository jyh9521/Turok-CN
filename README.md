# 《恐龙猎人》简体中文汉化

这是 PC 版《恐龙猎人》（*Turok*，1997 年 *Turok: Dinosaur Hunter* 的重制版）的简体中文补丁工程。补丁由一个资源包和一个修改过的主程序组成。仓库里是工具、译文和文档，做好的安装器在 [Releases](https://github.com/jyh9521/Turok-CN/releases) 下载。使用前需要有正版游戏。

**当前版本：1.0.0。** 译文、字体、图片和程序补丁都已完成，并用脚本在游戏里从新游戏走到了制作人员名单。脚本测试借助了无敌和传送，之后已人工完整通关。脚本看过哪些画面、还剩什么没查，见 [测试](docs/TESTING.md)。

## 安装

安装器是单个 exe，不需要另装任何运行库。可以从 [Releases](https://github.com/jyh9521/Turok-CN/releases) 下载，也可以按下文“从源码构建”自己生成。

1. 关闭游戏，双击 `TurokCN-Setup-<版本号>.exe`。它会自动找到 Steam 或 GOG 里的游戏，找不到时选“选择游戏目录”。两个版本都装了时，先显示还没有汉化的那个。
2. 确认显示“版本相符”，选“安装汉化”。鼠标和方向键、回车都能操作。

启动后语言保持 English，它在菜单里会显示为“简体中文”。补丁替换的是英文文本，选其他语言仍会显示该语言的原文。

安装器把 `TurokCN.kpf` 放进游戏目录，把原来的主程序备份为 `sobek_Shipping_Steam_x64.original.exe`（GOG 版是 `sobek_Shipping_Galaxy_x64.original.exe`），再换成补丁版。要卸载，重新运行安装器并选“还原原版”。

安装器没有数字签名，Windows 可能提示“已保护你的电脑”，点“更多信息”后可以继续运行。

Steam 或 GOG GALAXY 更新游戏、校验文件后，主程序会变回原版，界面恢复英文。版本没有变化时重新安装即可。

## 覆盖范围

| 内容 | 状态 |
|---|---|
| 菜单、设置、提示、教程、物品、敌人、关卡、成就 | 已翻译，共 458 条 |
| 写在程序里的文字（载入中、选择关卡、翻页等） | 已翻译 |
| 制作人员名单 | 职务已翻译，人名和公司名保留原文 |
| 中文字体 | 菜单字体用站酷庆科黄油体重绘成原版的白色浮雕样式，原有的英文和数字不变 |
| 图片文字 | 暂停、选项、游戏结束、氧气条、标题图、弹药箱和墙面标牌已重绘，首领血条的 BOSS 保留原图 |
| 键盘和手柄的键名（Left Shift 等） | 保留英文，便于和键盘对照 |
| Acclaim 公司标志、标题图里的 TUROK 字样 | 保留原样 |

Steam 的成就列表由 Steam 提供，不受补丁影响。

支持 Steam 版 buildid 21138995 和 GOG 版 3.2.1299。GOG 版从 1.1.0 开始支持，这个版本还没有发布，目前只做过离线检查，没有进游戏看过。构建时会核对所用文件的校验值，不一致就停止。

## 从源码构建

需要 Python 3.12 或更新版本，以及放有下列三个字体文件的文件夹：

- `ZCOOLQingKeHuangYou-Regular.ttf`（[站酷庆科黄油体](https://github.com/google/fonts/tree/main/ofl/zcoolqingkehuangyou)）
- `NotoSansSC-VF.ttf`（[思源黑体可变字体](https://github.com/google/fonts/tree/main/ofl/notosanssc)）
- `MaShanZheng-Regular.ttf`（[马善政楷体](https://github.com/google/fonts/tree/main/ofl/mashanzheng)）

字体文件的校验值记在 `docs/inputs.json`。在仓库根目录执行，`<游戏目录>` 和 `<字体目录>` 换成实际路径。有两个版本的游戏时，把两个目录都写在 `--game` 后面：

```powershell
python -m pip install -r requirements.txt
python tools/build.py --game "<游戏目录>" --fonts "<字体目录>"
```

构建只读取游戏目录，结果写在 `dist/`。接着可以生成安装器，这一步需要两个版本的游戏和 Visual Studio 的 C++ 生成工具：

```powershell
python tools/installer.py --game "<Steam 版目录>" "<GOG 版目录>" --fonts "<字体目录>" --version 1.1.0
```

不想编译安装器时，可以用脚本安装，加上 `--restore` 则是还原：

```powershell
python tools/install.py --game "<游戏目录>"
```

单元测试和程序补丁的检查：

```powershell
python -m unittest discover -s tests
python tools/check_exe.py dist/sobek_Shipping_Steam_x64.exe
python tools/check_exe.py dist/sobek_Shipping_Galaxy_x64.exe
```

## 参与翻译

译文在 `locales/zh-CN/strings.tsv`，每行依次是条目名、文本类型、原文校验值和译文。程序里的文字和制作人员职务在 `locales/zh-CN/program.tsv`。译名见 [名词表](docs/GLOSSARY.md)，格式和程序的限制见 [技术记录](docs/TECHNICAL.md)，游戏内检查步骤见 [测试](docs/TESTING.md)。反馈问题时请附截图和所在场景。

## 许可与致谢

- 代码使用 [MIT 许可](LICENSE)，译文使用 [CC BY-SA 4.0](LICENSE-translations.md)。
- 补丁里的中文字形来自站酷庆科黄油体、思源黑体和马善政楷体，均使用 SIL Open Font License 1.1。
- 安装器里的博客和哔哩哔哩图标来自 [Font Awesome Free](https://fontawesome.com)，使用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 许可，颜色有改动。
- 游戏及其素材的权利归原权利人所有。安装器只带主程序的差异数据，不含完整的主程序，但资源包里仍有原版的部分字形和图片，这些内容不在本仓库的许可范围内。
