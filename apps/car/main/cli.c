#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "cal.h"
#include "car_config.h"
#include "car_ctl.h"
#include "car_pins.h"
#include "car_link.h"
#include "esp_console.h"
#include "esp_timer.h"
#include "motor.h"
#include "nav.h"
#include "power.h"
#include "safety.h"
#include "uwb.h"

static int cmd_status(int argc, char **argv) {
    (void)argc; (void)argv;
    nav_state_t n; nav_get(&n);
    if (CAR_NO_WHEELS) printf("NO-WHEELS bench image: stall check OFF\n");
    uint32_t f = safety_faults();
    printf("mode=%s armed=%d stop=%d faults=0x%x%s%s%s run_enable=%d nsleep=%d nfault=%s (latched %" PRIu32 ")\n",
           g_ctl.bench ? "BENCH" : "AUTO", g_ctl.armed, g_ctl.stop_cmd, (unsigned)f, (f & FAULT_STALL) ? " stall" : "",
           (f & FAULT_DRIVER) ? " driver" : "", (f & FAULT_ESTOP) ? " estop" : "", safety_run_enable_valid(),
           (int)motor_nsleep_is_high(),
           CAR_PIN_NFAULT < 0 ? "none" : (safety_nfault_low() ? "LOW" : "high"), safety_nfault_events());
    printf("v_l=%.3f v_r=%.3f m/s  s=%.3f m (odo %.3f) known=%d fusion=%d sigma=%.3f\n", (double)n.v_l, (double)n.v_r,
           (double)n.s_m, (double)n.s_odo_m, n.progress_known, n.fusion, (double)n.sigma_s_m);
    printf("wheels m/s: fl=%.3f rl=%.3f fr=%.3f rr=%.3f  counts: fl=%" PRId64 " rl=%" PRId64 " fr=%" PRId64
           " rr=%" PRId64 "  disagree: l=%d (%" PRIu32 ") r=%d (%" PRIu32 ")\n",
           (double)n.v_w[WHEEL_FL], (double)n.v_w[WHEEL_RL], (double)n.v_w[WHEEL_FR], (double)n.v_w[WHEEL_RR],
           n.count[WHEEL_FL], n.count[WHEEL_RL], n.count[WHEEL_FR], n.count[WHEEL_RR], n.disagree[SIDE_L],
           n.disagree_events[SIDE_L], n.disagree[SIDE_R], n.disagree_events[SIDE_R]);
    power_state_t p; power_get(&p);
    if (!p.checked) printf("power: rail and battery not checked (no-wheels image)\n");
    else if (!p.sense_ok) printf("power: sense not running, arming refused\n");
    else
        printf("power: vbat=%.2f V%s rail=%.2f V %s%s\n", (double)p.vbat_mv / 1000.0, p.vbat_low ? " LOW" : "",
               (double)p.rail_mv / 1000.0, p.rail_on ? "on" : "OFF (kill switch)",
               p.calibrated ? "" : " (uncalibrated ADC)");
    car_link_print();
    uwb_print();
    return 0;
}

static int cmd_arm(int argc, char **argv) {
    (void)argc; (void)argv;
    arm_block_t b = car_arm();
    if (b != ARM_OK) {
        printf("refused: %s\n", arm_block_text(b));
        return 1;
    }
    printf("armed (drivers still need run_enable)\n");
    return 0;
}
static int cmd_disarm(int argc, char **argv) {
    (void)argc; (void)argv;
    car_disarm();
    printf("disarmed, drivers off\n");
    return 0;
}
static int cmd_stop(int argc, char **argv) {
    (void)argc; (void)argv;
    g_ctl.bench_run = false; g_ctl.stop_cmd = true; safety_expire_now(); safety_disable_drivers();
    printf("stopped: run_enable cleared, nSLEEP low (use 'arm' to clear STOP)\n");
    return 0;
}
static int cmd_bench(int argc, char **argv) {
    if (argc < 2) { printf("bench on|off (wheels must be off the ground)\n"); return 1; }
    if (!strcmp(argv[1], "on")) { g_ctl.bench = true; printf("BENCH mode on: wheels must be OFF THE GROUND\n"); }
    else { g_ctl.bench = false; g_ctl.bench_run = false; safety_expire_now(); printf("BENCH mode off\n"); }
    return 0;
}
/* Bench spin and duty: the stub link feeds run_enable once for ttl, then it lapses (G15 timing).
 * With the mesh link run_enable comes only from the coordinator's ZONE_STATUS. */
static void bench_run_enable(uint32_t ttl_ms) {
#ifdef CAR_LINK_STUB
    car_link_stub_run(ttl_ms);
#else
    (void)ttl_ms;
    if (!safety_run_enable_valid()) printf("no run_enable from the coordinator: the wheels stay off\n");
#endif
}

/* spin <mm/s> [ttl_ms]: closed-loop wheel speed, run_enable fed once for ttl then left to expire */
static int cmd_spin(int argc, char **argv) {
    if (!g_ctl.bench) { printf("refused: 'bench on' first\n"); return 1; }
    if (!g_ctl.armed) { printf("refused: 'arm' first\n"); return 1; }
    if (argc < 2) { printf("spin <mm/s> [ttl_ms]\n"); return 1; }
    float v = (float)atoi(argv[1]) / 1000.0f;
    uint32_t ttl = argc > 2 ? (uint32_t)atoi(argv[2]) : CAR_BENCH_DEFAULT_TTL_MS;
    if (v > CAR_BENCH_MAX_MPS) v = CAR_BENCH_MAX_MPS;
    if (v < -CAR_BENCH_MAX_MPS) v = -CAR_BENCH_MAX_MPS;
    g_ctl.bench_mps = v; g_ctl.bench_open_loop = false; g_ctl.bench_run = true;
    bench_run_enable(ttl);
    printf("spin %.3f m/s, run_enable for %" PRIu32 " ms\n", (double)v, ttl);
    return 0;
}
/* duty <percent> [ttl_ms]: open loop, for characterising feed-forward */
static int cmd_duty(int argc, char **argv) {
    if (!g_ctl.bench || !g_ctl.armed) { printf("refused: needs 'bench on' and 'arm'\n"); return 1; }
    if (argc < 2) { printf("duty <percent> [ttl_ms]\n"); return 1; }
    float d = (float)atoi(argv[1]) / 100.0f;
    uint32_t ttl = argc > 2 ? (uint32_t)atoi(argv[2]) : CAR_BENCH_DEFAULT_TTL_MS;
    if (d > CAR_DUTY_MAX) d = CAR_DUTY_MAX;
    if (d < -CAR_DUTY_MAX) d = -CAR_DUTY_MAX;
    g_ctl.bench_duty = d; g_ctl.bench_open_loop = true; g_ctl.bench_run = true;
    bench_run_enable(ttl);
    printf("duty %.0f%%, run_enable for %" PRIu32 " ms\n", (double)(d * 100.0f), ttl);
    return 0;
}
static int cmd_loserun(int argc, char **argv) {
    (void)argc; (void)argv;
    safety_expire_now();
    printf("run_enable lost now; see 'report' for T_stop and T_halt\n");
    return 0;
}
static int cmd_report(int argc, char **argv) {
    (void)argc; (void)argv;
    car_stop_trace_t t; safety_trace_get(&t);
    if (!t.pending) { printf("no expiry measured yet\n"); return 0; }
    printf("t_expiry_us=%" PRId64 "\n", t.t_expiry_us);
    if (t.nsleep_done) printf("t_nsleep_low_us=%" PRId64 "  T_stop=%" PRId64 " us (budget %d)\n", t.t_nsleep_low_us,
                              t.t_nsleep_low_us - t.t_expiry_us, CAR_T_STOP_BUDGET_US);
    else printf("nSLEEP not yet low (expiry pending)\n");
    if (t.halt_done) printf("t_halt_us=%" PRId64 "  T_halt=%" PRId64 " us (budget %d)\n", t.t_halt_us,
                            t.t_halt_us - t.t_expiry_us, CAR_T_HALT_BUDGET_US);
    else printf("wheels not yet measured stationary\n");
    return 0;
}
#ifdef CAR_LINK_STUB
/* Stub link injection for rehearsal: run <ttl_ms>, coord 0|1, lease <ms>, ack 0|1 */
static int cmd_run(int argc, char **argv) { car_link_stub_run(argc > 1 ? (uint32_t)atoi(argv[1]) : 2000); return 0; }
static int cmd_coord(int argc, char **argv) { car_link_stub_coord(argc > 1 && atoi(argv[1])); return 0; }
static int cmd_lease(int argc, char **argv) { car_link_stub_lease(argc > 1 ? (uint32_t)atoi(argv[1]) : 0); return 0; }
static int cmd_ack(int argc, char **argv) { car_link_stub_ack(argc > 1 && atoi(argv[1])); return 0; }
#else
/* set node_id <1-239> | set channel <1-13>: stored in NVS, applied after a reset */
static int cmd_set(int argc, char **argv) {
    char *end = NULL;
    long v = argc == 3 ? strtol(argv[2], &end, 10) : 0;
    if (argc != 3 || !*argv[2] || *end || car_link_cfg_set(argv[1], v) != 0) {
        printf("error: set node_id <1-239> | set channel <1-13>\n");
        return 1;
    }
    printf("ok %s=%ld (reset to apply)\n", argv[1], v);
    return 0;
}
#endif
/* start <s_m>: declare the route progress at the start mark */
#ifndef CAR_LINK_STUB
static int cmd_links(int argc, char **argv) { return car_link_links(argc > 1 ? argv[1] : NULL); }
#endif

static int cmd_start(int argc, char **argv) { nav_set_start(argc > 1 ? (float)atof(argv[1]) : 0.0f); printf("progress set\n"); return 0; }
static int cmd_range(int argc, char **argv) { if (argc > 1) nav_on_range_mm((uint32_t)atoi(argv[1])); return 0; }
/* uwb | uwb raw [n] | uwb on|off */
static int cmd_uwb(int argc, char **argv) {
    if (argc == 1) {
        uwb_print();
        return 0;
    }
    if (!strcmp(argv[1], "raw")) {
        uwb_dump(argc > 2 ? (unsigned)atoi(argv[2]) : 10u);
        return 0;
    }
    if ((!strcmp(argv[1], "on") || !strcmp(argv[1], "off")) && uwb_cfg_set(!strcmp(argv[1], "on")) == 0) {
        printf("ok uwb=%s (reset to apply)\n", argv[1]);
        return 0;
    }
    printf("error: uwb | uwb raw [n] | uwb on|off\n");
    return 1;
}

void cli_start(void) {
    esp_console_repl_t *repl = NULL;
    esp_console_repl_config_t rc = ESP_CONSOLE_REPL_CONFIG_DEFAULT();
    rc.prompt = "car> ";
    esp_console_dev_usb_serial_jtag_config_t hw = ESP_CONSOLE_DEV_USB_SERIAL_JTAG_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_console_new_repl_usb_serial_jtag(&hw, &rc, &repl));
    esp_console_register_help_command();
    static const esp_console_cmd_t cmds[] = {
        {.command = "status", .help = "print state", .func = cmd_status},
        {.command = "arm", .help = "operator arm if rail, battery and driver are ok; clears faults and STOP", .func = cmd_arm},
        {.command = "disarm", .help = "disarm and disable drivers", .func = cmd_disarm},
        {.command = "stop", .help = "stop now, drivers off", .func = cmd_stop},
        {.command = "bench", .help = "bench on|off (wheels off the ground)", .func = cmd_bench},
        {.command = "spin", .help = "spin <mm/s> [ttl_ms] closed-loop (bench)", .func = cmd_spin},
        {.command = "duty", .help = "duty <percent> [ttl_ms] open-loop (bench)", .func = cmd_duty},
        {.command = "loserun", .help = "simulate run_enable loss now", .func = cmd_loserun},
        {.command = "report", .help = "print T_stop / T_halt timestamps", .func = cmd_report},
#ifdef CAR_LINK_STUB
        {.command = "run", .help = "stub link: feed run_enable <ttl_ms>", .func = cmd_run},
        {.command = "coord", .help = "stub link: coord 0|1 (fresh for 600 ms)", .func = cmd_coord},
        {.command = "lease", .help = "stub link: lease <remaining_ms>, 0 clears", .func = cmd_lease},
        {.command = "ack", .help = "stub link: release acked 0|1", .func = cmd_ack},
#else
        {.command = "set", .help = "set node_id <1-239> | set channel <1-13> (NVS, after reset)", .func = cmd_set},
        {.command = "links", .help = "links [all|<node>,<node>,...]: accepted transmitters, saved and applied at once",
         .func = cmd_links},
#endif
        {.command = "start", .help = "set route progress s0 [m] at the start mark", .func = cmd_start},
        {.command = "range", .help = "inject a BU03 range <mm>", .func = cmd_range},
        {.command = "uwb", .help = "BU03 reader: uwb | uwb raw [n] (hex dump) | uwb on|off (NVS, after reset)",
         .func = cmd_uwb},
        {.command = "cal", .help = "lane reference calibration: cal | cal start | cal mark <s_m> | cal solve | cal save | "
                                   "cal clear", .func = cal_cli},
    };
    for (size_t i = 0; i < sizeof cmds / sizeof cmds[0]; i++) ESP_ERROR_CHECK(esp_console_cmd_register(&cmds[i]));
    ESP_ERROR_CHECK(esp_console_start_repl(repl));
}
