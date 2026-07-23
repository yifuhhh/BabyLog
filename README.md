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
- **Offline voice command recognition** — Long-press BOOT to start push-to-talk; MultiNet7 (Chinese) recognizes 7 commands via pinyin, no cloud/WiFi required
- **Button navigation** — UP/DOWN to switch active column, short-click BOOT to confirm column selection
- **Auto-stacking entries** — LVGL flex column layout with CJK font (SourceHanSansSC)
- **Power optimization** — Event-driven e-ink refresh (on button press, voice input, or every 1 hour), automatic light sleep via ESP-IDF PM, WiFi/Bluetooth off
- **Smart LED control** — Active-LOW LED on GPIO3 with software PWM:
  - **OFF** when idle (no USB, not pressing BOOT)
  - **Breathing** at 2/3 max brightness when charging (2.2s cycle)
  - **Solid ON** at 70% brightness when battery is full
  - **Solid ON** at 70% brightness when BOOT button is pressed
- **Charge status monitoring** — Periodic GPIO polling detects charging/full/no-power states

## Voice Commands

| Pinyin | Chinese | Category |
|--------|---------|----------|
| wei nai | 喂奶 | Feeding |
| he shui | 喝水 | Feeding |
| chi fu shi | 吃辅食 | Feeding |
| huan niao bu | 换尿布 | Excreting |
| la chou chou | 拉臭臭 | Excreting |
| shui jiao | 睡觉 | Sleeping |
| shui xing le | 睡醒了 | Sleeping |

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
- `CONFIG_BOARD_TYPE_BABYLOG_S3_EPAPER_4_2=y` — board selection
- `CONFIG_PM_ENABLE=y` — enables ESP-IDF power management for automatic light sleep
- `CONFIG_FREERTOS_USE_TICKLESS_IDLE=y` — tickless idle for lower power consumption
- Partition table: `partitions/v2/16m.csv` — includes a 4MB `model` partition (SPIFFS) for esp-sr models

> **Note**: Running `idf.py set-target esp32s3` resets sdkconfig. After reconfigure, verify `CONFIG_SR_MN_CN_MULTINET7_QUANT=y` and PM settings are still set.

## Project Structure

```
main/
├── application.cc/h          — App entry, voice command routing, push-to-talk
├── audio/
│   ├── audio_service.cc/h    — Audio pipeline, wake-word feed
│   └── wake_words/
│       └── esp_command_recognizer.cc/h  — Offline MultiNet7 command recognizer
├── boards/
│   ├── babylog-s3-epaper-4.2/          — Board config, button wiring, display
│   └── babylog/                        — NFC driver
├── display/
│   ├── lcd_display.cc/h               — Display setup, page registry
│   └── pages/babylog/                  — BabyLog 3-column page UI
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