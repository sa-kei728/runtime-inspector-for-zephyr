/* Uses known amounts of the CPU, a stack, and a heap. test_f18_target.py expects these values. */

#include <zephyr/kernel.h>

#define PERIOD_MS  10
#define WORK_US    (IS_ENABLED(CONFIG_USAGE_MORE) ? 3000 : 1000)
#define STACK_USED (IS_ENABLED(CONFIG_USAGE_MORE) ? 1100 : 300)
#define HEAP_USED  (IS_ENABLED(CONFIG_USAGE_MORE) ? 1500 : 500)

K_HEAP_DEFINE(work_heap, 4096);

static void work(void *p1, void *p2, void *p3)
{
	volatile char on_stack[STACK_USED];

	while (true) {
		void *from_heap = k_heap_alloc(&work_heap, HEAP_USED, K_NO_WAIT);

		/* The compiler would leave out a memset(). */
		ARRAY_FOR_EACH(on_stack, i) {
			on_stack[i] = 1;
		}
		k_busy_wait(WORK_US);
		k_heap_free(&work_heap, from_heap);
		k_msleep(PERIOD_MS);
	}
}

K_THREAD_DEFINE(work_thread, 2048, work, NULL, NULL, NULL, 5, 0, 0);
