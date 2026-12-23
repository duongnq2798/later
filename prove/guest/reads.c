/*
 * Runs inside a machine and reads its disk while its idle time is skipped:
 *     reads DISK SECONDS MICROSECONDS
 *
 * Reads four mebibytes past every cache, sleeps for MICROSECONDS, and so on for
 * SECONDS by the machine's own clock. No time may be skipped while the disk is
 * being waited for: a read must take as long by the machine's clock as by the
 * host's. Counts those that took over 100 us longer by the machine's.
 * Prints one line of JSON, which judge.py reads.
 */
#define _GNU_SOURCE
#include "host.h"

#define BLOCK (4 << 20)

static int by_size(const void *a, const void *b)
{
	int64_t x = *(const int64_t *)a, y = *(const int64_t *)b;
	return (x > y) - (x < y);
}

int main(int argc, char **argv)
{
	int64_t span = argc == 4 ? atoll(argv[2]) * 1000000000 : 0;
	int pause = argc == 4 ? atoi(argv[3]) : 0;
	if (span < 1 || pause < 1) {
		fprintf(stderr, "reads DISK SECONDS MICROSECONDS\n");
		return 2;
	}
	int disk = open(argv[1], O_RDONLY | O_DIRECT);
	if (disk < 0) {
		perror(argv[1]);
		return 2;
	}
	int64_t blocks = lseek(disk, 0, SEEK_END) / BLOCK;
	/* There cannot be more of them than pauses. */
	int64_t most = span / 1000 / pause + 1, count = 0, skipped_in = 0, skipped_most = 0;
	int64_t *took = calloc(most, sizeof *took);
	void *block;
	if (blocks < 2 || !took || posix_memalign(&block, 4096, BLOCK)) {
		fprintf(stderr, "%s is too small, or memory is short\n", argv[1]);
		return 2;
	}
	clockid_t of_host = host_clock();
	uint64_t at = 88172645463325252ull;
	int64_t end = read_ns(CLOCK_MONOTONIC) + span;
	do {
		at ^= at << 13;
		at ^= at >> 7;
		at ^= at << 17;
		/* The host's is read around the machine's: what else is done only takes from the difference. */
		int64_t host = read_ns(of_host), from = read_ns(CLOCK_MONOTONIC);
		if (pread(disk, block, BLOCK, (off_t)(at % (uint64_t)blocks) * BLOCK) != BLOCK) {
			perror("read");
			return 2;
		}
		took[count] = read_ns(CLOCK_MONOTONIC) - from;
		int64_t skipped = took[count++] - (read_ns(of_host) - host);
		skipped_in += skipped > 100000;
		if (skipped > skipped_most)
			skipped_most = skipped;
		usleep(pause);
	} while (count < most && read_ns(CLOCK_MONOTONIC) < end);
	qsort(took, count, sizeof *took, by_size);
	printf("{\"disk_reads\":%lld,\"skipped_in\":%lld,\"skipped_most\":%lld,\"p50\":%lld,\"p99\":%lld,\"p100\":%lld}\n",
	       (long long)count, (long long)skipped_in, (long long)skipped_most, (long long)took[count / 2],
	       (long long)took[(count - 1) * 99 / 100], (long long)took[count - 1]);
	return 0;
}
