# BabyLog

An offline ESP32-S3 e-paper baby-monitoring notepad that logs feeding, excreting, and sleeping events via voice commands.

## Repository Layout

All three hardware generations live side by side on `main`:

| Directory | Hardware | Contents |
|-----------|----------|----------|
| [`v1/`](v1/) | Original custom board — 4.2" e-paper (SSD1683), NFC, PCF8563 RTC | First-generation firmware |
| [`v2/`](v2/) | Waveshare ESP32-S3-ePaper-3.97 (800×480, rotary wheel) | Firmware — active development |
| [`v3/`](v3/) | Next board revision — ZECTRIX NOTE4 dev kit (PCB V1.0) | Hardware design files: schematic + BOM |

Each firmware directory is a self-contained, buildable ESP-IDF project. The standalone [`v1`](../../tree/v1) and [`v2`](../../tree/v2) branches keep the same projects at the repository root for per-board checkouts.

## Build

Requires ESP-IDF v5.4.1 (v6 removed the `json` component needed by esp-sr).

```bash
cd v1   # or: cd v2
source ~/.espressif/tools/activate_idf_v5.4.1.sh
idf.py set-target esp32s3
idf.py build
idf.py -p /dev/cu.usbmodemXXXX flash
```

See each directory's README for hardware details, features, voice commands, and configuration notes.
