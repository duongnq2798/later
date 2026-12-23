/*
 * Runs inside a machine and reads its disk while its idle time is skipped:
 *     reads DISK COUNT MICROSECONDS
 *
 * Reads a mebibyte past every cache, sleeps for MICROSECONDS, and so on COUNT
 * times. By the machine's own clock a read must take as long as it takes by the
 * host's: a hop made while the disk is being waited for makes it longer, by what
 * was skipped. Prints one line of JSON, which judge.py reads.
 */
#define _GNU_SOURCE
#include "host.h"

#define BLOCK (1 << 20)

static int by_size(const void *a, const void *b)
{
	int64_t x = *(const int64_t *)a, y = *(const int64_t *)b;
	return (x > y) - (x < y);
}

int main(int argc, char **argv)
{
	int count = argc == 4 ? atoi(argv[2]) : 0;
	if (count < 1) {
		fprintf(stderr, "reads DISK COUNT MICROSECONDS\n");
		return 2;
	}
	int disk = open(argv[1], O_RDONLY | O_DIRECT);
	if (disk < 0) {
		perror(argv[1]);
		return 2;
	}
	int64_t blocks = lseek(disk, 0, SEEK_END) / BLOCK;
	int64_t *took = calloc(count, sizeof *took), *skipped = calloc(count, sizeof *skipped);
	void *block;
	if (blocks < 2 || !took || !skipped || posix_memalign(&block, 4096, BLOCK)) {
		fprintf(stderr, "%s is too small, or memory is short\n", argv[1]);
		return 2;
	}
	clockid_t of_host = host_clock();
	int over[6] = {0};
	static const int64_t least[6] = {10000, 50000, 100000, 500000, 1000000, 10000000};
	uint64_t at = 88172645463325252ull;
	for (int i = 0; i < count; i++) {
		at ^= at << 13;
		at ^= at >> 7;
		at ^= at << 17;
		/* By the host's from before to after, so that nothing else is in it. */
		int64_t host = read_ns(of_host), from = read_ns(CLOCK_MONOTONIC);
		if (pread(disk, block, BLOCK, (off_t)(at % (uint64_t)blocks) * BLOCK) != BLOCK) {
			perror("read");
			return 2;
		}
		took[i] = read_ns(CLOCK_MONOTONIC) - from;
		skipped[i] = took[i] - (read_ns(of_host) - host);
		for (int j = 0; j < 6; j++)
			over[j] += skipped[i] > least[j];
		usleep(atoi(argv[3]));
	}
	qsort(took, count, sizeof *took, by_size);
	qsort(skipped, count, sizeof *skipped, by_size);
	printf("{\"disk_reads\":%d,\"p50\":%lld,\"p99\":%lld,\"p100\":%lld", count, (long long)took[count / 2],
	       (long long)took[(int64_t)(count - 1) * 99 / 100], (long long)took[count - 1]);
	printf(",\"skipped\":[%lld,%lld,%lld,%lld,%lld],\"over\":[%d,%d,%d,%d,%d,%d]}\n", (long long)skipped[0],
	       (long long)skipped[count / 2], (long long)skipped[(int64_t)(count - 1) * 99 / 100],
	       (long long)skipped[(int64_t)(count - 1) * 999 / 1000], (long long)skipped[count - 1], over[0], over[1], over[2],
	       over[3], over[4], over[5]);
	return 0;
}
