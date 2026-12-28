/* Records the events of Zephyr's CTF tracing in RAM. */

#include <inttypes.h>
#include <string.h>

#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/util.h>

#include <ctf_top.h>
#include <tracing_backend.h>
#include <tracing_core.h>

#include "trace.h"

/* Sending more at once fails where the network has few buffers. */
#define PIECE_SIZE 256

static uint8_t events[CONFIG_ZRI_TRACE_BUFFER_SIZE];
static uint32_t used;
static uint32_t lost;

/*
 * Each event starts with its time in ns. On x86, Zephyr takes it from the TSC, whose rate it
 * measures once at boot against the system timer. In QEMU on a busy computer, that measurement
 * can be wrong, and then each time is off by the same share. With the HPET, use the clock of
 * the kernel instead (D-168).
 */
#if defined(CONFIG_X86) && defined(CONFIG_HPET_TIMER)
#define TIME_FROM_KERNEL_CLOCK 1
/*
 * Read at boot: reading it is a system call, which would be traced, so set_time() cannot. Tracing
 * can also start without zri_trace_start(), as with the shell command "tracing enable".
 */
static uint32_t cycles_per_sec;
#else
#define TIME_FROM_KERNEL_CLOCK 0
#endif

static void set_time(uint8_t *event)
{
#if TIME_FROM_KERNEL_CLOCK
	const uint64_t cycles = k_cycle_get_64();
	/* In two parts, so that the multiplication does not overflow. */
	const uint64_t ns = cycles / cycles_per_sec * NSEC_PER_SEC +
			    cycles % cycles_per_sec * NSEC_PER_SEC / cycles_per_sec;

	memcpy(event, &ns, sizeof(ns));
#else
	ARG_UNUSED(event);
#endif
}

/* Gets one whole event. Runs in interrupts too, and with interrupts locked. */
static void record_event(const struct tracing_backend *backend, uint8_t *data, uint32_t length)
{
	/* After the first loss, a shorter event may still fit, but would hide the gap before it. */
	if (lost > 0 || length > sizeof(events) - used) {
		lost++;
		return;
	}
	memcpy(&events[used], data, length);
	set_time(&events[used]);
	used += length;
}

static void init(void)
{
#if TIME_FROM_KERNEL_CLOCK
	cycles_per_sec = sys_clock_hw_cycles_per_sec();
#endif
}

static const struct tracing_backend_api api = {.init = init, .output = record_event};

TRACING_BACKEND_DEFINE(zri_trace, api);

void zri_trace_start(void)
{
	used = 0;
	lost = 0;
	tracing_set_enabled(true);
}

void zri_trace_stop(void)
{
	tracing_set_enabled(false);
}

int zri_trace_report(int (*send)(const char *data, size_t len))
{
	char line[96];
	int err;

	snprintk(line, sizeof(line),
		 "{\"type\": \"trace\", \"bytes\": %" PRIu32 ", \"lost\": %" PRIu32
		 ", \"address\": %zu}\n",
		 used, lost, sizeof(ctf_net_bounded_string_t));
	err = send(line, strlen(line));

	for (uint32_t sent = 0; err == 0 && sent < used; sent += PIECE_SIZE) {
		err = send((const char *)&events[sent], MIN(PIECE_SIZE, used - sent));
	}
	return err;
}
