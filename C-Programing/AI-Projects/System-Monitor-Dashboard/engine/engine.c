/*
 * PC Pulse - the C brain
 * ----------------------
 * Python sends us raw numbers, we send back smart text (as JSON).
 *
 * Two commands:
 *   ./pulsebrain UPTIME <seconds>            -> human readable uptime
 *   ./pulsebrain VERDICT <cpu> <mem> <disk> <uptime_seconds>
 *                                            -> health verdict + advice
 *
 * Example:
 *   ./pulsebrain VERDICT 12.5 40.0 60.0 189735
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ---------- Turn seconds into "2 days 3 hrs 15 min" ---------- */
static void uptime_str(long secs, char *out, int outsize)
{
    long days  = secs / 86400;
    long hours = (secs % 86400) / 3600;
    long mins  = (secs % 3600) / 60;

    if (days > 0)
        snprintf(out, outsize, "%ldd %ldh %ldm", days, hours, mins);
    else if (hours > 0)
        snprintf(out, outsize, "%ldh %ldm", hours, mins);
    else
        snprintf(out, outsize, "%ldm", mins);
}

/* ---------- One number -> a friendly label ---------- */
static const char *level(double pct)
{
    if (pct >= 90.0) return "critical";
    if (pct >= 70.0) return "high";
    if (pct >= 40.0) return "moderate";
    return "low";
}

/* ---------- Build advice list ---------- */
static void advice(double cpu, double mem, double disk, char *out, int outsize)
{
    out[0] = '\0';

    if (cpu >= 90.0)
        strncat(out, "CPU is maxed out - close heavy programs!|", outsize - strlen(out) - 1);
    else if (cpu >= 70.0)
        strncat(out, "CPU is busy - check Task Manager for the cause.|", outsize - strlen(out) - 1);

    if (mem >= 90.0)
        strncat(out, "RAM almost full - close browser tabs you don't need.|", outsize - strlen(out) - 1);
    else if (mem >= 70.0)
        strncat(out, "RAM is getting full - maybe restart some apps.|", outsize - strlen(out) - 1);

    if (disk >= 90.0)
        strncat(out, "Disk almost full - delete old files or empty the recycle bin.|", outsize - strlen(out) - 1);
    else if (disk >= 70.0)
        strncat(out, "Disk over 70 percent - think about cleaning up soon.|", outsize - strlen(out) - 1);

    if (out[0] == '\0')
        strncpy(out, "All good - your PC is happy and relaxed.|", outsize - 1);
}

int main(int argc, char **argv)
{
    if (argc < 2) {
        fprintf(stderr, "usage: pulsebrain UPTIME <secs> | VERDICT <cpu> <mem> <disk> <secs>\n");
        return 1;
    }

    if (strcmp(argv[1], "UPTIME") == 0 && argc >= 3) {
        char buf[64];
        uptime_str(atol(argv[2]), buf, sizeof(buf));
        printf("{\"uptime\":\"%s\"}\n", buf);
        return 0;
    }

    if (strcmp(argv[1], "VERDICT") == 0 && argc >= 6) {
        double cpu  = atof(argv[2]);
        double mem  = atof(argv[3]);
        double disk = atof(argv[4]);
        long   secs = atol(argv[5]);

        char up[64], tips[512];
        double worst = cpu;
        if (mem  > worst) worst = mem;
        if (disk > worst) worst = disk;

        uptime_str(secs, up, sizeof(up));
        advice(cpu, mem, disk, tips, sizeof(tips));

        /* replace the | separators with quotes for a JSON array */
        printf("{\"health\":\"%s\",\"uptime\":\"%s\",\"advice\":[",
               level(worst), up);

        int first = 1;
        char *tok = strtok(tips, "|");
        while (tok != NULL) {
            printf("%s\"%s\"", first ? "" : ",", tok);
            first = 0;
            tok = strtok(NULL, "|");
        }
        printf("]}\n");
        return 0;
    }

    fprintf(stderr, "unknown command\n");
    return 1;
}