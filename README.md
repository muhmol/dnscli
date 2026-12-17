# DNS CLI

A small Python console application with a main menu for Set DNS, Tutorial,
Developer, and Exit.

## Project structure

```text
.
├── main.py
├── dnscli/
│   ├── __init__.py
│   ├── app.py
│   ├── windows_dns.py
│   └── pages/
│       ├── __init__.py
│       ├── developer.py
│       ├── set_dns.py
│       └── tutorial.py
├── tests/
│   └── test_windows_dns.py
└── README.md
```

## Run

From this folder, run:

```console
python main.py
```

On Windows, the Set DNS page can apply Cloudflare or Google DNS, accept custom
IPv4/IPv6 addresses, switch to automatic DNS (DHCP), and restore the previous
persistent DNS configuration per address family. Applying or restoring
settings requires running the program as an administrator. The previous DNS
configuration is saved under `%LOCALAPPDATA%\DNSCLI\dns-backups.json`.

Run the unit tests with:

```console
python -m unittest discover -s tests
```

## Build Windows distributions

The portable executable includes Python and does not require Python on the
target Windows computer. Build it on Windows; the installer is per-user and
creates a Start Menu shortcut, an optional desktop shortcut, and an uninstaller.
Changing DNS still requires running DNS CLI as administrator.

Install Python 3.15, then run these commands from PowerShell:

```powershell
py -3.15 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\build.ps1
```

The outputs are `dist\DNSCLI.exe` and, with Inno Setup 6 installed,
`dist\installer\DNSCLI-Setup.exe`. To build only the portable executable, use
`powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\build.ps1 -PortableOnly`.
