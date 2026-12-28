/*
 * Three threads hand data on: measure -> process -> send. The amount of work changes every
 * PHASE_SECONDS between light, normal, and heavy, always in this order.
 *
 * There is nothing of the Runtime Inspector here. docs/demos.md says how to look at it.
 */

#include <string.h>

#include <zephyr/kernel.h>
#include <zephyr/stats/stats.h>

#define PERIOD_MS     10
#define PHASE_SECONDS 15

#define MOST_SAMPLES 32 /* in the average */
#define MOST_RESULTS 16 /* that wait for an answer */

struct phase {
	uint32_t process_us; /* of CPU time in each period */
	uint32_t send_us;
	size_t samples; /* in the average */
	size_t result_bytes;
};

static const struct phase phases[] = {
	{.process_us = 500, .send_us = 500, .samples = 4, .result_bytes = 32},
	{.process_us = 2500, .send_us = 1000, .samples = 12, .result_bytes = 128},
	{.process_us = 5000, .send_us = 1500, .samples = 28, .result_bytes = 384},
};

STATS_SECT_START(pipeline)
STATS_SECT_ENTRY32(phase) /* 0: light, 1: normal, 2: heavy */
STATS_SECT_ENTRY32(measured)
STATS_SECT_ENTRY32(sent)
STATS_SECT_ENTRY32(sent_bytes)
STATS_SECT_ENTRY32(dropped)
STATS_SECT_END;
STATS_NAME_START(pipeline)
STATS_NAME(pipeline, phase)
STATS_NAME(pipeline, measured)
STATS_NAME(pipeline, sent)
STATS_NAME(pipeline, sent_bytes)
STATS_NAME(pipeline, dropped)
STATS_NAME_END(pipeline);
static STATS_SECT_DECL(pipeline) pipeline;

struct sample {
	uint32_t value[8];
};

struct result {
	size_t bytes;
	uint8_t data[];
};

K_MEM_SLAB_DEFINE_STATIC(samples_slab, sizeof(struct sample), MOST_SAMPLES + 8, 4);
K_HEAP_DEFINE(results_heap, 8192);
K_MSGQ_DEFINE(to_process, sizeof(struct sample *), 4, 4);
K_MSGQ_DEFINE(to_send, sizeof(struct result *), 4, 4);

static const struct phase *current_phase(void)
{
	size_t number = k_uptime_seconds() / PHASE_SECONDS % ARRAY_SIZE(phases);

	STATS_SET(pipeline, phase, number);
	return &phases[number];
}

static void measure(void *p1, void *p2, void *p3)
{
	struct k_timer timer;

	k_timer_init(&timer, NULL, NULL);
	k_timer_start(&timer, K_MSEC(PERIOD_MS), K_MSEC(PERIOD_MS));
	while (true) {
		struct sample *sample;

		k_timer_status_sync(&timer);
		if (k_mem_slab_alloc(&samples_slab, (void **)&sample, K_NO_WAIT) != 0) {
			STATS_INC(pipeline, dropped);
			continue;
		}
		memset(sample, 0, sizeof(*sample));
		if (k_msgq_put(&to_process, &sample, K_NO_WAIT) != 0) {
			k_mem_slab_free(&samples_slab, sample);
			STATS_INC(pipeline, dropped);
			continue;
		}
		STATS_INC(pipeline, measured);
	}
}

/* Averages the newest samples, so it keeps that many. */
static void process(void *p1, void *p2, void *p3)
{
	struct sample *kept[MOST_SAMPLES];
	size_t count = 0;

	while (true) {
		struct result *result;
		struct sample *sample;

		(void)k_msgq_get(&to_process, &sample, K_FOREVER);

		const struct phase *phase = current_phase();

		while (count >= phase->samples) {
			k_mem_slab_free(&samples_slab, kept[0]);
			count--;
			memmove(&kept[0], &kept[1], count * sizeof(kept[0]));
		}
		kept[count++] = sample;
		k_busy_wait(phase->process_us); /* stands for the calculation */

		result = k_heap_alloc(&results_heap, sizeof(*result) + phase->result_bytes,
				      K_NO_WAIT);
		if (result == NULL) {
			STATS_INC(pipeline, dropped);
			continue;
		}
		result->bytes = phase->result_bytes;
		if (k_msgq_put(&to_send, &result, K_NO_WAIT) != 0) {
			k_heap_free(&results_heap, result);
			STATS_INC(pipeline, dropped);
		}
	}
}

/* Keeps the newest results until their answers would have come. */
static void send(void *p1, void *p2, void *p3)
{
	struct result *waiting[MOST_RESULTS] = {0};
	size_t next = 0;

	while (true) {
		struct result *result;

		(void)k_msgq_get(&to_send, &result, K_FOREVER);
		k_busy_wait(current_phase()->send_us); /* stands for the driver of a radio */
		STATS_INC(pipeline, sent);
		STATS_INCN(pipeline, sent_bytes, result->bytes);

		k_heap_free(&results_heap, waiting[next]);
		waiting[next] = result;
		next = (next + 1) % ARRAY_SIZE(waiting);
	}
}

K_THREAD_DEFINE(measure_thread, 1024, measure, NULL, NULL, NULL, 3, 0, K_TICKS_FOREVER);
K_THREAD_DEFINE(process_thread, 1024, process, NULL, NULL, NULL, 5, 0, K_TICKS_FOREVER);
K_THREAD_DEFINE(send_thread, 1024, send, NULL, NULL, NULL, 6, 0, K_TICKS_FOREVER);

int main(void)
{
	(void)STATS_INIT_AND_REG(pipeline, STATS_SIZE_32, "pipeline");
	k_thread_start(measure_thread);
	k_thread_start(process_thread);
	k_thread_start(send_thread);
	return 0;
}
