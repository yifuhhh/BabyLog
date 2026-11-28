# BabyLog

An ESP32-S3 e-paper baby-monitoring notepad that logs feeding, excreting, and sleeping events via voice commands.

## Branches

This repository holds two parallel hardware versions of the project:

| Branch | Hardware | Status |
|--------|----------|--------|
| `main` | Waveshare ESP32-S3-ePaper-3.97 (800×480, wheel input) | Active development |
| `v1` | Original custom board (4.2" e-paper, NFC) | First-generation release |

Both branches are self-contained firmware trees; check out the branch matching your board.

## Hardware

Target board: [Waveshare ESP32-S3-ePaper-3.97](https://github.com/waveshareteam/ESP32-S3-ePaper-3.97).

- **MCU**: ESP32-S3R8 (16MB flash, 8MB octal PSRAM)
- **Display**: 3.97" monochrome e-paper (800×480, 1bpp), SPI3
- **Audio**: ES8311 codec, 24kHz I2S, microphone input and speaker output
- **RTC**: PCF85063 at I2C address `0x51`
- **Power**: TG28 (AXP2101-compatible) PMIC at I2C address `0x34`
- **Controls**: rotary wheel Up/Down/Press on GPIO4/GPIO6/GPIO5, BOOT on GPIO0, and active-high PWR on GPIO1
- **Shared I2C bus**: SDA=GPIO41, SCL=GPIO42

## Features

- **3-column baby log** — Feeding (喂奶), Excreting (排泄), Sleeping (睡眠), laid out for the 800×480 panel with per-column scrolling
- **Centered screensaver** — Large bold clock, smaller date, and five centered last-action rows showing relative elapsed time; dates are retained internally so intervals remain correct across midnight
- **Bilingual (Chinese/English)** — Settings menu (long-press Up) toggles display language and voice recognition language; choice persists in NVS
- **Offline voice command recognition** — Long-press the wheel or BOOT to start listening; MultiNet7 recognizes natural phrases in the active language without cloud/WiFi access
- **Welcome page (first boot)** — Language selection and QR-code WiFi setup, with automatic connection detection
- **NTP time sync** — When WiFi is connected, the system clock synchronizes with `pool.ntp.org` / `time.nist.gov` every 24 hours and updates the PCF85063 RTC
- **Entry persistence** — Entries save both a full date/time epoch and their visible `HH:MM` timestamp in NVS and are restored after reboot
- **Button navigation** — Wheel Up/Down scrolls one entry at a time in the active column; short-press the wheel or BOOT to select the next column
- **Power off** — Long-press Down or click PWR for confirmation; long-press PWR to power off immediately. The display clears before the PMIC cuts power
- **Power optimization** — Event-driven e-paper refresh, an hourly full refresh, automatic light sleep, and an idle screensaver
- **Charge status monitoring** — Periodic PMIC polling updates battery percentage, external-power, charging, and full states

## Voice Commands

Both Chinese (pinyin) and English phrase sets are recognized. The active set follows the language setting in the Settings menu.

### Chinese (pinyin)

| Pinyin | Chinese | Category |
|--------|---------|----------|
| wei nai | 喂奶 | Feeding |
| he shui | 喝水 | Feeding |
| chi fu shi | 吃辅食 | Feeding |
| huan niao bu | 换尿布 | Excreting |
| la chou chou | 拉臭臭 | Excreting |
| shui jiao | 睡觉 | Sleeping |
| shui xing le | 睡醒了 | Sleeping |

### English

Multiple natural phrasings are recognized per category. The display normalizes each to a short canonical label (shown in **bold**).

| Recognized phrases | Displays | Category |
|--------------------|----------|----------|
| feed milk, give milk, milk, drink milk, feed the baby | **milk** | Feeding |
| drink water, water | **water** | Feeding |
| eat food, food | **food** | Feeding |
| change diaper, diaper, wet diaper | **diaper** | Excreting |
| poop | **poop** | Excreting |
| go sleep, go to sleep, sleep, time to sleep | **sleep** | Sleeping |
| wake up | **wake up** | Sleeping |

## Settings Menu

Long-press **Up** (≈1s) to open the Settings menu. Use wheel Up/Down to navigate and wheel Press or BOOT to select.

- **Language** — toggles between `中文` (Chinese) and `English`. Changes the column header labels and the voice command language immediately; persisted across reboots in NVS.
- **Reset WiFi** — re-enters the WiFi setup flow (QR code on screen) without affecting the language setting. Useful for changing networks after the first boot.
- **Back** — returns to the BabyLog page when selected with wheel Press or BOOT.

## Build & Flash

Requires ESP-IDF v5.4.1 (v6 removed the `json` component needed by esp-sr).

```bash
# Activate ESP-IDF
source ~/.espressif/tools/activate_idf_v5.4.1.sh

# Set target and build
idf.py set-target esp32s3
idf.py build

# Flash (hold BOOT, tap RESET, release BOOT for download mode)
idf.py -p /dev/cu.usbmodem21101 flash
```

### Key Configuration

- `CONFIG_SR_MN_CN_MULTINET7_QUANT=y` — enables Chinese MultiNet7 command recognition
- `CONFIG_SR_MN_EN_MULTINET7_QUANT=y` — enables English MultiNet7 command recognition (both models are packaged so language can be switched at runtime)
- `CONFIG_BOARD_TYPE_BABYLOG_S3_EPAPER_3_97=y` — Waveshare board selection
- `CONFIG_PM_ENABLE=y` — enables ESP-IDF power management for automatic light sleep
- `CONFIG_FREERTOS_USE_TICKLESS_IDLE=y` — tickless idle for lower power consumption
- Partition table: `partitions/v2/16m.csv` — includes a 6MB `model` partition (SPIFFS) for esp-sr models (fits both Chinese and English MultiNet7 models)

> **Note**: Running `idf.py set-target esp32s3` resets sdkconfig. After reconfigure, verify `CONFIG_SR_MN_CN_MULTINET7_QUANT=y`, `CONFIG_SR_MN_EN_MULTINET7_QUANT=y`, and PM settings are still set.

> **Partition table changes require a full erase**: After changing the partition layout (e.g. expanding the model partition), flash with `idf.py erase-flash` followed by `idf.py flash` to avoid stale data.

## Project Structure

```
main/
├── application.cc/h          — App entry and voice command routing
├── audio/
│   ├── audio_service.cc/h    — Audio pipeline, wake-word feed
│   └── wake_words/
│       └── esp_command_recognizer.cc/h  — Offline MultiNet7 command recognizer (CN+EN dual model)
├── boards/
│   └── babylog-s3-epaper-3.97/          — Waveshare pinout, controls, PMIC, RTC, and e-paper driver
├── display/
│   ├── lcd_display.cc/h               — Display setup, page registry
│   ├── pages/babylog/                  — BabyLog 3-column page UI (language-aware headers, NVS persistence)
│   ├── pages/screensaver/              — Centered clock, date, and relative-time last actions
│   ├── pages/settings/                 — Settings menu (language toggle, reset WiFi)
│   └── pages/welcome/                  — Welcome page (first-boot language + QR code WiFi setup)
└── components/78__xiaozhi-fonts/       — Icon & CJK fonts
```

## How It Works

1. **Voice input**: Long-press the wheel or BOOT (1s) → recognizer initializes (~1s) → listens for up to 12s
2. **Recognition**: MultiNet7 matches speech against the commands registered for the active language
3. **Routing**: Detected command → `BabyLogPage::RecognizeIntent()` → feeding/excreting/sleeping category → entry added with its full date/time and visible timestamp
4. **Display**: The appropriate e-paper region refreshes with the updated entries; periodic full refreshes limit ghosting

## License

MIT — See [LICENSE](LICENSE)

Derived from the [xiaozhi-esp32](https://github.com/78/xiaozhi-esp32) project.

## Credits

BabyLog Contributors