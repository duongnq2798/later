/*
 * Runs inside a machine and looks at its clocks while its idle time is skipped:
 *     ticks TIMERS SECONDS SEED
 *
 * - Every read of the clocks is made under one lock, whichever processor makes
 *   it, and must not be before the read made just before it: a step back on or
 *   between processors is counted for each clock.
 * - Timers of three clocks are armed for random times. Each must fire once,
 *   never early; how late it fires is kept.
 * - Two threads on each processor sleep at a steady beat, as most programs do.
 * - The kernel's own log clock, which runs on the paravirtual clock, must agree
 *   with monotonic on how much time has gone.
 *
 * Knows nothing of the skipping: a wrong hop must show in what it reads.
 * Prints one line of JSON, which judge.py reads.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/epoll.h>
#include <sys/timerfd.h>
#include <time.h>
#include <unistd.h>
#include <x86intrin.h>

#define NS 1000000000ll
enum { TSC, MONO, RAW, REAL, BOOT, CLOCKS };
static const char *names[CLOCKS] = { "tsc", "monotonic", "raw", "realtime", "boottime" };
static const clockid_t ids[CLOCKS] = { 0, CLOCK_MONOTONIC, CLOCK_MONOTONIC_RAW, CLOCK_REALTIME, CLOCK_BOOTTIME };

struct reading { int64_t at[CLOCKS]; };

static pthread_mutex_t one = PTHREAD_MUTEX_INITIALIZER;
static struct reading last;
static int last_cpu = -1;
static uint64_t reads, crossed, back[CLOCKS], back_crossing[CLOCKS];
static int64_t back_most[CLOCKS];

static int64_t clock_ns(clockid_t id)
{
	struct timespec t;
	clock_gettime(id, &t);
	return t.tv_sec * NS + t.tv_nsec;
}

static int64_t tsc_now(void)
{
	unsigned aux;
	_mm_lfence();
	int64_t t = (int64_t)__rdtscp(&aux);
	_mm_lfence();
	return t;
}

static struct reading read_clocks(void)
{
	struct reading now;
	pthread_mutex_lock(&one);
	int cpu = sched_getcpu();
	now.at[TSC] = tsc_now();
	for (int c = MONO; c < CLOCKS; c++)
		now.at[c] = clock_ns(ids[c]);
	if (last_cpu >= 0) {
		if (cpu != last_cpu)
			crossed++;
		for (int c = 0; c < CLOCKS; c++) {
			int64_t step = now.at[c] - last.at[c];
			if (step < 0) {
				back[c]++;
				if (cpu != last_cpu)
					back_crossing[c]++;
				if (-step > back_most[c])
					back_most[c] = -step;
			}
		}
	}
	reads++;
	last = now;
	last_cpu = cpu;
	pthread_mutex_unlock(&one);
	return now;
}

/* The kernel's log clock now: what it stamps on a line written to it. */
static int64_t log_clock_us(void)
{
	static int in = -1, out = -1;
	static unsigned mark;
	char line[1024], tag[64];
	if (in < 0) {
		in = open("/dev/kmsg", O_RDONLY | O_NONBLOCK);
		out = open("/dev/kmsg", O_WRONLY);
	}
	if (in < 0 || out < 0)
		return -1;
	lseek(in, 0, SEEK_END);
	int length = snprintf(tag, sizeof tag, "ticks %d %u\n", getpid(), mark++);
	if (write(out, tag, length) != length)
		return -1;
	tag[length - 1] = 0;
	for (int tries = 0; tries < 64; tries++) {
		ssize_t got = read(in, line, sizeof line - 1);
		if (got <= 0) {
			if (errno == EPIPE)
				continue;
			return -1;
		}
		line[got] = 0;
		if (strstr(line, tag)) {
			unsigned level, sequence;
			long long stamp;
			if (sscanf(line, "%u,%u,%lld,", &level, &sequence, &stamp) == 3)
				return stamp;
		}
	}
	return -1;
}

struct timer {
	int64_t due, late;
	int clock, fd, fired;
};

/* What one processor waits for. */
struct lane {
	int cpu, count;
	struct timer *timers;
	pthread_t thread;
	int64_t give_up;
	uint64_t wakes;
};

static void pin(int cpu)
{
	cpu_set_t set;
	CPU_ZERO(&set);
	CPU_SET(cpu, &set);
	if (pthread_setaffinity_np(pthread_self(), sizeof set, &set)) {
		perror("pin");
		exit(2);
	}
}

static void *lane(void *arg)
{
	struct lane *lane = arg;
	pin(lane->cpu);
	int poll = epoll_create1(0), left = lane->count;
	for (int i = 0; i < lane->count; i++) {
		struct timer *t = &lane->timers[i];
		t->fd = timerfd_create(ids[t->clock], TFD_NONBLOCK);
		struct itimerspec when = { .it_value = { t->due / NS, t->due % NS } };
		struct epoll_event event = { .events = EPOLLIN, .data.ptr = t };
		if (t->fd < 0 || timerfd_settime(t->fd, TFD_TIMER_ABSTIME, &when, NULL) ||
		    epoll_ctl(poll, EPOLL_CTL_ADD, t->fd, &event)) {
			perror("timer");
			exit(2);
		}
	}
	while (left > 0) {
		struct epoll_event ready[64];
		int64_t wait = lane->give_up - clock_ns(CLOCK_MONOTONIC);
		if (wait <= 0)
			break;
		int n = epoll_wait(poll, ready, 64, (int)(wait / 1000000 + 1));
		struct reading now = read_clocks();
		lane->wakes++;
		for (int i = 0; i < n; i++) {
			struct timer *t = ready[i].data.ptr;
			uint64_t times = 0;
			if (read(t->fd, &times, sizeof times) != sizeof times)
				continue;
			t->fired += (int)times;
			t->late = now.at[t->clock] - t->due;
			epoll_ctl(poll, EPOLL_CTL_DEL, t->fd, NULL);
			left--;
		}
	}
	return NULL;
}

/* A plain sleeper that wakes at a steady beat, as most programs have. */
struct beat {
	int cpu;
	int64_t every, until;
	pthread_t thread;
	uint64_t beats, early, over, far;
	int64_t late_most;
};

static void *beat(void *arg)
{
	struct beat *beat = arg;
	pin(beat->cpu);
	int64_t next = clock_ns(CLOCK_MONOTONIC) + beat->every;
	while (next < beat->until) {
		struct timespec when = { next / NS, next % NS };
		while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &when, NULL) == EINTR)
			;
		int64_t late = read_clocks().at[MONO] - next;
		if (late < 0)
			beat->early++;
		beat->over += late >= 1000000;
		beat->far += late >= 10000000;
		if (late > beat->late_most)
			beat->late_most = late;
		beat->beats++;
		next += beat->every;
	}
	return NULL;
}

static uint64_t seed;
static uint64_t rnd(void)
{
	seed ^= seed << 13;
	seed ^= seed >> 7;
	seed ^= seed << 17;
	return seed;
}

static int by_size(const void *a, const void *b)
{
	int64_t x = *(const int64_t *)a, y = *(const int64_t *)b;
	return (x > y) - (x < y);
}

int main(int argc, char **argv)
{
	int count = argc > 1 ? atoi(argv[1]) : 1000;
	double seconds = argc > 2 ? atof(argv[2]) : 60;
	seed = argc > 3 ? strtoull(argv[3], NULL, 10) : 1;
	seed = seed * 0x9e3779b97f4a7c15ull | 1;
	int cpus = (int)sysconf(_SC_NPROCESSORS_ONLN);
	if (count < cpus || cpus > 64) {
		fprintf(stderr, "too few timers or too many processors\n");
		return 2;
	}
	int64_t span = (int64_t)(seconds * NS), lead = NS / 2;
	struct timer *timers = calloc(count, sizeof *timers);
	struct lane lanes[64] = { 0 };
	struct beat beats[128] = { 0 };

	int64_t log_from = log_clock_us();
	struct reading from = read_clocks();
	for (int i = 0; i < count; i++) {
		static const int kinds[3] = { MONO, REAL, BOOT };
		timers[i].clock = kinds[i % 3];
		timers[i].due = from.at[timers[i].clock] + lead + (int64_t)(rnd() % (uint64_t)(span - lead));
	}
	int each = count / cpus;
	for (int c = 0; c < cpus; c++) {
		lanes[c].cpu = c;
		lanes[c].timers = timers + c * each;
		lanes[c].count = c == cpus - 1 ? count - c * each : each;
		lanes[c].give_up = from.at[MONO] + span + 5 * NS;
		for (int b = 0; b < 2; b++) {
			struct beat *steady = &beats[2 * c + b];
			steady->cpu = c;
			steady->every = b ? 1700000000ll + 13000000ll * c : 730000000ll + 7000000ll * c;
			steady->until = from.at[MONO] + span;
			pthread_create(&steady->thread, NULL, beat, steady);
		}
		pthread_create(&lanes[c].thread, NULL, lane, &lanes[c]);
	}
	uint64_t wakes = 0, beaten = 0, beat_early = 0, beat_over = 0, far = 0;
	int64_t beat_late = 0;
	for (int c = 0; c < cpus; c++) {
		pthread_join(lanes[c].thread, NULL);
		wakes += lanes[c].wakes;
	}
	for (int b = 0; b < 2 * cpus; b++) {
		pthread_join(beats[b].thread, NULL);
		beaten += beats[b].beats;
		beat_early += beats[b].early;
		beat_over += beats[b].over;
		far += beats[b].far;
		if (beats[b].late_most > beat_late)
			beat_late = beats[b].late_most;
	}
	struct reading to = read_clocks();
	int64_t log_to = log_clock_us();

	int64_t *late = calloc(count, sizeof *late);
	int fired = 0, missed = 0, early = 0, over = 0, late_by_clock[CLOCKS] = { 0 };
	for (int i = 0; i < count; i++) {
		if (!timers[i].fired) {
			missed++;
			continue;
		}
		early += timers[i].late < 0;
		over += timers[i].late >= 1000000;
		far += timers[i].late >= 10000000;
		late_by_clock[timers[i].clock] += timers[i].late >= 1000000;
		late[fired++] = timers[i].late;
	}
	qsort(late, fired, sizeof *late, by_size);
	/* The timer that so many of a thousand were no later than. */
#define PART(p) (fired ? late[(int64_t)(fired - 1) * (p) / 1000] : -1)
	int64_t mono = to.at[MONO] - from.at[MONO];
	printf("{\"cpus\":%d,\"timers\":%d,\"fired\":%d,\"missed\":%d,\"early\":%d,\"late_1ms_or_more\":%d,",
	       cpus, count, fired, missed, early, over);
	printf("\"late_ns\":{\"p0\":%lld,\"p50\":%lld,\"p90\":%lld,\"p99\":%lld,\"p100\":%lld},",
	       (long long)PART(0), (long long)PART(500), (long long)PART(900), (long long)PART(990),
	       (long long)PART(1000));
	printf("\"beats\":%llu,\"beats_early\":%llu,\"beats_late_1ms_or_more\":%llu,", (unsigned long long)beaten,
	       (unsigned long long)beat_early, (unsigned long long)beat_over);
	printf("\"any_late_10ms_or_more\":%llu,\"beat_late_most_ns\":%lld,\"wakes\":%llu,", (unsigned long long)far,
	       (long long)beat_late, (unsigned long long)wakes);
	printf("\"reads\":%llu,\"reads_crossing\":%llu,\"back\":{", (unsigned long long)reads, (unsigned long long)crossed);
	for (int c = 0; c < CLOCKS; c++)
		printf("%s\"%s\":[%llu,%llu,%lld]", c ? "," : "", names[c], (unsigned long long)back[c],
		       (unsigned long long)back_crossing[c], (long long)back_most[c]);
	printf("},\"monotonic_ns\":%lld,\"tsc\":%lld,", (long long)mono, (long long)(to.at[TSC] - from.at[TSC]));
	/* Not zero when someone set the time of day during the run: the timers
	 * of that clock that were due in the step then count as late. */
	printf("\"realtime_set_by_ns\":%lld,\"late_monotonic\":%d,\"late_realtime\":%d,\"late_boottime\":%d,",
	       (long long)(to.at[REAL] - from.at[REAL] - mono), late_by_clock[MONO], late_by_clock[REAL],
	       late_by_clock[BOOT]);
	/* Only the log clock is of another source than monotonic. */
	if (log_from < 0 || log_to < 0)
		printf("\"log_apart_ns\":null}\n");
	else
		printf("\"log_apart_ns\":%lld}\n", (long long)((log_to - log_from) * 1000 - mono));
	return 0;
}
