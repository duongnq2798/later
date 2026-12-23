/*
 * Runs inside a machine and reads its date and its uptime:
 *     now
 *
 * Both go by one clock in the kernel, so that they move apart only when the
 * date is set. The date is read before and after the uptime, a hundred times,
 * and the closest pair counts: a machine that was held up between two reads
 * would look as if its date had been set. Prints one line of JSON, which
 * judge.py reads.
 */
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <time.h>

static int64_t read_ns(clockid_t id)
{
	struct timespec t;
	clock_gettime(id, &t);
	return t.tv_sec * 1000000000ll + t.tv_nsec;
}

int main(void)
{
	int64_t date = 0, uptime = 0, apart = INT64_MAX;
	for (int i = 0; i < 100; i++) {
		int64_t before = read_ns(CLOCK_REALTIME);
		int64_t up = read_ns(CLOCK_BOOTTIME);
		int64_t after = read_ns(CLOCK_REALTIME);
		/* Before it when the date was set back in between. */
		if (after < before || after - before >= apart)
			continue;
		apart = after - before;
		date = before + apart / 2;
		uptime = up;
	}
	printf("{\"date_ns\":%lld,\"uptime_ns\":%lld,\"read_within_ns\":%lld}\n", (long long)date, (long long)uptime,
	       (long long)apart);
	return 0;
}
