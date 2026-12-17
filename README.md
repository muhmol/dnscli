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
│   └── pages/
│       ├── __init__.py
│       ├── developer.py
│       ├── set_dns.py
│       └── tutorial.py
└── README.md
```

## Run

From this folder, run:

```console
python main.py
```

The Set DNS page is currently a placeholder; it does not change system network
settings.
