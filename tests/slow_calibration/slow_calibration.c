/*
 * Stands for a busy computer that stops QEMU while Zephyr measures how fast the TSC counts.
 *
 * On x86, timing_init() compares the TSC with the system clock for 10 ms. A pause between the
 * reads of the two makes Zephyr take the TSC for slower than it is, until the next boot (D-168).
 */

#include <stdbool.h>
#include <stdint.h>

#include <zephyr/kernel.h>

#define PAUSE_US 2000

static bool pause_in_the_next_read;

void __real_timing_init(void);
uint32_t __real_sys_clock_cycle_get_32(void);

void __wrap_timing_init(void)
{
	pause_in_the_next_read = true;
	__real_timing_init();
}

uint32_t __wrap_sys_clock_cycle_get_32(void)
{
	const uint32_t cycles = __real_sys_clock_cycle_get_32();

	if (pause_in_the_next_read) {
		pause_in_the_next_read = false;
		k_busy_wait(PAUSE_US); /* after the system clock was read, and before the TSC is */
	}
	return cycles;
}
