# Folder Notes（Windows 目录悬浮备注工具）

一个零侵入、轻量级的 Windows 文件资源管理器文件夹悬浮备注工具：

- **不污染目录**：所有备注保存在本地 SQLite 数据库中，**不会**在你的文件夹里创建 `desktop.ini` 或任何隐藏文件。
- **悬停即显**：鼠标停留在 Windows 文件资源管理器（支持 Windows 11 多标签页、多种视图模式、左侧导航树）或桌面的文件夹上，自动弹出悬浮备注卡片。
- **富文本与分类**：支持多行备注、基础 Markdown 渲染（加粗、列表、行内代码等）、8 种卡片色标、自定义标签、深浅双主题与透明度调节。
- **便捷管理**：支持全局快捷键编辑、右键菜单快捷入口、搜索与标签筛选、JSON 导入/导出备份，以及文件夹移动/改名后的路径迁移。

本仓库同时包含两个实现版本：

| 版本 | 位置 | 特点 |
| --- | --- | --- |
| **原生 C++ 版（推荐）** | [`native/`](native/) | 面向 Windows 11 x64，基于 Win32 / GDI+ / UI Automation / WinSQLite3，**单文件约 400 KB**，无需安装 Python、Qt 或 VC++ 运行库 |
| **Python 原型版** | 仓库根目录 | 基于 Python + PySide6 + pywin32，适合快速阅读或二次修改脚本 |

---

## 下载与安装（原生 C++ 版，推荐）

直接前往 [**GitHub Releases**](https://github.com/swuljq/folder-notes/releases) 下载最新版本：

- **安装版（`FolderNotes-*-x64.msi`）**：双击安装到当前用户的 `%LOCALAPPDATA%\Programs\FolderNotesNative`，并创建开始菜单快捷方式，可在 Windows「已安装的应用」中卸载。
- **便携版（`FolderNotes.exe`）**：免安装绿色单文件，下载后双击即可运行。

> **说明**：安装包与可执行文件暂未做代码签名，Windows SmartScreen 首次运行时可能会弹出提示，选择「仍要运行」即可，也可通过 Release 中的 `SHA256SUMS.txt` 校验文件完整性。用户数据默认保存在 `%LOCALAPPDATA%\FolderNotesNative\data\notes.db`，并支持在「设置 → 数据目录」中切换为**自定义目录**或**便携模式**（自动迁移并保留原备份）。

更多原生版特性、数据迁移、卸载与从源码编译说明，请查看 [`native/README.md`](native/README.md)。

---

## 快速上手（3 种写备注的方式）

1. **全局快捷键（最快）**：在文件资源管理器中将鼠标悬停在任意文件夹上，按 **`Ctrl + Alt + N`** 立即弹出备注编辑框，输入完成后按 **`Ctrl + Enter`**（原生版亦支持 **`Ctrl + S`**）保存。
2. **右键菜单（最直觉）**：打开管理中心 ->「设置」-> 启用右键菜单（无需管理员权限）。之后右键任意文件夹（Windows 11 可点「显示更多选项」或 `Shift + 右键`）即可编辑目录备注。
3. **备注管理中心**：双击右下角托盘图标打开管理中心，按 **`Ctrl + F`** 搜索，按标签筛选，支持预览、打开目录、迁移路径以及 JSON 导入/导出。

---

## 从源码编译原生 C++ 版

需要 Visual Studio 2022 Build Tools（MSVC x64 + Windows SDK）与 Windows PowerShell：

```powershell
cd native
.\build.cmd
```

构建完成后，单文件可执行程序与 MSI 安装包将生成在 `native/dist/` 目录下。

---

## 运行 Python 原型版（可选）

如果需要运行根目录下的 Python 版本，请准备 Python 3.10+ 环境并安装依赖：

```powershell
pip install PySide6 pywin32
```

- 双击 `start.bat` 无黑框后台运行（程序常驻系统托盘，支持 `--silent` 参数静默启动）。
- 双击 `run_debug.bat` 查看控制台调试日志。
- 若 Python 不在系统 `PATH` 中，可先设置环境变量 `FOLDER_NOTES_PYTHONW` / `FOLDER_NOTES_PYTHON` 指向对应的解释器路径。
- Python 版数据默认保存在项目目录下的 `data/notes.db`，可在原生版管理中心通过「导入备份」直接迁移。

---

## 项目结构

```text
folder-notes/
├── native/                 # C++ Win32 原生桌面版源码、构建与 MSI 打包脚本
│   ├── src/                # C++ 核心实现与资源文件
│   ├── build.cmd           # MSVC 一键编译与打包脚本
│   ├── package.ps1         # Windows Installer MSI 生成脚本
│   └── README.md           # 原生版详细文档
├── icons/                  # Python 版界面图标
├── main.py                 # Python 原型版入口
├── storage.py              # SQLite 存储与配置管理
├── explorer_detector.py    # 资源管理器与桌面悬停目标识别
├── uia_client.py           # Windows UI Automation ctypes 封装
├── hover_watcher.py        # 鼠标悬停监控线程
├── tooltip_widget.py       # 悬浮备注卡片组件
├── manager_window.py       # 备注管理中心与设置界面
├── editor_dialog.py        # 备注编辑弹窗
├── windows_integration.py  # 全局热键、开机自启与右键菜单集成
├── start.bat               # Python 版后台启动脚本
├── run_debug.bat           # Python 版调试启动脚本
└── LICENSE                 # MIT License
```

## License

本项目采用 [MIT License](LICENSE) 开源。
