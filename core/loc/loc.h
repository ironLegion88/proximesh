/* ProxiMesh positioning library (core/loc).
 *
 * C99, no dynamic allocation, no I/O, no dependency on the wire codec.
 * Units: metres for geometry, millimetres for raw ranges, milliseconds for time.
 * Contracts follow docs/engineering/plan/interfaces/IF-SPATIAL.md (PROPOSED).
 */
#ifndef PROXIMESH_LOC_H
#define PROXIMESH_LOC_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define LOC_MAX_REFS 8
#define LOC_MAX_ROUTE_PTS 16
#define LOC_MAX_CANDIDATES (2 * (LOC_MAX_ROUTE_PTS - 1))

typedef enum { LOC_LOST = 0, LOC_DEGRADED = 1, LOC_VALID = 2 } loc_validity_t;

/* Reason bits (IF-SPATIAL 4.5). */
#define LOC_R_INIT                (1u << 0)
#define LOC_R_INSUFFICIENT_RANGES (1u << 1)
#define LOC_R_GEOMETRY_POOR       (1u << 2)
#define LOC_R_RESIDUAL_HIGH       (1u << 3)
#define LOC_R_COVARIANCE_HIGH     (1u << 4)
#define LOC_R_STALE               (1u << 5)
#define LOC_R_REGISTRATION        (1u << 6)
#define LOC_R_REF_SUSPECT_USED    (1u << 7)
#define LOC_R_FILTER_DIVERGED     (1u << 8)
#define LOC_R_OUT_OF_BOUNDS       (1u << 9)
#define LOC_R_AMBIGUOUS           (1u << 10)
#define LOC_R_CALIBRATION_MISSING (1u << 11)

/* ---------------------------------------------------------------- ingest */

typedef enum {
    LOC_ING_ACCEPTED = 0,
    LOC_ING_REJ_MALFORMED,   /* reference id out of range */
    LOC_ING_REJ_STATUS,      /* device reported a non-OK status */
    LOC_ING_REJ_IMPLAUSIBLE, /* outside [min_mm, max_mm] */
    LOC_ING_REJ_RATE,        /* range-rate above limit */
    LOC_ING_REJ_DUP,         /* acquisition time not newer than the last accepted */
    LOC_ING_REJ_STALE,       /* older than max_age_ms at ingest */
    LOC_ING_RESULT_COUNT
} loc_ingest_result_t;

typedef struct {
    uint8_t ref_id;
    uint8_t status_ok;   /* adapter maps the vendor status to 1 = measurement valid */
    uint32_t range_mm;
    uint32_t t_acq_ms;   /* acquisition time, consumer clock */
} loc_range_obs_t;

typedef struct {
    uint32_t min_mm;          /* default 50 */
    uint32_t max_mm;          /* default 50000 */
    float max_rate_mm_s;      /* default 3000 (1.5 * 2 m/s class vehicle) */
    uint32_t min_dt_ms;       /* floor for the rate test, default 50 */
    uint32_t max_age_ms;      /* default 300 (T_fresh_range) */
    uint8_t resync_after;     /* accept after this many consecutive rate rejects, default 3 */
} loc_ingest_cfg_t;

typedef struct {
    uint32_t last_mm[LOC_MAX_REFS];
    uint32_t last_t_ms[LOC_MAX_REFS];
    uint8_t has_last[LOC_MAX_REFS];
    uint8_t rate_streak[LOC_MAX_REFS];
    uint32_t count[LOC_ING_RESULT_COUNT];
} loc_ingest_t;

void loc_ingest_cfg_default(loc_ingest_cfg_t *cfg);
void loc_ingest_init(loc_ingest_t *s);
loc_ingest_result_t loc_ingest(loc_ingest_t *s, const loc_ingest_cfg_t *cfg,
                               const loc_range_obs_t *obs, uint32_t now_ms);

/* ------------------------------------------------------- 2-D snapshot */

typedef struct { float x, y, z; uint8_t registered; } loc_anchor_t; /* indexed by ref_id */

typedef struct {
    uint8_t mask;                       /* bit i = range from ref i present */
    uint32_t range_mm[LOC_MAX_REFS];
    uint32_t oldest_age_ms;
    uint32_t age_spread_ms;             /* newest - oldest acquisition */
} loc_snapshot_t;

/* Collect the latest accepted range of each reference no older than max_age_ms. */
void loc_ingest_snapshot(const loc_ingest_t *s, uint32_t now_ms, uint32_t max_age_ms,
                         loc_snapshot_t *out);

typedef struct {
    float tag_z_m;           /* fixed tag height */
    float sigma_r_m;         /* range sigma, default 0.10 */
    float hdop_valid, hdop_degraded;        /* 2.0 / 5.0 */
    float resid_valid_m, resid_degraded_m;  /* 0.20 / 0.40 */
    float r95_valid_m, r95_degraded_m;      /* 0.50 / 1.00 */
    uint32_t age_valid_ms, age_lost_ms;     /* 250 / 500 */
    float fde_z;             /* positive normalised residual (positive-bias NLOS) that triggers one exclusion, default 3.0; 0 disables */
    uint8_t bounds_enable;
    float x_min, x_max, y_min, y_max;       /* arena; 0.5 m margin added */
    uint8_t max_iter;        /* default 20 */
} loc_solve_cfg_t;

typedef struct {
    float x, y;
    float pxx, pxy, pyy;     /* covariance, m^2 */
    float hdop, rms_m, r95_m;
    float resid_m[LOC_MAX_REFS];
    uint8_t used_mask, rejected_mask, n_used;
    uint8_t iterations, converged;
    loc_validity_t validity;
    uint16_t reason_bits;
} loc_fix_t;

void loc_solve_cfg_default(loc_solve_cfg_t *cfg, float tag_z_m);
/* Least squares fix from >= 3 registered anchors. Returns 0 when a position was
 * computed (check fix->validity), -1 when none could be (fix->validity = LOST). */
int loc_solve_2d(const loc_anchor_t anchors[LOC_MAX_REFS], const loc_snapshot_t *snap,
                 const loc_solve_cfg_t *cfg, loc_fix_t *fix);

/* ------------------------------------------------------------- route */

typedef struct { float x, y; } loc_pt_t;

typedef struct {
    uint8_t n;
    loc_pt_t p[LOC_MAX_ROUTE_PTS];
    float cum[LOC_MAX_ROUTE_PTS];   /* arc length at each vertex */
} loc_route_t;

/* 0 on success; -1 for n < 2, n too large or a zero-length segment. */
int loc_route_init(loc_route_t *r, const loc_pt_t *pts, uint8_t n);
float loc_route_length(const loc_route_t *r);
void loc_route_xy(const loc_route_t *r, float s, float *x, float *y);

typedef struct { float x, y, z; } loc_pt3_t;

/* Slant range model h(s); *drds receives dh/ds when non-NULL. */
float loc_route_range_model(const loc_route_t *r, const loc_pt3_t *anchor, float tag_z,
                            float s, float *drds);
/* All s on the route with h(s) = range_m, sorted ascending. Returns the count. */
uint8_t loc_route_candidates(const loc_route_t *r, const loc_pt3_t *anchor, float tag_z,
                             float range_m, float s_out[LOC_MAX_CANDIDATES]);
/* Samples |dh/ds| along the route. Returns 1 when the minimum is >= min_required. */
int loc_route_check_monotonic(const loc_route_t *r, const loc_pt3_t *anchor, float tag_z,
                              float step_m, float min_required, float *min_abs_drds);

/* ---------------------------------------------------------- ROUTE_1D */

typedef struct {
    float sigma_r_m;           /* 0.10 */
    float odo_var_per_m;       /* process variance per metre travelled, 0.0025 */
    float nis_gate;            /* 9 */
    float min_drds;            /* below this |dh/ds| the range is not used, 0.2 */
    float valid_drds;          /* geometry criterion for VALID, 0.9 */
    uint32_t t_fresh_range_ms; /* 300 */
    uint32_t t_odo_only_ms;    /* 1000 */
    float two_sigma_valid_m;   /* 0.30 */
    float two_sigma_degraded_m;/* 0.60 */
    float ambiguity_sep_m;     /* candidates closer than this are one solution, 0.10 */
    uint8_t promote_n;         /* 3 */
    uint8_t diverge_n;         /* 6 */
} loc_route1d_cfg_t;

typedef enum {
    LOC_UPD_APPLIED = 0,
    LOC_UPD_GATED,
    LOC_UPD_NO_SOLUTION,
    LOC_UPD_AMBIGUOUS_INIT,  /* several candidates and no start hint: estimator stays LOST */
    LOC_UPD_ILL_CONDITIONED, /* |dh/ds| too small to use the range */
    LOC_UPD_IGNORED          /* not initialised and no usable candidate */
} loc_route1d_update_t;

typedef struct {
    float s_m, var_s;
    uint8_t init;
    uint8_t ambiguous;               /* last update had >1 in-gate candidate */
    uint8_t lane_monotonic;
    uint8_t qualifying;              /* consecutive qualifying updates */
    uint8_t gated_streak;
    uint8_t recent_gated;            /* gated flags of last 3 updates, bit0 newest */
    uint8_t valid_latched;
    uint8_t last_ill_cond;
    uint32_t last_range_ms, last_odo_ms;
    float last_nis;
    uint32_t n_applied, n_gated;
    const loc_route_t *route;
    loc_pt3_t anchor;
    float tag_z;
    loc_route1d_cfg_t cfg;
} loc_route1d_t;

typedef struct {
    float s_m, sigma_s_m;
    float x_m, y_m;                  /* point on the route; informational only */
    float last_nis;
    loc_validity_t validity;
    uint16_t reason_bits;
} loc_route1d_est_t;

void loc_route1d_cfg_default(loc_route1d_cfg_t *cfg);
void loc_route1d_init(loc_route1d_t *e, const loc_route_t *route, const loc_pt3_t *anchor,
                      float tag_z, const loc_route1d_cfg_t *cfg);
/* Declare the start position (resolves the initial ambiguity). */
void loc_route1d_set_start(loc_route1d_t *e, float s_m, float sigma_m, uint32_t now_ms);
/* Odometry progress along the route since the last call (signed, metres). */
void loc_route1d_odometry(loc_route1d_t *e, float ds_m, uint32_t now_ms);
loc_route1d_update_t loc_route1d_range(loc_route1d_t *e, float range_m, uint32_t now_ms);
void loc_route1d_estimate(const loc_route1d_t *e, uint32_t now_ms, loc_route1d_est_t *out);

/* ------------------------------------------- ROUTE_1D reference calibration */

/* Calibration in place: the ROUTE_1D reference position (x, y; its height is given) and a
 * constant range bias b, fitted to ranges logged at known route progress s:
 * range = h(s) + b. A coarse grid picks the start, Levenberg-Marquardt refines it, then
 * ranges more than 3 RMS of the inliers (at least 0.15 m) off the fit are dropped and the
 * fit repeated until the inliers settle. A prior b ~ N(0, sigma_bias) separates b from x
 * when the reference sits on the lane line, where only x + b would be observable. On a
 * straight route the side of the reference is not observable; the fit reports one of the
 * two mirror positions, and both give the same range model. Samples with s outside
 * [0, route length] (1 mm slack) are skipped. */
#define LOC_RCAL_MAX_ITER 50

typedef struct {
    float s_m, range_m;
} loc_rcal_obs_t;

typedef struct {
    float anchor_z, tag_z;  /* heights, m */
    float sigma_r_m;        /* range noise, 0.10 */
    float sigma_bias_m;     /* prior on b around 0, 0.30 */
    float min_span_m;       /* s span the samples must cover, 1.0 */
    float max_rms_m;        /* accepted residual RMS, 0.15 */
    float valid_drds;       /* |dh/ds| the estimator needs for VALID (report), 0.9 */
    uint16_t min_obs;       /* 20 */
} loc_rcal_cfg_t;

typedef enum {
    LOC_RCAL_OK = 0,
    LOC_RCAL_TOO_FEW,       /* fewer than min_obs usable samples */
    LOC_RCAL_SPAN,          /* samples cover less than min_span_m of the route */
    LOC_RCAL_NO_CONVERGE,
    LOC_RCAL_RESIDUAL       /* fitted, but the RMS is above max_rms_m: bad ranges or wrong s */
} loc_rcal_status_t;

typedef struct {
    loc_pt3_t anchor;
    float bias_m;
    float rms_m;
    float sd_x_m, sd_y_m, sd_b_m; /* 1-sigma, scaled by the residual RMS (at least sigma_r / 5);
                                   * sd_y_m < 0: fitted on the lane line, offset not observable */
    float min_drds;               /* smallest |dh/ds| along the route with the fitted reference */
    float valid_frac;             /* share of the route where |dh/ds| >= valid_drds */
    uint16_t n_used, n_rejected, n_outside;
    uint8_t iterations;
    loc_rcal_status_t status;
} loc_rcal_result_t;

void loc_rcal_cfg_default(loc_rcal_cfg_t *cfg, float anchor_z, float tag_z);
/* Fills *out (anchor, bias and report are set whenever a fit ran) and returns out->status. */
loc_rcal_status_t loc_route_cal_fit(const loc_route_t *route, const loc_rcal_obs_t *obs, uint16_t n,
                                    const loc_rcal_cfg_t *cfg, loc_rcal_result_t *out);
const char *loc_rcal_status_name(loc_rcal_status_t s);

#ifdef __cplusplus
}
#endif
#endif
