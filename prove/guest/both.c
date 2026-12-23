/*
 * Runs inside a machine and reads its uptime and the host's time at once:
 *     both
 *
 * The host's is read before and after, thirty times, and the closest pair
 * counts. Prints the uptime and the host's time, in nanoseconds.
 */
#define _GNU_SOURCE
#include "host.h"

int main(void)
{
	clockid_t of_host = host_clock();
	int64_t uptime = 0, host = 0, apart = INT64_MAX;
	for (int i = 0; i < 30; i++) {
		int64_t before = read_ns(of_host);
		int64_t up = read_ns(CLOCK_BOOTTIME);
		int64_t after = read_ns(of_host);
		/* Before it when the host's date was set back in between. */
		if (after < before || after - before >= apart)
			continue;
		apart = after - before;
		host = before + apart / 2;
		uptime = up;
	}
	printf("%lld %lld\n", (long long)uptime, (long long)host);
	return 0;
}
