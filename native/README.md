# Folder Notes Native

面向 Windows 11 x64 的独立 C++ 桌面版。使用 Win32、GDI+、UI Automation、Shell COM 和系统自带的 WinSQLite3。无需安装 Python、Qt 或额外的 VC++ 运行库。需要系统 SQLite 提供 JSON 函数才能读写 JSON 备份。

## 运行

- 直接运行 `dist\FolderNotes.exe` 即可试用。可单独复制此文件，数据按 Windows 用户保存。
- 或双击 `dist\FolderNotes-1.0.2-x64.msi` 安装到当前用户的 `%LOCALAPPDATA%\Programs\FolderNotesNative`，在开始菜单搜索 **Folder Notes Native**。两个版本使用同一个数据目录。安装包未做代码签名。
- 默认启动显示管理中心。关闭窗口会保留托盘服务。托盘右键菜单可关闭悬停或退出程序。启动参数支持 `--silent`、`--show-manager`、`--edit "D:\Projects"`。
- 建议先退出 Python 版，避免两个进程同时弹出卡片和抢占快捷键。切换版本前请在旧版本设置里关闭不再需要的自启和右键菜单。

## 迁移与备份

1. 退出旧版后，在原生版点 **导入备份**，选 Python 项目下的 `data\notes.db`。也可选 Python 版导出的 UTF-8 JSON（最多 64 MiB）。
2. 选择“否”只添加新路径，“是”将覆盖同路径的备注，“取消”不会写入。建议首次迁移选“否”。导入使用事务，有错误时整批回滚。
3. 标题、正文、色标、标签和时间随备注导入。旧数据库只读打开。新版独立保存偏好设置，不读取 Python 版的设置文件，不自动同步。
4. 新版数据和设置保存在 `%LOCALAPPDATA%\FolderNotesNative\data\notes.db`。在设置里可打开目录。导出备份产生与 Python 版兼容的 JSON，备份仅含备注。两种格式都未加密。

## 常用功能

- 在资源管理器或桌面文件夹上悬停显示卡片，按 **Ctrl+Alt+N** 编辑。可在设置里更换热键，例如 Ctrl+Alt+M。编辑时 **Ctrl+Enter** 或 **Ctrl+S** 保存，Esc 取消。
- 管理中心用 **Ctrl+F** 搜索，左侧按标签筛选。双击备注编辑，底部可打开文件夹、预览、迁移或删除。迁移不会覆盖目标路径已有备注。
- 八种色标及基础 Markdown 预览，包括粗体、斜体、删除线、行内代码、标题、列表和引用。长内容会在悬浮窗中截断，可在编辑器查看全文。排版与 Python 版存在细节差异。
- 设置中可选择深浅色、延迟（80–1500 毫秒）、最大宽度（240–560 px）和不透明度（10%–100%）。拖动时示例卡片实时变化。点“保存设置”使修改生效，关闭管理中心会丢弃未保存的修改。
- 右键菜单、开机自启和资源管理器原生提示开关立即生效。Windows 11 可在“显示更多选项”中找到右键命令。原生提示开关影响当前用户的整个资源管理器。
- 资源管理器识别依赖 Windows 暴露的 UIA 和 Shell 信息。特殊命名空间、导航树中的自定义快捷方式、重名搜索结果及混合 DPI 环境可能识别失败。对于没有文件系统路径的虚拟项目，不支持建立备注。可改用右键菜单或直接选取文件夹。

## 卸载

先在原生版设置关闭开机自启、移除右键菜单，并按需恢复 Windows 原生提示，然后从托盘退出。安装版可在 Windows“已安装的应用”中移除，独立 EXE 版直接移除文件。卸载保留用户数据。

## 编译和测试

使用 Visual Studio 2022 Build Tools（MSVC x64、Windows SDK）、Windows PowerShell 和系统自带的 makecab、Windows Installer。使用本目录作为当前目录。

```powershell
.\build.cmd exe
.\build.cmd test
.\build\tests.exe
.\build\tests.exe 144
.\build.cmd
```

最后一条命令构建 EXE 及 MSI。测试使用内存数据库和隐藏窗口，在 build 下生成示例 JSON 和截图，不注册全局快捷键或修改系统配置。可选的 build\legacy.db 和 build\legacy.json 是特定测试样例，不要放入个人数据库。发布时只分发 dist 中的单个 EXE 或 MSI。
