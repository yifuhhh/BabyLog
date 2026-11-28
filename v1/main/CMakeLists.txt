set(SOURCES
    "application.cc"
    "main.cc"
    "settings.cc"
    "system_info.cc"
    "audio/audio_codec.cc"
    "audio/audio_service.cc"
    "audio/wake_words/esp_command_recognizer.cc"
    "audio/codecs/es8311_audio_codec.cc"
    "audio/processors/audio_debugger.cc"
    "audio/processors/no_audio_processor.cc"
    "display/display.cc"
    "display/lcd_display.cc"
    "display/ui_page_registry.cc"
    "display/pages/babylog/babylog_page.cc"
    "display/pages/settings/settings_page.cc"
    "display/pages/welcome/welcome_page.cc"
    "display/pages/screensaver/screensaver_page.cc"
    "display/lvgl_display/lvgl_display.cc"
    "display/lvgl_display/lvgl_theme.cc"
    "display/lvgl_display/lvgl_font.cc"
    "common/sleep_manager.cc"
    "boards/common/board.cc"
    "boards/common/button.cc"
    "boards/common/i2c_bus_lock.cc"
    "boards/common/i2c_device.cc"
    "boards/babylog/babylog_nfc.cc"
    "boards/babylog-s3-epaper-4.2/board_power_bsp.cc"
    "boards/babylog-s3-epaper-4.2/charge_status.cc"
    "boards/babylog-s3-epaper-4.2/custom_lcd_display.cc"
    "boards/babylog-s3-epaper-4.2/i2c_power_hook.cc"
    "boards/babylog-s3-epaper-4.2/rtc_pcf8563.cc"
    "boards/babylog-s3-epaper-4.2/babylog-s3-epaper-4.2.cc"
)

set(INCLUDE_DIRS
    "."
    "audio"
    "display"
    "display/lvgl_display"
    "protocols"
    "boards/common"
)

idf_component_register(
    SRCS ${SOURCES}
    INCLUDE_DIRS ${INCLUDE_DIRS}
)

target_compile_definitions(
    ${COMPONENT_LIB}
    PRIVATE
    BOARD_TYPE=\"babylog-s3-epaper-4.2\"
    BOARD_NAME=\"babylog-s3-epaper-4.2\"
    BUILTIN_TEXT_FONT=SourceHanSansSC_Regular_slim
    BUILTIN_ICON_FONT=font_babylog_16_1
)
