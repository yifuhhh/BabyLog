# BabyLog

An ESP32-S3 e-paper baby-monitoring notepad that logs feeding, excreting, and sleeping events via voice commands.

## Hardware

- **MCU**: ESP32-S3 (16MB flash, 8MB PSRAM)
- **Display**: 4.2" e-paper (400×300, SSD1683 driver)
- **Audio**: ES8311 codec (I2S, 16kHz, 2-channel — mic + reference)
- **RTC**: PCF8563
- **NFC**: GT23SC6699
- **Buttons**: UP (GPIO39), DOWN (GPIO18), BOOT/Confirm (GPIO0)

## Features

- **3-column baby log** — Feeding (喂奶), Excreting (排泄), Sleeping (睡眠) — displayed on e-paper with timestamps
- **Bilingual (Chinese/English)** — Settings menu (long-press UP) toggles display language and voice recognition language; choice persists in NVS
- **Offline voice command recognition** — Long-press BOOT to start push-to-talk; MultiNet7 recognizes natural phrases in the active language (7 Chinese, 18 English variants), no cloud/WiFi required
- **Welcome page (first boot)** — QR code WiFi setup: scan the on-screen QR code with a phone, connect, and the device auto-detects the connection. Language selection also on first boot.
- **NTP time sync** — When WiFi is connected, the system clock synchronizes with `pool.ntp.org` / `time.nist.gov` every 24 hours and updates the PCF8563 RTC. Date/time display follows the active language (Chinese: `年月日`, English: `Mon DD YYYY`).
- **Entry persistence** — BabyLog entries are saved to NVS flash and restored after reboot, so logged data is never lost.
- **Button navigation** — UP/DOWN to switch active column, short-click BOOT to confirm column selection
- **Power off** — Long-press DOWN (≈1s) shows a confirmation message; press BOOT (HOME) to confirm, or any other button to cancel. The screen clears to white before power is cut. When the device is off, press DOWN to power on (the DOWN button is hardware-wired to the power circuit). On USB power the chip enters deep sleep (lower power); on battery it cuts VBAT entirely.
- **Auto-stacking entries** — LVGL flex column layout with CJK font (SourceHanSansSC)
- **Power optimization** — Event-driven e-ink refresh (on button press, voice input, or every 1 hour), automatic light sleep via ESP-IDF PM, WiFi/Bluetooth off
- **Smart LED control** — Active-LOW LED on GPIO3 with software PWM:
  - **OFF** when idle (no USB, not pressing BOOT)
  - **Breathing** at 2/3 max brightness when charging (2.2s cycle)
  - **Solid ON** at 70% brightness when battery is full
  - **Solid ON** at 70% brightness when BOOT button is pressed
- **Charge status monitoring** — Periodic GPIO polling detects charging/full/no-power states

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

Long-press the **UP** button (≈1s) to open the Settings menu. Use UP/DOWN to navigate and BOOT to select.

- **Language** — toggles between `中文` (Chinese) and `English`. Changes the column header labels and the voice command language immediately; persisted across reboots in NVS.
- **Reset WiFi** — re-enters the WiFi setup flow (QR code on screen) without affecting the language setting. Useful for changing networks after the first boot.
- **Back** — returns to the BabyLog page (also reachable by switching the active item to Back and pressing BOOT).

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
- `CONFIG_BOARD_TYPE_BABYLOG_S3_EPAPER_4_2=y` — board selection
- `CONFIG_PM_ENABLE=y` — enables ESP-IDF power management for automatic light sleep
- `CONFIG_FREERTOS_USE_TICKLESS_IDLE=y` — tickless idle for lower power consumption
- Partition table: `partitions/v2/16m.csv` — includes a 6MB `model` partition (SPIFFS) for esp-sr models (fits both Chinese and English MultiNet7 models)

> **Note**: Running `idf.py set-target esp32s3` resets sdkconfig. After reconfigure, verify `CONFIG_SR_MN_CN_MULTINET7_QUANT=y`, `CONFIG_SR_MN_EN_MULTINET7_QUANT=y`, and PM settings are still set.

> **Partition table changes require a full erase**: After changing the partition layout (e.g. expanding the model partition), flash with `idf.py erase-flash` followed by `idf.py flash` to avoid stale data.

## Project Structure

```
main/
├── application.cc/h          — App entry, voice command routing, push-to-talk
├── audio/
│   ├── audio_service.cc/h    — Audio pipeline, wake-word feed
│   └── wake_words/
│       └── esp_command_recognizer.cc/h  — Offline MultiNet7 command recognizer (CN+EN dual model)
├── boards/
│   ├── babylog-s3-epaper-4.2/          — Board config, button wiring, display
│   └── babylog/                        — NFC driver
├── display/
│   ├── lcd_display.cc/h               — Display setup, page registry
│   ├── pages/babylog/                  — BabyLog 3-column page UI (language-aware headers, NVS persistence)
│   ├── pages/settings/                 — Settings menu (language toggle, reset WiFi)
│   └── pages/welcome/                  — Welcome page (first-boot language + QR code WiFi setup)
└── components/78__xiaozhi-fonts/       — Icon & CJK fonts
```

## How It Works

1. **Push-to-talk**: Long-press BOOT (1s) → recognizer initializes (~1s) → listens for up to 12s
2. **Recognition**: MultiNet7 matches speech against registered pinyin commands
3. **Routing**: Detected command (Chinese phrase) → `BabyLogPage::RecognizeIntent()` → matched to feeding/excreting/sleeping category → entry added with timestamp to active column
4. **Display**: E-paper refreshes with updated entries stacked in each column

## License

MIT — See [LICENSE](LICENSE)

Derived from the [xiaozhi-esp32](https://github.com/78/xiaozhi-esp32) project.

## Credits

BabyLog Contributors