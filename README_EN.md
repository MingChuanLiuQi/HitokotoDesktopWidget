# Hitokoto Desktop Widget

<p align="center">
  <img src="src/assets/app.ico" alt="Hitokoto Desktop Widget" width="96" height="96" />
</p>

<p align="center">
  <b>An elegant, immersive, and high-performance desktop quote and classical poem widget for Windows</b><br>
  <sub>Native Win32 desktop embedding · Zero interference · Offline fallback · DeepSeek AI insights · Quote card generator</sub>
</p>

---

## 🌟 Highlights

- **Native Win32 Desktop Embedding**: Directly embedded between the desktop wallpaper and icons layer via `UpdateLayeredWindow` and `Progman / WorkerW` hierarchy. No focus grabbing, fully click-through.
- **Rich Content Sources**:
  - Online: Hitokoto official & international mirrors, Jinrishici classical poetry.
  - Built-in Offline: 300+ classical quotes, Bilingual masterpieces (Tagore, Shakespeare, Hemingway), Philosophy gems (Laozi, Zhuangzi, Confucius, Wang Yangming, Nietzsche).
  - Custom Local Quotes: Load local `.txt`, `.md`, or `.json` files in pure local or mixed mode.
- **DeepSeek AI Insights & Translation**: One-click AI literary appreciation and background analysis; multi-language translation.
- **1080x1350 Quote Card / Bookmark Generator**: 3 elegant styles (Traditional Xuan Paper with red seal, Modern Dark Glass, Morandi Bookmark) with one-click clipboard copying and PNG saving.
- **Visual Customization**: 6 curated wallpaper palettes, automatic wallpaper luminance sensing, night mode automatic dimming, multi-monitor selection, and global hotkeys (`Ctrl+Alt+N/F/C`).

---

## 🚀 Getting Started

```bash
# Clone the repository
git clone https://github.com/your-username/HitokotoDesktopWidget.git
cd HitokotoDesktopWidget

# Install dependencies
pip install -r requirements.txt

# Run the widget
python src/run_widget.py
```

## 🛠️ Build Standalone EXE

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

---

## 📄 License

This project is licensed under the [MIT License](LICENSE).
