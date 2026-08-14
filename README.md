# 一言桌面小组件 (Hitokoto Desktop Widget)

<p align="center">
  <img src="src/assets/app.ico" alt="Hitokoto Desktop Widget" width="96" height="96" />
</p>

<p align="center">
  <b>一款优雅、沉浸、高性能的 Windows 桌面古典诗词与一言挂件</b><br>
  <sub>原生 Win32 桌面嵌入 · 零遮挡交互 · 离线容错 · AI 名句赏析 · 诗词卡片生成</sub>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-blue.svg" alt="Python Version" />
  <img src="https://img.shields.io/badge/GUI-PySide6%20%2F%20Qt6-green.svg" alt="GUI Framework" />
  <img src="https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0078D6.svg" alt="Platform" />
  <img src="https://img.shields.io/badge/License-MIT-orange.svg" alt="License" />
</p>

---

## 🌟 核心特性 (Key Features)

### 1. 深度原生 Win32 桌面嵌入
- **底层分层渲染**：采用 `UpdateLayeredWindow` 与 `Progman / WorkerW` 挂载机制，小组件直接嵌入在 Windows 壁纸与桌面图标层之间；
- **鼠标穿透与零干扰**：不遮挡桌面图标点击，不抢占任何窗口焦点，支持随壁纸切换与分辨率变动自动重新挂载。

### 2. 丰富多元的内容生态
- **在线源聚合**：一言（官方 API / 国际镜像）、今日诗词（古诗文推荐）；
- **内置离线文库**：
  - **300+ 离线经典名篇**：断网或 API 异常时无缝秒级降级；
  - **每日双语名著**：泰戈尔《飞鸟集》、莎士比亚、海明威、王尔德等中英对照；
  - **中西哲学箴言**：老子《道德经》、庄子、孔子《论语》、王阳明《传习录》及西方哲学大家；
- **本地自定义语录库**：支持读取本地 `.txt`、`.md`、`.json` 文件，支持「纯本地」或「混合轮播」；
- **每日一句 vs 定时轮播**：支持次日零点更新的「每日一句」模式与 15s~30min 的「定时自动轮播」。

### 3. DeepSeek AI 一键名句赏析与翻译
- **AI 文学赏析**：右键托盘呼出 DeepSeek 深度解读，智能解析名句的【出处背景】、【句意释析】与【哲思意境】；
- **多语言实时翻译**：支持将中文名句实时翻译为英语、日语、法语、德语、俄语等多种语言。

### 4. 经典诗词卡片 / 手机壁纸生成与分享
- **1080×1350 高清导出**：内置 3 款精美排版模板：
  - **水墨宣纸风**（书法字体、古朴底纹、朱红印章）；
  - **暗夜极简风**（现代深色渐变、拟态玻璃、引言微标）；
  - **莫兰迪书签**（典雅莫兰迪色系、信笺丝带）；
- **一键分享**：支持一键复制到系统剪贴板（可直接粘贴到微信/动态）或保存为 PNG 高清图片。

### 5. 极致视觉定制与贴心交互
- **精选配色方案**：纯净明白、暖阳淡金、雅致竹青、极简深灰（浅底壁纸专属）、浪漫淡粉、澄澈天蓝；
- **壁纸智能取色**：一键自动感知当前 Windows 桌面壁纸色调并推荐最适配色；
- **夜间免打扰**：支持自定义夜间时段（如 23:00~07:00）自动调暗文字亮度与透明度；
- **多显示器自由选择**：可指定挂载在主屏幕或任意副显示器；
- **全局快捷键**：
  - `Ctrl + Alt + N`：立即刷新下一句
  - `Ctrl + Alt + F`：收藏当前名句
  - `Ctrl + Alt + C`：复制名句与出处

---

## 🚀 快速开始 (Quick Start)

### 方式 A：直接运行已编译的独立版本（无需 Python 环境）
1. 下载最新的 `HitokotoWidget.exe`；
2. 双击运行即可，程序将自动常驻于系统托盘。

### 方式 B：从源码运行

```bash
# 1. 克隆本仓库
git clone https://github.com/your-username/HitokotoDesktopWidget.git
cd HitokotoDesktopWidget

# 2. 安装依赖
pip install -r requirements.txt

# 3. 启动小挂件
python src/run_widget.py
```

---

## 🛠️ 自行打包 (Build Standalone EXE)

本项目支持使用 PyInstaller 打包为纯绿色、无控制台黑框的单文件 EXE：

```bash
pyinstaller --noconfirm --clean --windowed --onefile \
  --name "HitokotoWidget" \
  --icon "src/assets/app.ico" \
  --add-data "src/assets;assets" \
  --paths "src" \
  --exclude-module "tkinter" \
  --exclude-module "unittest" \
  --exclude-module "sqlite3" \
  src/run_widget.py
```

打包完成后，可执行文件位于 `dist/HitokotoWidget.exe`。

---

## 📂 项目结构 (Project Structure)

```text
HitokotoDesktopWidget/
├── src/
│   ├── run_widget.py          # 程序启动入口
│   ├── assets/
│   │   └── app.ico            # 应用托盘与窗口图标
│   └── app/
│       ├── __init__.py        # 模块与版本定义 (v3.3.0)
│       ├── autostart.py       # Windows 登录自启动支持 (HKCU Run)
│       ├── card_exporter.py   # 高清诗词卡片/书签导出引擎
│       ├── config.py          # 强类型配置管理与合法性校验
│       ├── custom_quotes.py   # 本地语录库加载器 (TXT/MD/JSON)
│       ├── desktop_host.py    # Win32 Explorer/WorkerW 桌面嵌入宿主
│       ├── history.py         # 历史记录与收藏夹管理 (原子写入)
│       ├── hitokoto_api.py    # 多源数据抓取、过滤与离线容错降级
│       ├── i18n.py            # 8 国语言国际化支持
│       ├── main.py            # 主控制器、托盘菜单与事件循环
│       ├── offline_quotes.py  # 300+ 离线名句、全篇古诗词与哲学典籍
│       ├── quote_pool.py      # 异步预取缓冲池与防重复队列
│       ├── settings_dialog.py # 多标签页可视化设置面板
│       ├── theme.py           # 图标单例缓存
│       ├── translate.py       # DeepSeek 翻译与 AI 赏析
│       ├── wallpaper_util.py  # 桌面壁纸亮度感知与智能配色
│       └── widget.py          # 桌面文字排版与夜间渲染引擎
├── examples/                  # 自定义语录库格式示例
│   ├── sample_quotes.txt
│   └── sample_quotes.json
├── .gitignore
├── LICENSE                    # MIT 开源许可证
├── README.md                  # 中文使用与开发指南
├── README_EN.md               # English Documentation
└── requirements.txt           # Python 依赖清单
```

---

## 📄 开源许可证 (License)

本项目采用 [MIT License](LICENSE) 开源许可证。
您可以自由地使用、修改、分发与商业化使用本项目。
