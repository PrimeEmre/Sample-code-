// AI-powered Weather Forecaster
// Linear regression trained with gradient descent.
// Learns: (today's temp, humidity, wind) -> tomorrow's temperature CHANGE.
//
// Predicting the change instead of the absolute temperature means the trivial
// "tomorrow = today" answer is 0, so the weights have to earn their keep.

#include <stdio.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

#define N_FEATURES 6
#define L2 1e-3          // ridge penalty, keeps weights small on tiny data

typedef struct {
    double temperature;   // today, in C
    double humidity;      // today, in %
    double wind_speed;    // today, in km/h
    double next_temp;     // tomorrow's temperature (the label we learn to predict)
} WeatherData;

typedef struct {
    double w[N_FEATURES];
    double bias;
    double mean[N_FEATURES];   
    double std[N_FEATURES];
    double residual_std;       
} Model;

static double dew_point(double t, double rh) {
    const double a = 17.27, b = 237.7;
    if (rh < 1.0) rh = 1.0;
    if (rh > 100.0) rh = 100.0;
    double g = a * t / (b + t) + log(rh / 100.0);
    return b * g / (a - g);
}

static void get_features(const WeatherData *d, double out[N_FEATURES]) {
    out[0] = d->temperature;
    out[1] = d->humidity;
    out[2] = d->wind_speed;
    out[3] = dew_point(d->temperature, d->humidity);
    out[4] = d->temperature * d->humidity / 100.0;
    out[5] = d->humidity * d->wind_speed / 100.0;
}

static double target(const WeatherData *d) { return d->next_temp - d->temperature; }

// Scale each feature to mean 0, std 1 so gradient descent converges quickly.
static void compute_scaling(Model *m, const WeatherData data[], int size) {
    for (int j = 0; j < N_FEATURES; j++) {
        double sum = 0, sumsq = 0;
        for (int i = 0; i < size; i++) {
            double f[N_FEATURES];
            get_features(&data[i], f);
            sum += f[j];
            sumsq += f[j] * f[j];
        }
        m->mean[j] = sum / size;
        double var = sumsq / size - m->mean[j] * m->mean[j];
        m->std[j] = var > 0.0 ? sqrt(var) : 1.0;
        if (m->std[j] < 1e-9) m->std[j] = 1.0;
    }
}

// Predicted change in temperature, not the temperature itself.
static double predict_delta(const Model *m, double temp, double hum, double wind) {
    WeatherData d = { temp, hum, wind, 0.0 };
    double f[N_FEATURES];
    get_features(&d, f);
    double y = m->bias;
    for (int j = 0; j < N_FEATURES; j++)
        y += m->w[j] * (f[j] - m->mean[j]) / m->std[j];
    return y;
}

// Forecast = today's temperature plus the learned change.
static double forecast(const Model *m, double temp, double hum, double wind) {
    return temp + predict_delta(m, temp, hum, wind);
}

static double mean_squared_error(const Model *m, const WeatherData data[], int size) {
    double total = 0;
    for (int i = 0; i < size; i++) {
        double err = predict_delta(m, data[i].temperature, data[i].humidity, data[i].wind_speed)
                     - target(&data[i]);
        total += err * err;
    }
    return total / size;
}

// MAE, RMSE and skill vs persistence (the "tomorrow = today" baseline).
// Skill <= 0 means the model is no better than doing nothing.
static void evaluate(const Model *m, const WeatherData d[], int n, const char *name) {
    double se = 0, ae = 0, base = 0;
    for (int i = 0; i < n; i++) {
        double p = forecast(m, d[i].temperature, d[i].humidity, d[i].wind_speed);
        double e = p - d[i].next_temp;
        se += e * e;
        ae += fabs(e);
        base += (d[i].next_temp - d[i].temperature) * (d[i].next_temp - d[i].temperature);
    }
    double skill = base > 1e-12 ? 100.0 * (1.0 - se / base) : 0.0;
    printf("  %-12s %6.2f %8.2f %+10.1f%%\n", name, ae / n, sqrt(se / n), skill);
}

static void train(Model *m, const WeatherData data[], int size,
                  const WeatherData val[], int n_val, int epochs, double lr) {
    compute_scaling(m, data, size);
    for (int j = 0; j < N_FEATURES; j++) m->w[j] = 0.0;
    m->bias = 0.0;

    double best_val = INFINITY;
    double best_w[N_FEATURES] = {0}, best_b = 0.0;
    int every = epochs / 5 > 0 ? epochs / 5 : 1;

    for (int e = 0; e < epochs; e++) {
        double grad_w[N_FEATURES] = {0};
        double grad_b = 0;

        for (int i = 0; i < size; i++) {
            double err = predict_delta(m, data[i].temperature, data[i].humidity, data[i].wind_speed)
                         - target(&data[i]);
            double f[N_FEATURES];
            get_features(&data[i], f);
            for (int j = 0; j < N_FEATURES; j++)
                grad_w[j] += err * (f[j] - m->mean[j]) / m->std[j];
            grad_b += err;
        }

        for (int j = 0; j < N_FEATURES; j++)
            m->w[j] -= lr * (grad_w[j] / size + L2 * m->w[j]);
        m->bias -= lr * grad_b / size;

        // Early stopping: keep the weights that generalise best, not the last ones.
        if (n_val > 0) {
            double v = mean_squared_error(m, val, n_val);
            if (v < best_val) {
                best_val = v;
                best_b = m->bias;
                for (int j = 0; j < N_FEATURES; j++) best_w[j] = m->w[j];
            }
        }

        if (e % every == 0)
            printf("  epoch %4d   train MSE = %.4f\n", e, mean_squared_error(m, data, size));
    }

    if (n_val > 0 && best_val < INFINITY) {
        m->bias = best_b;
        for (int j = 0; j < N_FEATURES; j++) m->w[j] = best_w[j];
        printf("  restored best weights (validation MSE = %.4f)\n", best_val);
    }

    // Error bar comes from held-out residuals, not training ones: training error
    // is optimistic, so using it understates the real forecast uncertainty.
    const WeatherData *ref = (n_val > 0) ? val : data;
    int n_ref = (n_val > 0) ? n_val : size;
    double se = 0;
    for (int i = 0; i < n_ref; i++) {
        double err = predict_delta(m, ref[i].temperature, ref[i].humidity, ref[i].wind_speed)
                     - target(&ref[i]);
        se += err * err;
    }
    m->residual_std = sqrt(se / n_ref);
}

// ---- Training data and model construction -------------------------------------
// Shared by the console program below and the Win32 GUI (gui/gui.c).

#define N_VAL 4

// temp, humidity, wind, next-day temp
static const WeatherData ALL_DATA[] = {
    {18.0, 65, 12, 19.0}, {19.0, 60, 10, 21.0}, {21.0, 55,  8, 22.5},
    {22.5, 50,  9, 23.0}, {23.0, 48, 14, 22.0}, {22.0, 70, 20, 19.5},
    {19.5, 85, 25, 17.0}, {17.0, 90, 22, 16.0}, {16.0, 80, 15, 17.5},
    {17.5, 70, 11, 19.0}, {19.0, 62,  7, 21.5}, {21.5, 52,  6, 24.0},
    {24.0, 45,  5, 25.5}, {25.5, 40,  8, 26.0}, {26.0, 42, 12, 25.0},
    {25.0, 55, 18, 22.5}, {22.5, 75, 24, 20.0}, {20.0, 88, 28, 17.5},
};
#define N_ALL   ((int)(sizeof(ALL_DATA) / sizeof(ALL_DATA[0])))
#define N_TRAIN (N_ALL - N_VAL)

// Rows in training order: the first N_TRAIN are training, the rest validation.
static WeatherData shuffled[sizeof(ALL_DATA) / sizeof(ALL_DATA[0])];

// Shuffle with a fixed seed before splitting: taking the last rows in file
// order held out only cooling-down days, which flattered the validation score.
static void build_model(Model *model) {
    int idx[sizeof(ALL_DATA) / sizeof(ALL_DATA[0])];
    for (int i = 0; i < N_ALL; i++) idx[i] = i;
    unsigned int seed = 12345u;
    for (int i = N_ALL - 1; i > 0; i--) {
        seed = seed * 1103515245u + 12345u;      // deterministic LCG
        int j = (int)((seed >> 16) % (unsigned)(i + 1));
        int tmp = idx[i]; idx[i] = idx[j]; idx[j] = tmp;
    }
    for (int i = 0; i < N_ALL; i++) shuffled[i] = ALL_DATA[idx[i]];

    train(model, shuffled, N_TRAIN, shuffled + N_TRAIN, N_VAL, 1000, 0.1);
}

#ifndef FORECASTER_NO_MAIN   // the GUI defines this and supplies its own entry point
int main(void) {
#ifdef _WIN32
    // Open the Tkinter weather window (app.py, next to this file).
    {
        char dir[1024], cmd[1400];
        strncpy(dir, __FILE__, sizeof dir - 1);
        dir[sizeof dir - 1] = 0;
        char *slash = strrchr(dir, '\\');
        char *fwd = strrchr(dir, '/');
        if (fwd > slash) slash = fwd;
        if (slash) *slash = 0; else strcpy(dir, ".");
        snprintf(cmd, sizeof cmd, "start \"\" py -3 \"%s\\app.py\"", dir);
        system(cmd);
    }
#endif
    int n_train = N_TRAIN, n_val = N_VAL;
    const WeatherData *train_set = shuffled;
    const WeatherData *val_set = shuffled + N_TRAIN;

    Model model = {0};

    printf("=== Weather Forecaster (linear regression) ===\n");
    printf("Training on %d days, validating on %d held-out days...\n", n_train, n_val);
    build_model(&model);

    printf("\nLearned weights (scaled inputs, predicting the change)\n");
    printf("  %-16s %+7.3f\n", "temperature", model.w[0]);
    printf("  %-16s %+7.3f\n", "humidity", model.w[1]);
    printf("  %-16s %+7.3f\n", "wind speed", model.w[2]);
    printf("  %-16s %+7.3f\n", "dew point", model.w[3]);
    printf("  %-16s %+7.3f\n", "temp*humidity", model.w[4]);
    printf("  %-16s %+7.3f\n", "humidity*wind", model.w[5]);
    printf("  %-16s %+7.3f\n", "bias", model.bias);

    printf("\nAccuracy\n");
    printf("  %-12s %6s %8s %11s\n", "set", "MAE", "RMSE", "skill");
    evaluate(&model, train_set, n_train, "train");
    evaluate(&model, val_set, n_val, "validation");

    printf("\nForecast (95%% band from validation residuals)\n");
    printf("  %-33s%s\n", "today", "tomorrow");
    double band = 1.96 * model.residual_std;
    double t = 23.0, h = 50.0, w = 10.0;
    printf("  %5.1f C  %3.0f%% RH  %2.0f km/h   ->   %5.1f C  +/- %.1f C\n",
           t, h, w, forecast(&model, t, h, w), band);

    t = 18.0; h = 85.0; w = 26.0;
    printf("  %5.1f C  %3.0f%% RH  %2.0f km/h   ->   %5.1f C  +/- %.1f C\n",
           t, h, w, forecast(&model, t, h, w), band);

    return 0;
}
#endif
