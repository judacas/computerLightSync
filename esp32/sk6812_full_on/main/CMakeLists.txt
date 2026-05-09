idf_component_register(
    SRCS "main.c"
    INCLUDE_DIRS "."
    REQUIRES led_strip
)

if(DEFINED ENV{LIGHT_SYNC_LED_GPIO})
    target_compile_definitions(${COMPONENT_LIB} PRIVATE LED_GPIO=$ENV{LIGHT_SYNC_LED_GPIO})
endif()

if(DEFINED ENV{LIGHT_SYNC_LED_COUNT})
    target_compile_definitions(${COMPONENT_LIB} PRIVATE LED_COUNT=$ENV{LIGHT_SYNC_LED_COUNT})
endif()
