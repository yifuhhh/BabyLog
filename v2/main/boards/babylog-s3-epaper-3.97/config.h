#ifndef _BOARD_CONFIG_H_
#define _BOARD_CONFIG_H_

#include <driver/gpio.h>

// Hardware: Waveshare ESP32-S3-ePaper-3.97 (ESP32-S3R8, 16MB flash, 8MB PSRAM)
// Pinout reference: https://github.com/waveshareteam/ESP32-S3-ePaper-3.97

#define AUDIO_INPUT_SAMPLE_RATE  16000
#define AUDIO_OUTPUT_SAMPLE_RATE 16000

#define AUDIO_I2S_GPIO_MCLK  GPIO_NUM_13
#define AUDIO_I2S_GPIO_WS    GPIO_NUM_47
#define AUDIO_I2S_GPIO_BCLK  GPIO_NUM_14
#define AUDIO_I2S_GPIO_DIN   GPIO_NUM_21
#define AUDIO_I2S_GPIO_DOUT  GPIO_NUM_48

#define AUDIO_CODEC_PA_PIN       GPIO_NUM_39
#define AUDIO_CODEC_I2C_SDA_PIN  GPIO_NUM_41
#define AUDIO_CODEC_I2C_SCL_PIN  GPIO_NUM_42
#define AUDIO_CODEC_ES8311_ADDR  ES8311_CODEC_DEFAULT_ADDR

// Rotary button (three directions) + side BOOT / PWR buttons
#define TODO_UP_BUTTON_GPIO      GPIO_NUM_4
#define TODO_DOWN_BUTTON_GPIO    GPIO_NUM_6
#define TODO_CONFIRM_BUTTON_GPIO GPIO_NUM_5
#define BOOT_BUTTON_GPIO         GPIO_NUM_0
// PWR button is active HIGH and also drives the PMIC power-off sequence.
#define PWR_BUTTON_GPIO          GPIO_NUM_1
#define PWR_BUTTON_ACTIVE_LEVEL  1

// RTC (PCF85063, I2C addr 0x51)
#define RTC_INT_GPIO            GPIO_NUM_45
#define RTC_I2C_ADDR            0x51

// Power management (TG28, AXP2101-compatible, I2C addr 0x34)
#define PMIC_I2C_ADDR           0x34

/*EPD port Init*/
#define EPD_SPI_NUM        SPI3_HOST

#define EPD_DC_PIN    GPIO_NUM_9
#define EPD_CS_PIN    GPIO_NUM_10
#define EPD_SCK_PIN   GPIO_NUM_11
#define EPD_MOSI_PIN  GPIO_NUM_12
#define EPD_RST_PIN   GPIO_NUM_46
#define EPD_BUSY_PIN  GPIO_NUM_3

#define EXAMPLE_LCD_WIDTH   800
#define EXAMPLE_LCD_HEIGHT  480

#define DISPLAY_MIRROR_X false
#define DISPLAY_MIRROR_Y false
#define DISPLAY_SWAP_XY  false

#define DISPLAY_OFFSET_X  0
#define DISPLAY_OFFSET_Y  0

#endif // _BOARD_CONFIG_H_
