// The numbers that the screens judge with. The help page says them from here (docs/features/F21-help.md).

/** A stack is low when more than this share of it has been used, in percent, as in the threads command. */
export const STACK_LIMIT = 80;

/** What a comparison allows at first, as the compare command does. */
export const COMPARE_LIMITS = { percent: 10, ms: 1, bytes: 128, cpu: 1 };

/** When zri serve warns of memory that keeps falling. The numbers are those of host/zri/falling.py. */
export const FALLING = {
  secondsAtLeast: 100, // PERIOD_S * PERIODS
  leastPercent: 1, // LEAST_SHARE
  nearlyUsedUpPercent: 10, // NEARLY_USED_UP
};
