/*
 * Three steps of the boot prepare the application. CONFIG_SLOW_BOOT_CHECK_ALL=y makes one of them
 * ten times slower, as a small change of a setting can do.
 *
 * There is nothing of the Runtime Inspector here. docs/demos.md says how to look at it.
 */

#include <zephyr/init.h>
#include <zephyr/kernel.h>

#define BLOCKS             (IS_ENABLED(CONFIG_SLOW_BOOT_CHECK_ALL) ? 10 : 1)
#define CHECK_US_PER_BLOCK 4000

/* The waits stand for the work with the hardware. */

static int load_settings(void)
{
	k_busy_wait(2000);
	return 0;
}

static int check_storage(void)
{
	for (int block = 0; block < BLOCKS; block++) {
		k_busy_wait(CHECK_US_PER_BLOCK);
	}
	return 0;
}

static int calibrate_sensor(void)
{
	k_busy_wait(6000);
	return 0;
}

SYS_INIT(load_settings, APPLICATION, 90);
SYS_INIT(check_storage, APPLICATION, 91);
SYS_INIT(calibrate_sensor, APPLICATION, 92);

int main(void)
{
	return 0;
}
