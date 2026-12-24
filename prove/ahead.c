/* A clock that can be put on while a program runs: a library for LD_PRELOAD, which
 * stands before the C library's clock_gettime(), gettimeofday() and time(), asks
 * the kernel, and adds as many seconds as the file $AHEAD says in eight digits. The
 * clocks of processor time are let be, and so are all timers and all waiting.
 * prove/without uses it, and none of `later` does. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

static const volatile uint64_t *digits;

__attribute__((constructor)) static void find(void)
{
	const char *name = getenv("AHEAD");
	int file = name ? open(name, O_RDONLY | O_CLOEXEC) : -1;
	void *at = mmap(NULL, 8, PROT_READ, MAP_SHARED, file, 0);

	if (at == MAP_FAILED)
		_exit(99); /* never on without the clock that was asked for */
	close(file);
	digits = at;
}

int clock_gettime(clockid_t clock, struct timespec *now)
{
	union { uint64_t all; char one[8]; } read; /* all at once, and never half of it */
	time_t ahead = 0;

	if (syscall(SYS_clock_gettime, clock, now) != 0)
		return -1;
	if (!digits || clock == CLOCK_PROCESS_CPUTIME_ID || clock == CLOCK_THREAD_CPUTIME_ID || clock < 0)
		return 0;
	read.all = *digits;
	for (int i = 0; i < 8; i++)
		ahead = ahead * 10 + (read.one[i] - '0');
	now->tv_sec += ahead;
	return 0;
}

int gettimeofday(struct timeval *restrict tv, void *restrict zone)
{
	struct timespec now;

	(void)zone;
	if (clock_gettime(CLOCK_REALTIME, &now) != 0)
		return -1;
	*tv = (struct timeval){now.tv_sec, now.tv_nsec / 1000};
	return 0;
}

time_t time(time_t *at)
{
	struct timespec now;

	if (clock_gettime(CLOCK_REALTIME, &now) != 0)
		return -1;
	if (at)
		*at = now.tv_sec;
	return now.tv_sec;
}
