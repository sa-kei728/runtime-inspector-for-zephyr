/*
 * Starts tracing with the shell command of Zephyr, without the Host and the agent.
 *
 * The trace goes to the recorder of the agent, which then must be ready for events although
 * zri_trace_start() has never run (D-168).
 */

#include <zephyr/kernel.h>
#include <zephyr/shell/shell.h>
#include <zephyr/sys/printk.h>

#include <tracing_core.h>

static void enable_tracing(void *p1, void *p2, void *p3)
{
	const int err = shell_execute_cmd(NULL, "tracing enable");

	k_sleep(K_MSEC(100)); /* each switch to another thread is an event */
	if (err == 0 && is_tracing_enabled()) {
		printk("tracing enabled by the shell\n");
	}
}

/* Late enough for the shell to be ready. */
K_THREAD_DEFINE(shell_tracing, 2048, enable_tracing, NULL, NULL, NULL, 7, 0, 500);
