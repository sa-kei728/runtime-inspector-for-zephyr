/*
 * A thread controls a motor every 10 ms. Another one saves a record every 100 ms, which takes 15
 * ms.
 *
 * The mistake: the one that saves has the higher priority, so the motor has to wait for it.
 * CONFIG_LATE_FIXED=y builds it without the mistake.
 *
 * There is nothing of the Runtime Inspector here. docs/demos.md says how to look at it.
 */

#include <zephyr/kernel.h>
#include <zephyr/stats/stats.h>

#define CONTROL_PERIOD_MS 10
#define CONTROL_US        1000
#define SAVE_PERIOD_MS    100
#define SAVE_US           15000

#define CONTROL_PRIORITY 5
#define SAVE_PRIORITY    (IS_ENABLED(CONFIG_LATE_FIXED) ? 6 : 4) /* a lower number goes first */

STATS_SECT_START(motor)
STATS_SECT_ENTRY32(controlled)
STATS_SECT_ENTRY32(missed)
STATS_SECT_ENTRY32(saved)
STATS_SECT_END;
STATS_NAME_START(motor)
STATS_NAME(motor, controlled)
STATS_NAME(motor, missed)
STATS_NAME(motor, saved)
STATS_NAME_END(motor);
static STATS_SECT_DECL(motor) motor;

static void control(void *p1, void *p2, void *p3)
{
	struct k_timer timer;

	k_timer_init(&timer, NULL, NULL);
	k_timer_start(&timer, K_MSEC(CONTROL_PERIOD_MS), K_MSEC(CONTROL_PERIOD_MS));
	while (true) {
		uint32_t periods = k_timer_status_sync(&timer); /* since the last time */

		STATS_INCN(motor, missed, periods - 1);
		k_busy_wait(CONTROL_US); /* stands for the calculation */
		STATS_INC(motor, controlled);
	}
}

static void save(void *p1, void *p2, void *p3)
{
	struct k_timer timer;

	k_timer_init(&timer, NULL, NULL);
	k_timer_start(&timer, K_MSEC(SAVE_PERIOD_MS), K_MSEC(SAVE_PERIOD_MS));
	while (true) {
		k_timer_status_sync(&timer);
		k_busy_wait(SAVE_US); /* stands for the driver of a flash memory */
		STATS_INC(motor, saved);
	}
}

K_THREAD_DEFINE(control_thread, 1024, control, NULL, NULL, NULL, CONTROL_PRIORITY, 0,
		K_TICKS_FOREVER);
K_THREAD_DEFINE(save_thread, 1024, save, NULL, NULL, NULL, SAVE_PRIORITY, 0, K_TICKS_FOREVER);

int main(void)
{
	(void)STATS_INIT_AND_REG(motor, STATS_SIZE_32, "motor");
	k_thread_start(control_thread);
	k_thread_start(save_thread);
	return 0;
}
