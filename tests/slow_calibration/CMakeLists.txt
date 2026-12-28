zephyr_library()
zephyr_library_sources(slow_calibration.c)
zephyr_ld_options(-Wl,--wrap=timing_init -Wl,--wrap=sys_clock_cycle_get_32)
