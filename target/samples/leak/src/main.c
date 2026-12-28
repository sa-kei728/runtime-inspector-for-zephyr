/*
 * A thread handles ten messages in a second, and makes two mistakes:
 *
 * - It does not give the memory of messages with an error back.
 * - It reads nested messages with a function that calls itself, and does not limit the depth. The
 *   messages get deeper over time, and so does its use of the stack.
 *
 * CONFIG_LEAK_FIXED=y builds it without them.
 *
 * There is nothing of the Runtime Inspector here. docs/demos.md says how to look at it.
 */

#include <string.h>

#include <zephyr/kernel.h>
#include <zephyr/stats/stats.h>

#define PERIOD_MS     100
#define MESSAGE_BYTES 40
#define ERROR_EVERY   5 /* messages */

/* So that the demo itself goes on: at this depth, the stack is nearly full, but does not overflow.
 */
#define DEEPEST_MESSAGE 14
#define DEPTH_LIMIT     4 /* of the version without the mistakes */

STATS_SECT_START(messages)
STATS_SECT_ENTRY32(handled)
STATS_SECT_ENTRY32(with_error)
STATS_SECT_ENTRY32(too_deep)
STATS_SECT_ENTRY32(no_memory)
STATS_SECT_END;
STATS_NAME_START(messages)
STATS_NAME(messages, handled)
STATS_NAME(messages, with_error)
STATS_NAME(messages, too_deep)
STATS_NAME(messages, no_memory)
STATS_NAME_END(messages);
static STATS_SECT_DECL(messages) messages;

K_HEAP_DEFINE(messages_heap, CONFIG_LEAK_HEAP_SIZE);

/* Reads a message with this many messages inside each other. */
static __noinline uint32_t read_nested(uint32_t depth)
{
	volatile uint8_t copy[104];
	uint32_t sum;

	memset((void *)copy, (int)depth, sizeof(copy));
	sum = depth > 1 ? read_nested(depth - 1) : 0;
	return sum + copy[depth % sizeof(copy)];
}

static void handle(uint32_t number)
{
	uint32_t depth =
		MIN(1 + k_uptime_seconds() / CONFIG_LEAK_SECONDS_PER_LEVEL, DEEPEST_MESSAGE);
	void *message = k_heap_alloc(&messages_heap, MESSAGE_BYTES, K_NO_WAIT);

	if (message == NULL) {
		STATS_INC(messages, no_memory);
		return;
	}
	if (IS_ENABLED(CONFIG_LEAK_FIXED) && depth > DEPTH_LIMIT) {
		STATS_INC(messages, too_deep);
		k_heap_free(&messages_heap, message);
		return;
	}
	(void)read_nested(depth);
	if (number % ERROR_EVERY == 0) {
		STATS_INC(messages, with_error);
		if (!IS_ENABLED(CONFIG_LEAK_FIXED)) {
			return; /* The mistake: nobody frees the message. */
		}
	}
	k_heap_free(&messages_heap, message);
	STATS_INC(messages, handled);
}

static void reader(void *p1, void *p2, void *p3)
{
	for (uint32_t number = 1;; number++) {
		handle(number);
		k_msleep(PERIOD_MS);
	}
}

K_THREAD_DEFINE(reader_thread, 2048, reader, NULL, NULL, NULL, 5, 0, K_TICKS_FOREVER);

int main(void)
{
	(void)STATS_INIT_AND_REG(messages, STATS_SIZE_32, "messages");
	k_thread_start(reader_thread);
	return 0;
}
