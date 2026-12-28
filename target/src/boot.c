/* Records the initialization steps, main(), and when the application is ready. */

#include <inttypes.h>
#include <string.h>

#include <zephyr/device.h>
#include <zephyr/init.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include <zri/boot.h>

#include "boot.h"
#include "json.h"

struct step {
	const struct init_entry *entry;
	uint64_t start;
	uint64_t end;
	int result;
	uint8_t level;
};

struct moment {
	bool reached;
	uint64_t cycles;
};

static struct step steps[CONFIG_ZRI_BOOT_RECORDS];
static uint32_t recorded;
static uint32_t lost;
static struct moment main_start;
static struct moment app_ready;

/*
 * The time since the boot in cycles. k_cycle_get_32() alone starts again from 0 after
 * 2^32 cycles, and a boot can take longer than that (D-079).
 */
#ifdef CONFIG_TIMER_HAS_64BIT_CYCLE_COUNTER
static uint64_t cycles_now(void)
{
	/* A counter that ran before this boot may be past 32 bits from the start. */
	static uint64_t base;
	static bool has_base;
	const uint64_t now = k_cycle_get_64();

	if (!has_base) {
		base = now & ~(uint64_t)UINT32_MAX;
		has_base = true;
	}
	return now - base;
}
#else
/*
 * The uptime tells how often the 32-bit counter has started again. It stands still before the
 * kernel runs, so that a wrap around cannot be seen there.
 */
static uint64_t cycles_now(void)
{
	static struct k_spinlock lock;
	static uint64_t total;
	static int64_t last_ticks;
	uint64_t result = 0;

	K_SPINLOCK(&lock) {
		const uint32_t delta = k_cycle_get_32() - (uint32_t)total;
		const int64_t ticks = k_is_pre_kernel() ? 0 : k_uptime_ticks();
		const int64_t elapsed = ticks - last_ticks;

		if (elapsed > 0) {
			const uint64_t expected = k_ticks_to_cyc_floor64(elapsed);

			/* The nearest number of whole periods that the counter does not show. */
			if (expected > delta) {
				total += (expected - delta + BIT64(31)) & ~(uint64_t)UINT32_MAX;
			}
		}
		total += delta;
		last_ticks = ticks;
		result = total;
	}
	return result;
}
#endif

/* The linker option --wrap sends the calls of the kernel here. */
void __real_sys_trace_sys_init_enter(const struct init_entry *entry, int level);
void __real_sys_trace_sys_init_exit(const struct init_entry *entry, int level, int result);
int __real_main(void);

void __wrap_sys_trace_sys_init_enter(const struct init_entry *entry, int level)
{
	__real_sys_trace_sys_init_enter(entry, level);
	if (recorded < ARRAY_SIZE(steps)) {
		steps[recorded].entry = entry;
		steps[recorded].level = level;
		steps[recorded].start = cycles_now();
	}
}

void __wrap_sys_trace_sys_init_exit(const struct init_entry *entry, int level, int result)
{
	const uint64_t end = cycles_now();

	if (recorded < ARRAY_SIZE(steps)) {
		steps[recorded].end = end;
		steps[recorded].result = result;
		recorded++;
	} else {
		lost++;
	}
	__real_sys_trace_sys_init_exit(entry, level, result);
}

int __wrap_main(void)
{
	main_start = (struct moment){.reached = true, .cycles = cycles_now()};
	return __real_main();
}

void zri_app_ready(void)
{
	if (!app_ready.reached) {
		app_ready = (struct moment){.reached = true, .cycles = cycles_now()};
	}
}

static bool is_trusted(int level, uint64_t start)
{
	if (IS_ENABLED(CONFIG_ARCH_POSIX)) {
		return true;
	}
	/* The cycle counter gives 0 until the system timer runs. */
	if (start == 0) {
		return false;
	}
	/* SysTick loses time while interrupts are locked, as they are before POST_KERNEL. */
	return !IS_ENABLED(CONFIG_CORTEX_M_SYSTICK) || level >= INIT_LEVEL_ORD(POST_KERNEL);
}

#define CYCLES_SIZE sizeof("18446744073709551615")

static const char *cycles_or_null(char buffer[CYCLES_SIZE], bool known, uint64_t cycles)
{
	/* Printed in two parts: CONFIG_CBPRINTF_REDUCED_INTEGRAL cuts 64-bit values short. */
	const uint32_t billions = cycles / 1000000000U;
	const uint32_t rest = cycles % 1000000000U;

	if (!known) {
		return "null";
	}
	if (billions != 0) {
		snprintk(buffer, CYCLES_SIZE, "%" PRIu32 "%09" PRIu32, billions, rest);
	} else {
		snprintk(buffer, CYCLES_SIZE, "%" PRIu32, rest);
	}
	return buffer;
}

static const char *moment_or_null(char buffer[CYCLES_SIZE], const struct moment *moment)
{
	return cycles_or_null(
		buffer, moment->reached && is_trusted(INIT_LEVEL_ORD(APPLICATION), moment->cycles),
		moment->cycles);
}

/* The length of the name is limited, so that every message fits and stays valid JSON. */
#define DEVICE_NAME_SIZE (48 + 1)

static void copy_device_name(char copy[DEVICE_NAME_SIZE], const char *name)
{
	size_t i = 0;

	while (i < DEVICE_NAME_SIZE - 1 && name[i] != '\0') {
		copy[i] = zri_json_char(name[i]);
		i++;
	}
	copy[i] = '\0';
}

static void format_step(char *line, size_t size, const struct step *step)
{
	static const char *const levels[] = {
		[INIT_LEVEL_ORD(EARLY)] = "EARLY",
		[INIT_LEVEL_ORD(PRE_KERNEL_1)] = "PRE_KERNEL_1",
		[INIT_LEVEL_ORD(PRE_KERNEL_2)] = "PRE_KERNEL_2",
		[INIT_LEVEL_ORD(POST_KERNEL)] = "POST_KERNEL",
		[INIT_LEVEL_ORD(APPLICATION)] = "APPLICATION",
		[INIT_LEVEL_ORD(SMP)] = "SMP",
	};
	const struct device *dev = step->entry->dev;
	const uintptr_t fn =
		dev != NULL ? (uintptr_t)dev->ops.init : (uintptr_t)step->entry->init_fn;
	const char *quote = dev != NULL ? "\"" : "";
	const bool trusted = is_trusted(step->level, step->start);
	char start[CYCLES_SIZE];
	char end[CYCLES_SIZE];
	char name[DEVICE_NAME_SIZE] = "null";

	if (dev != NULL) {
		copy_device_name(name, dev->name);
	}
	snprintk(line, size,
		 "{\"type\": \"init\", \"level\": \"%s\", \"fn\": %" PRIuPTR
		 ", \"dev\": %s%s%s, \"start\": %s, \"end\": %s, \"result\": %d}\n",
		 levels[step->level], fn, quote, name, quote,
		 cycles_or_null(start, trusted, step->start),
		 cycles_or_null(end, trusted, step->end), step->result);
}

int zri_boot_report(int (*send)(const char *data, size_t len))
{
	/* Another CPU may still run steps of the SMP level. */
	const uint32_t count = recorded;
	char main_cycles[CYCLES_SIZE];
	char ready_cycles[CYCLES_SIZE];
	char line[256];
	int err;

	snprintk(line, sizeof(line),
		 "{\"type\": \"boot\", \"hz\": %u, \"records\": %" PRIu32 ", \"lost\": %" PRIu32
		 ", \"main\": %s, \"ready\": %s}\n",
		 sys_clock_hw_cycles_per_sec(), count, lost,
		 moment_or_null(main_cycles, &main_start),
		 moment_or_null(ready_cycles, &app_ready));
	err = send(line, strlen(line));

	for (uint32_t i = 0; err == 0 && i < count; i++) {
		format_step(line, sizeof(line), &steps[i]);
		err = send(line, strlen(line));
	}
	return err;
}
