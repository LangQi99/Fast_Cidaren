<div align="center">
  <img src="assets/icon.ico" alt="Fast_Cidaren" width="96">

  <h1>Fast_Cidaren</h1>

  <p><strong>一个面向词达人任务的桌面端自动化与进度管理工具</strong></p>

  <p>
    基于 Python 和 PyQt6 构建，支持任务管理、答题执行、实时进度、并行任务和本地缓存。
  </p>

  <p>
    <a href="https://github.com/LangQi99/Fast_Cidaren/releases/latest">
      <img src="https://img.shields.io/github/v/release/LangQi99/Fast_Cidaren?sort=semver&style=for-the-badge&label=RELEASE&color=brightgreen" alt="Latest Release">
    </a>
    <a href="https://github.com/LangQi99/Fast_Cidaren/actions/workflows/release.yml">
      <img src="https://img.shields.io/github/actions/workflow/status/LangQi99/Fast_Cidaren/release.yml?style=for-the-badge&label=BUILD" alt="Build Status">
    </a>
    <a href="LICENSE">
      <img src="https://img.shields.io/github/license/LangQi99/Fast_Cidaren?style=for-the-badge&color=blue" alt="License">
    </a>
  </p>

  <p>
    <a href="#-快速开始">快速开始</a>
    · <a href="#-功能特性">功能特性</a>
    · <a href="#-下载使用">下载使用</a>
    · <a href="#-开发">开发</a>
    · <a href="#-参与贡献">参与贡献</a>
  </p>
</div>

<br>

<div align="center">
  <img src="assets/img.png" alt="Fast_Cidaren Token 获取界面" width="760">
</div>

> [!IMPORTANT]
> 本项目仅用于个人学习、接口研究、项目测试和技术交流。请遵守所在地法律、平台规则及账号使用条款。不要用于商业倒卖、公开滥用或违反平台规定的场景。

## ✨ 功能特性

- **多任务模式**：支持学习任务、测试任务和已完成任务重刷。
- **灵活执行**：提供单任务、顺序批量、并行批量和循环重刷。
- **实时进度**：显示任务进度、答题数量、正确数、错误数、跳过数和任务得分。
- **随机答题**：提供随机答题策略，并优先处理未满分词条。
- **本地缓存**：保存答案库、词表池和任务相关数据，减少重复请求。
- **会话隔离**：任务执行可使用独立请求会话，提高流程稳定性。
- **手动中止**：批量任务运行期间可安全停止当前工作线程。
- **Token 工具**：内置图形化获取入口及命令行代理工具。
- **自动更新**：启动后可检查 GitHub Releases 中的新版本。
- **跨平台发布**：通过 GitHub Actions 自动构建 Windows x64 和 macOS arm64 包。

## 🖥️ 下载使用

前往 [Releases](https://github.com/LangQi99/Fast_Cidaren/releases/latest) 下载最新版本：

| 平台 | 文件 | 架构 |
| --- | --- | --- |
| Windows | `Easy_Cidaren-Windows-x64.zip` | x64 |
| macOS | `Easy_Cidaren-macOS-arm64.zip` | arm64 |

解压后运行：

- Windows：双击 `Easy_Cidaren.exe`
- macOS：打开 `Easy_Cidaren.app`

macOS 首次运行若被系统拦截，可在应用目录执行：

```bash
xattr -dr com.apple.quarantine Easy_Cidaren.app
```

然后在“系统设置 → 隔离与隐私与安全性”中允许打开。

## 🚀 快速开始

1. 启动应用并获取 Token。
2. 登录后刷新任务列表。
3. 切换到“学习任务”或“测试任务”。
4. 在列表中选择目标任务。
5. 根据需求选择执行模式。
6. 任务运行期间可随时点击“中止任务”。

### 可用执行模式

| 按钮 | 功能 |
| --- | --- |
| 开始任务 | 执行当前选中的任务 |
| 一键刷题 | 顺序执行未完成任务 |
| 并行一键刷题 | 并行执行未完成任务 |
| 并行一键全部刷题 | 重刷全部可执行任务 |
| 循环并行一键全部刷题 | 循环重刷低于 100 分的任务 |
| 随机答题 | 使用随机策略循环处理未满分任务 |
| 中止任务 | 安全停止当前任务批次 |

并行与循环模式会增加请求频率。请低频使用，并遵守平台限制。

## 🔑 获取 Token

应用提供两种获取方式。

### 图形化工具

1. 在主界面点击“获取 Token”，或打开 `帮助 → 获取 Token`。
2. 保持弹出的命令行窗口运行。
3. 在电脑端微信中登录词达人学生端并打开几个页面。
4. 从获取工具复制显示的 Token。
5. 填入主界面的用户 Token 输入框并登录。

### 命令行工具

```bash
cd "get token/fetch_token"
python main.py
```

工具会将 Token 写入：

```text
get token/fetch_token/token.txt
```

运行期间请不要关闭主程序窗口或在其他设备上频繁登录同一账号，以免当前 Token 被刷新或失效。

## ⚙️ 配置

主要配置位于 `config/config.json`：

| 配置项 | 默认用途 |
| --- | --- |
| `min_time` / `max_time` | 普通答题间隔，单位为秒 |
| `spend_min_time` / `spend_max_time` | 阅读或等待时间区间 |
| `br_choices` | 压缩请求配置 |
| `accept_encoding` | HTTP 请求的 Accept-Encoding |
| `play_music` | 任务提示音 |
| `self_learn_lib` | 保存自学习答案库 |
| `self_learn_pool` | 持久化词表池 |

运行日志位于 `log/logs/`，本地缓存位于 `config/`。

## 🏗️ 项目结构

```text
Fast_Cidaren/
├── api/                 # 登录、任务、题目与更新接口
├── answer_questions/    # 答题执行逻辑
├── assets/              # 图标、图片和提示音
├── config/              # 配置、答案库和词表池
├── decryptencrypt/      # 数据编码与加密处理
├── en_core_web_sm/      # spaCy 中文语言模型资源
├── get token/           # 内置及命令行 Token 获取工具
├── log/                 # 日志实现
├── publicInfo/          # 公共运行状态
├── tests/               # 单元测试
├── util/                # 词表、缓存与通用工具
├── view/                # PyQt6 桌面界面
└── main.py              # 程序入口
```

## 🛠️ 开发

环境要求：

- Python 3.12
- Windows 或 macOS

```bash
git clone https://github.com/LangQi99/Fast_Cidaren.git
cd Fast_Cidaren
python -m pip install -r requirements.txt
python main.py
```

Windows 可直接使用：

1. 双击 `点我配置环境.bat`
2. 双击 `点我运行.bat`

macOS 可直接运行：

```bash
./点我运行_mac.command
```

### 运行测试

```bash
python -m unittest discover -s tests -p "test_*.py"
```

### 本地构建

Windows：

```powershell
python -m pip install pyinstaller
python -m PyInstaller --noconfirm --clean --onedir --windowed `
  --name Easy_Cidaren --icon assets/icon.ico `
  --collect-all spacy --collect-all mitmproxy `
  --add-data "assets;assets" `
  --add-data "config;config" `
  --add-data "en_core_web_sm;en_core_web_sm" `
  --add-data "get token;get token" `
  main.py
```

macOS：

```bash
python -m pip install pyinstaller
python -m PyInstaller --noconfirm --clean --onedir --windowed \
  --name Easy_Cidaren \
  --collect-all spacy --collect-all mitmproxy \
  --add-data "assets:assets" \
  --add-data "config:config" \
  --add-data "en_core_web_sm:en_core_web_sm" \
  --add-data "get token/fetch_token:get token/fetch_token" \
  main.py
```

## 📦 自动发布

仓库中的 [release workflow](.github/workflows/release.yml) 会在以下任一情况下运行：

- 推送以 `v` 开头的标签
- 在 GitHub Actions 中手动触发 `Build and Release`

工作流会构建 Windows 与 macOS 程序，上传压缩包，并生成 GitHub Release。

发布新版本：

```bash
git tag v1.6.7
git push origin v1.6.7
```

## 📚 技术栈

- [PyQt6](https://www.riverbankcomputing.com/software/pyqt/)：桌面界面
- [Requests](https://requests.readthedocs.io/)：HTTP 请求
- [spaCy](https://spacy.io/)：词形与文本处理
- [mitmproxy](https://mitmproxy.org/)：Token 获取代理
- [Brotli](https://github.com/google/brotli)：HTTP 内容解压
- [PyInstaller](https://pyinstaller.org/)：跨平台应用打包

## 🤝 参与贡献

欢迎提交 Issue、Bug 修复和功能改进。

提交问题时请附上：

- 操作系统及版本
- 应用版本或源码提交号
- 完整复现步骤
- 去除 Token 和个人信息后的日志

提交 Pull Request 前，请确保：

- 改动范围明确且可复现
- 没有引入个人凭据或运行时缓存
- 新功能至少包含对应测试
- 已通过相关测试或最小验证

## ⚖️ 免责声明

本项目按开源形式提供，不保证长期可用、数据完整或业务兼容性。使用者需自行承担账号、数据、封禁及合规风险。

项目维护者不对使用本项目造成的直接或间接损失负责。

## 📄 许可证

本项目基于 [GNU GPL v3](LICENSE) 开源。
