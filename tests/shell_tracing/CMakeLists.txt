zephyr_library()
zephyr_library_sources(shell_tracing.c)
zephyr_library_include_directories(${ZEPHYR_BASE}/subsys/tracing/include)
