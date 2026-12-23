/*
 * Runs inside a machine and reads its disk while its idle time is skipped:
 *     reads DISK COUNT MICROSECONDS
 *
 * Reads a mebibyte past every cache, sleeps for MICROSECONDS, and so on COUNT
 * times. By the machine's own clock a read must take as long as it takes when
 * no time is skipped: a hop made while the disk is being waited for shows as a
 * long read. Prints one line of JSON, which judge.py reads.
 */
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

static size_t BLOCK = 1 << 20;

static int64_t now(void)
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * 1000000000ll + t.tv_nsec;
}

static int by_size(const void *a, const void *b)
{
	int64_t x = *(const int64_t *)a, y = *(const int64_t *)b;
	return (x > y) - (x < y);
}

int main(int argc, char **argv)
{
	int count = argc >= 4 ? atoi(argv[2]) : 0;
	if (argc == 5)
		BLOCK = (size_t)atoi(argv[4]) << 20;
	if (count < 1) {
		fprintf(stderr, "reads DISK COUNT MICROSECONDS\n");
		return 2;
	}
	int disk = open(argv[1], O_RDONLY | O_DIRECT);
	if (disk < 0) {
		perror(argv[1]);
		return 2;
	}
	int64_t blocks = lseek(disk, 0, SEEK_END) / (int64_t)BLOCK;
	int64_t *took = calloc(count, sizeof *took);
	void *block;
	if (blocks < 2 || !took || posix_memalign(&block, 4096, BLOCK)) {
		fprintf(stderr, "%s is too small, or memory is short\n", argv[1]);
		return 2;
	}
	int over_10ms = 0, over_50ms = 0;
	uint64_t at = 88172645463325252ull;
	for (int i = 0; i < count; i++) {
		at ^= at << 13;
		at ^= at >> 7;
		at ^= at << 17;
		int64_t from = now();
		if (pread(disk, block, BLOCK, (off_t)(at % (uint64_t)blocks) * (off_t)BLOCK) != (ssize_t)BLOCK) {
			perror("read");
			return 2;
		}
		took[i] = now() - from;
		over_10ms += took[i] > 10000000;
		over_50ms += took[i] > 50000000;
		usleep(atoi(argv[3]));
	}
	qsort(took, count, sizeof *took, by_size);
	printf("{\"disk_reads\":%d,\"over_10ms\":%d,\"over_50ms\":%d,\"p50\":%lld,\"p99\":%lld,\"p100\":%lld}\n", count,
	       over_10ms, over_50ms, (long long)took[count / 2], (long long)took[(int64_t)(count - 1) * 99 / 100],
	       (long long)took[count - 1]);
	return 0;
}
