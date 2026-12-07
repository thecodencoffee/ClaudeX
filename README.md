# Cloud

**Cloud is a local-first AI chat and research assistant for desktop, browser, and Android, powered by NVIDIA Nemotron.** It combines streamed chat with web research, project folders, persistent memory, file analysis, and math tools.

### Installation

Requirements: Python 3.11+ and an NVIDIA API key. Clone the repository, create a virtual environment, install dependencies, then start Cloud:

```bash
git clone https://github.com/thecodencoffee/Cloud.git
cd Cloud
python -m venv .venv
source .venv/bin/activate  # Linux/macOS
python -m pip install -r requirements.txt
python app.py
```

On Windows PowerShell, activate with `.\.venv\Scripts\Activate.ps1` instead. Add your NVIDIA key in **Settings**, then open <http://127.0.0.1:8765>.

### Desktop App (BETA)

Cloud has a native Iced desktop client for Windows and Linux. It runs the Python backend locally. From the repository root, build the backend, then build the desktop app:

```bash
python -m pip install -r requirements-desktop-build.txt
python build_desktop_backend.py
cd apps/desktop
npm install
npm run desktop:build
```

| Platform | Availability |
| --- | --- |
| Windows | Build from source; no downloadable installer published yet. |
| Linux | Build from source; requires WebKitGTK 4.1 development files. |
| macOS | Not currently supported. |

### Android App (Experimental)

The native Android app supports text chat and keeps conversation history in the app's private storage. An APK has not been published. See [Android build instructions](apps/android/README.md).

### Privacy and Data

Browser and desktop conversations are stored in the local backend's SQLite database. Android conversation history stays on the device. To generate an answer, prompts are sent to the configured inference service and model provider; Cloud does not perform on-device model inference. If the backend runs on another computer, browser/desktop data is stored on that backend's machine.

### Documentation

[Changelog](CHANGES.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [Code of Conduct](CODE_OF_CONDUCT.md) · [MIT License](LICENSE)

### Project Note

Cloud is an independent project. It is not affiliated with Anthropic and does not use Anthropic Claude models. Cloud is experimental beta software; platform builds and releases are still in progress.
