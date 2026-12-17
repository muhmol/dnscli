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
