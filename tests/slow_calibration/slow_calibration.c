/*
 * Stands for a busy computer that stops QEMU while Zephyr measures how fast the TSC counts.
 *
 * On x86, timing_init() compares the TSC with the system clock for 10 ms. A pause between the
 * reads of the two makes Zephyr take the TSC for slower than it is, until the next boot (D-168).
 */

#include <stdbool.h>
#include <stdint.h>

#include <zephyr/init.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <zephyr/timing/timing.h>

#define PAUSE_US   2000
#define COMPARE_US 100000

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

/*
 * Says how long a time of the TSC is for Zephyr, so that the test sees when the pause has no effect
 * any more. It runs after Zephyr has set up tracing.
 */
static int report_the_rate(void)
{
	const uint64_t clock_start = k_cycle_get_64();
	const timing_t start = timing_counter_get();

	k_busy_wait(COMPARE_US);

	const timing_t end = timing_counter_get();
	const uint64_t clock_ns = k_cyc_to_ns_floor64(k_cycle_get_64() - clock_start);
	timing_t from = start, to = end;
	const uint64_t tsc_ns = timing_cycles_to_ns(timing_cycles_get(&from, &to));

	printk("time of the TSC: %u %%\n", (unsigned int)(tsc_ns * 100 / clock_ns));
	return 0;
}

SYS_INIT(report_the_rate, APPLICATION, 99);
