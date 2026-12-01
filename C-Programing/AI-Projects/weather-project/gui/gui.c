// Win32 GUI front end for the C weather forecaster.
//
//  * Type a city or country -> fetches the CURRENT weather (Open-Meteo, no API key).
//  * Shows tomorrow's forecast from the regression model in ../main.c.
//  * Suggests what to wear from the feels-like temperature, rain and wind.
//
// ../main.c is included with its console main() switched off; we supply our own
// entry point and reuse its training and forecasting code unchanged.
//
// Build (from this folder):  gcc -g *.c -o gui.exe     (same as the VS Code build task)
// Run:                       .\gui.exe
//
// Network access uses curl.exe (ships with Windows 10/11), run hidden on a worker
// thread so the window never freezes.

#define FORECASTER_NO_MAIN
#include "../main.c"

#include <windows.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>

#define DEG "\xC2\xB0"                 // UTF-8 degree sign; all UI text is UTF-8
#define WM_FETCHED (WM_APP + 1)

enum { ID_PLACE = 101, ID_GO, ID_TEMP, ID_HUM, ID_WIND, ID_WET };

static Model  g_model;
static HWND   g_place, g_go, g_edit[3], g_wet, g_status, g_result, g_note, g_wear;
static HFONT  g_font, g_big;
static int    g_ready = 0, g_busy = 0;
static double g_train_min, g_train_max;     // temperature range the model has seen
static double g_hum_min, g_hum_max, g_wind_min, g_wind_max;   // humidity / wind ranges seen

// ---------------------------------------------------------------------------
// Small helpers
// ---------------------------------------------------------------------------

static HWND make(HWND parent, const wchar_t *cls, const char *utf8, DWORD style,
                 int x, int y, int w, int h, int id, HFONT font) {
    wchar_t wt[512];
    MultiByteToWideChar(CP_UTF8, 0, utf8, -1, wt, 512);
    HWND c = CreateWindowExW(0, cls, wt, WS_CHILD | WS_VISIBLE | style, x, y, w, h, parent,
                             (HMENU)(INT_PTR)id, GetModuleHandleW(NULL), NULL);
    SendMessageW(c, WM_SETFONT, (WPARAM)font, TRUE);
    return c;
}

static void set_text(HWND h, const char *utf8) {
    wchar_t wt[1024];
    MultiByteToWideChar(CP_UTF8, 0, utf8, -1, wt, 1024);
    SetWindowTextW(h, wt);
}

// Reads one edit box. Returns 1 and stores the number, or 0 if it isn't a valid number.
static int read_value(HWND edit, double *out) {
    wchar_t buf[64], *end;
    GetWindowTextW(edit, buf, 64);
    if (buf[0] == L'\0') return 0;
    *out = wcstod(buf, &end);
    while (*end == L' ') end++;
    return *end == L'\0' && isfinite(*out);
}

// ---------------------------------------------------------------------------
// "What should I wear?" -- a small rule-based advisor
// ---------------------------------------------------------------------------

// What it feels like outside: wind chill when cold and windy, humidex when warm and humid
// (the formulas Environment Canada uses).
static double feels_like(double t, double rh, double wind) {
    if (t <= 10.0 && wind > 4.8) {
        double v = pow(wind, 0.16);
        return 13.12 + 0.6215 * t - 11.37 * v + 0.3965 * t * v;
    }
    if (t >= 20.0) {
        double td = dew_point(t, rh);
        double e = 6.11 * exp(5417.7530 * (1.0 / 273.16 - 1.0 / (273.16 + td)));
        double humidex = t + 0.5555 * (e - 10.0);
        if (humidex > t) return humidex;
    }
    return t;
}

static void wear_advice(double feels, double wind, int wet, int have_delta, double delta,
                        char *out, size_t n) {
    const char *label, *clothes;
    if      (feels >= 30)  { label = "Very hot";     clothes = "Light, loose, breathable clothes (cotton or linen), shorts, a hat and sunglasses. Drink plenty of water and use sunscreen."; }
    else if (feels >= 24)  { label = "Warm";         clothes = "T-shirt and shorts or light pants. Sunglasses and sunscreen are a good idea."; }
    else if (feels >= 18)  { label = "Mild";         clothes = "T-shirt with an optional light layer, jeans or chinos."; }
    else if (feels >= 12)  { label = "Cool";         clothes = "Long sleeves plus a light jacket or hoodie, and long pants."; }
    else if (feels >= 5)   { label = "Chilly";       clothes = "A proper jacket over a sweater, long pants and closed shoes."; }
    else if (feels >= -5)  { label = "Cold";         clothes = "A warm winter coat, sweater, hat and gloves."; }
    else if (feels >= -15) { label = "Very cold";    clothes = "Insulated winter coat over a thermal layer, hat, gloves, scarf and warm boots."; }
    else                   { label = "Extreme cold"; clothes = "Heavy parka, thermal base layer plus fleece, insulated waterproof boots, toque, mittens and a scarf over your face. Keep time outside short."; }

    int len = snprintf(out, n, "%s: feels like %.0f " DEG "C\r\n%s", label, feels, clothes);
    if (wet) {
        len += snprintf(out + len, n - len, "\r\n- %s",
                        feels <= 0 ? "Snow or wet weather: waterproof boots and a waterproof outer layer."
                                   : "Wet weather: waterproof jacket or an umbrella, and water-resistant shoes.");
    }
    if (wind >= 30)
        len += snprintf(out + len, n - len, "\r\n- Windy: choose a windproof outer layer.");
    if (have_delta && delta <= -5)
        len += snprintf(out + len, n - len, "\r\n- Tomorrow is about %.0f " DEG "C colder: pack an extra layer.", -delta);
    else if (have_delta && delta >= 5)
        len += snprintf(out + len, n - len, "\r\n- Tomorrow is about %.0f " DEG "C warmer: dress lighter.", delta);
}

// ---------------------------------------------------------------------------
// Forecast + advice from the three boxes
// ---------------------------------------------------------------------------

static void update_forecast(void) {
    double t, h, w;
    char line[400];

    if (!read_value(g_edit[0], &t) || !read_value(g_edit[1], &h) || !read_value(g_edit[2], &w)) {
        set_text(g_result, "--");
        set_text(g_note, "Enter a number in all three boxes.");
        set_text(g_wear, "");
        return;
    }
    if (h < 0 || h > 100) {
        set_text(g_result, "--");
        set_text(g_note, "Humidity must be between 0 and 100 %.");
        set_text(g_wear, "");
        return;
    }
    if (w < 0) {
        set_text(g_result, "--");
        set_text(g_note, "Wind speed can't be negative.");
        set_text(g_wear, "");
        return;
    }

    double f = forecast(&g_model, t, h, w);
    double band = 1.96 * g_model.residual_std;
    int temp_ok = (t >= g_train_min && t <= g_train_max);
    int in_range = temp_ok && h >= g_hum_min && h <= g_hum_max &&
                   w >= g_wind_min && w <= g_wind_max;

    snprintf(line, sizeof line, "%.1f " DEG "C", f);
    set_text(g_result, line);

    if (in_range)
        snprintf(line, sizeof line, "95%% range: +/- %.1f " DEG "C  (%.1f to %.1f " DEG "C)",
                 band, f - band, f + band);
    else if (!temp_ok)
        snprintf(line, sizeof line,
                 "Rough guess only: %.1f " DEG "C is outside the %.0f to %.0f " DEG "C this model "
                 "was trained on, so the +/- %.1f " DEG "C range is optimistic.",
                 t, g_train_min, g_train_max, band);
    else
        snprintf(line, sizeof line,
                 "Rough guess only: humidity or wind is outside what this model was trained on "
                 "(%.0f-%.0f %%, %.0f-%.0f km/h), so the +/- %.1f " DEG "C range is optimistic.",
                 g_hum_min, g_hum_max, g_wind_min, g_wind_max, band);
    set_text(g_note, line);

    int wet = SendMessageW(g_wet, BM_GETCHECK, 0, 0) == BST_CHECKED;
    char advice[900];
    // Only mention tomorrow's change when the model is inside what it was trained on.
    wear_advice(feels_like(t, h, w), w, wet, in_range, f - t, advice, sizeof advice);
    set_text(g_wear, advice);
}

// ---------------------------------------------------------------------------
// Live weather: geocoding + current conditions, fetched on a worker thread
// ---------------------------------------------------------------------------

typedef struct {
    HWND   hwnd;
    char   query[160];          // what the user typed (UTF-8)
    int    ok;
    char   err[320];
    char   place[260];          // "Ottawa, Ontario, Canada"
    double t, hum, wind, precip;
    int    code;
} Fetch;

// A bare country name geocodes to the middle of the country, so map common ones to the capital.
static const char *CAPITALS[][2] = {
    {"canada","Ottawa"}, {"united states","Washington"}, {"usa","Washington"}, {"us","Washington"},
    {"turkey","Ankara"}, {"turkiye","Ankara"}, {"united kingdom","London"}, {"uk","London"},
    {"france","Paris"}, {"germany","Berlin"}, {"italy","Rome"}, {"spain","Madrid"},
    {"portugal","Lisbon"}, {"netherlands","Amsterdam"}, {"belgium","Brussels"},
    {"switzerland","Bern"}, {"austria","Vienna"}, {"sweden","Stockholm"}, {"norway","Oslo"},
    {"finland","Helsinki"}, {"denmark","Copenhagen"}, {"ireland","Dublin"}, {"poland","Warsaw"},
    {"greece","Athens"}, {"russia","Moscow"}, {"ukraine","Kyiv"}, {"iceland","Reykjavik"},
    {"japan","Tokyo"}, {"china","Beijing"}, {"south korea","Seoul"}, {"india","New Delhi"},
    {"pakistan","Islamabad"}, {"thailand","Bangkok"}, {"vietnam","Hanoi"}, {"indonesia","Jakarta"},
    {"philippines","Manila"}, {"australia","Canberra"}, {"new zealand","Wellington"},
    {"mexico","Mexico City"}, {"brazil","Brasilia"}, {"argentina","Buenos Aires"},
    {"egypt","Cairo"}, {"south africa","Pretoria"}, {"nigeria","Abuja"}, {"kenya","Nairobi"},
    {"saudi arabia","Riyadh"}, {"united arab emirates","Abu Dhabi"}, {"uae","Abu Dhabi"},
    {"iran","Tehran"}, {"iraq","Baghdad"}, {"israel","Jerusalem"},
};

static void url_encode(const char *s, char *out, size_t n) {
    size_t o = 0;
    for (; *s && o + 4 < n; s++) {
        unsigned char c = (unsigned char)*s;
        if ((c >= '0' && c <= '9') || (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
            c == '-' || c == '_' || c == '.' || c == '~')
            out[o++] = (char)c;
        else
            o += (size_t)snprintf(out + o, n - o, "%%%02X", c);
    }
    out[o] = '\0';
}

// Runs `curl.exe` hidden and captures its output. Returns bytes read (0 on failure).
static size_t http_get(const char *url, char *out, size_t cap) {
    SECURITY_ATTRIBUTES sa = { sizeof sa, NULL, TRUE };
    HANDLE rd, wr;
    if (!CreatePipe(&rd, &wr, &sa, 0)) return 0;
    SetHandleInformation(rd, HANDLE_FLAG_INHERIT, 0);

    STARTUPINFOA si = {0};
    si.cb = sizeof si;
    si.dwFlags = STARTF_USESTDHANDLES;
    si.hStdOutput = wr;
    si.hStdError = wr;
    si.hStdInput = INVALID_HANDLE_VALUE;
    PROCESS_INFORMATION pi = {0};

    char cmd[1024];
    snprintf(cmd, sizeof cmd, "curl.exe -s -L --max-time 10 \"%s\"", url);
    if (!CreateProcessA(NULL, cmd, NULL, NULL, TRUE, CREATE_NO_WINDOW, NULL, NULL, &si, &pi)) {
        CloseHandle(rd); CloseHandle(wr);
        return 0;
    }
    CloseHandle(wr);

    size_t used = 0;
    DWORD got;
    while (used + 1 < cap && ReadFile(rd, out + used, (DWORD)(cap - 1 - used), &got, NULL) && got > 0)
        used += got;
    out[used] = '\0';

    WaitForSingleObject(pi.hProcess, 15000);
    CloseHandle(pi.hProcess); CloseHandle(pi.hThread); CloseHandle(rd);
    return used;
}

// Minimal JSON field readers: fine for Open-Meteo's flat objects.
static int json_num(const char *s, const char *key, double *out) {
    char needle[80];
    snprintf(needle, sizeof needle, "\"%s\":", key);
    const char *p = strstr(s, needle);
    if (!p) return 0;
    char *end;
    double v = strtod(p + strlen(needle), &end);
    if (end == p + strlen(needle)) return 0;
    *out = v;
    return 1;
}

static int json_str(const char *s, const char *key, char *out, size_t n) {
    char needle[80];
    snprintf(needle, sizeof needle, "\"%s\":\"", key);
    const char *p = strstr(s, needle);
    if (!p) return 0;
    p += strlen(needle);
    size_t o = 0;
    while (*p && *p != '"' && o + 1 < n) {
        if (*p == '\\' && p[1]) p++;
        out[o++] = *p++;
    }
    out[o] = '\0';
    return 1;
}

static const char *wmo_text(int c) {
    if (c == 0) return "clear sky";
    if (c == 1) return "mainly clear";
    if (c == 2) return "partly cloudy";
    if (c == 3) return "overcast";
    if (c == 45 || c == 48) return "fog";
    if (c >= 51 && c <= 57) return "drizzle";
    if (c >= 61 && c <= 67) return "rain";
    if (c >= 71 && c <= 77) return "snow";
    if (c >= 80 && c <= 82) return "rain showers";
    if (c == 85 || c == 86) return "snow showers";
    if (c >= 95) return "thunderstorm";
    return "cloudy";
}

static int is_wet(int code, double precip) {
    return precip > 0.05 || (code >= 51 && code <= 67) || (code >= 71 && code <= 77) ||
           (code >= 80 && code <= 99);
}

static DWORD WINAPI fetch_thread(LPVOID arg) {
    Fetch *f = (Fetch *)arg;
    char *json = (char *)malloc(65536);
    char q[160], enc[480], url[700];
    size_t got;

    if (!json) { snprintf(f->err, sizeof f->err, "Out of memory."); goto done; }

    // Map "Canada" -> "Ottawa" etc.
    snprintf(q, sizeof q, "%s", f->query);
    for (size_t i = 0; i < sizeof CAPITALS / sizeof CAPITALS[0]; i++)
        if (_stricmp(q, CAPITALS[i][0]) == 0) { snprintf(q, sizeof q, "%s", CAPITALS[i][1]); break; }

    // 1) place name -> coordinates
    url_encode(q, enc, sizeof enc);
    snprintf(url, sizeof url,
             "https://geocoding-api.open-meteo.com/v1/search?name=%s&count=10&language=en&format=json", enc);
    got = http_get(url, json, 65536);
    if (got == 0) {
        snprintf(f->err, sizeof f->err, "Couldn't reach the weather service. Check your internet connection.");
        goto done;
    }
    if (strstr(json, "\"error\":true")) {       // e.g. rate limit; the body carries a "reason"
        char reason[160] = "";
        json_str(json, "reason", reason, sizeof reason);
        snprintf(f->err, sizeof f->err, "The weather service returned an error%s%s. Try again in a moment.",
                 reason[0] ? ": " : "", reason);
        goto done;
    }

    // Choose the best of the results: a country entry first, otherwise the most populous place.
    double lat = 0, lon = 0, best_pop = -1;
    int have = 0, best_country = 0;
    char name[80] = "", admin1[80] = "", country[80] = "";
    for (const char *p = strstr(json, "{\"id\":"); p; ) {
        const char *next = strstr(p + 1, "{\"id\":");
        size_t len = next ? (size_t)(next - p) : strlen(p);
        char *seg = (char *)malloc(len + 1);
        if (!seg) break;
        memcpy(seg, p, len);
        seg[len] = '\0';

        char fc[16] = "";
        double pop = 0, la, lo;
        json_str(seg, "feature_code", fc, sizeof fc);
        json_num(seg, "population", &pop);
        int is_country = strncmp(fc, "PCL", 3) == 0;
        if (json_num(seg, "latitude", &la) && json_num(seg, "longitude", &lo) &&
            ((is_country && !best_country) || (is_country == best_country && pop > best_pop))) {
            lat = la; lon = lo; best_pop = pop; best_country = is_country; have = 1;
            name[0] = admin1[0] = country[0] = '\0';
            json_str(seg, "name", name, sizeof name);
            json_str(seg, "admin1", admin1, sizeof admin1);
            json_str(seg, "country", country, sizeof country);
        }
        free(seg);
        p = next;
    }
    if (!have) {
        snprintf(f->err, sizeof f->err, "Couldn't find \"%s\". Try a city name.", f->query);
        goto done;
    }
    if (admin1[0] && country[0])      snprintf(f->place, sizeof f->place, "%s, %s, %s", name, admin1, country);
    else if (country[0])              snprintf(f->place, sizeof f->place, "%s, %s", name, country);
    else                              snprintf(f->place, sizeof f->place, "%s", name);

    // 2) coordinates -> current conditions
    snprintf(url, sizeof url,
             "https://api.open-meteo.com/v1/forecast?latitude=%.4f&longitude=%.4f"
             "&current=temperature_2m,relative_humidity_2m,wind_speed_10m,precipitation,weather_code"
             "&timezone=auto", lat, lon);
    got = http_get(url, json, 65536);
    const char *cur = got ? strstr(json, "\"current\":{") : NULL;
    double code = 0;
    if (!cur || !json_num(cur, "temperature_2m", &f->t) ||
        !json_num(cur, "relative_humidity_2m", &f->hum) ||
        !json_num(cur, "wind_speed_10m", &f->wind)) {
        snprintf(f->err, sizeof f->err, "Couldn't read the current weather for %s.", f->place);
        goto done;
    }
    json_num(cur, "precipitation", &f->precip);
    json_num(cur, "weather_code", &code);
    f->code = (int)code;
    f->ok = 1;

done:
    free(json);
    PostMessageW(f->hwnd, WM_FETCHED, 0, (LPARAM)f);
    return 0;
}

static void start_fetch(HWND hwnd) {
    if (g_busy) return;
    wchar_t wq[160];
    GetWindowTextW(g_place, wq, 160);

    Fetch *f = (Fetch *)calloc(1, sizeof *f);
    if (!f) return;
    f->hwnd = hwnd;
    WideCharToMultiByte(CP_UTF8, 0, wq, -1, f->query, sizeof f->query, NULL, NULL);

    // trim spaces
    char *s = f->query;
    while (*s == ' ') s++;
    memmove(f->query, s, strlen(s) + 1);
    for (size_t n = strlen(f->query); n > 0 && f->query[n - 1] == ' '; n--) f->query[n - 1] = '\0';

    if (f->query[0] == '\0') {
        set_text(g_status, "Type a city or country first.");
        free(f);
        return;
    }
    g_busy = 1;
    EnableWindow(g_go, FALSE);
    set_text(g_status, "Looking up the weather...");
    HANDLE th = CreateThread(NULL, 0, fetch_thread, f, 0, NULL);
    if (th) CloseHandle(th);
    else { g_busy = 0; EnableWindow(g_go, TRUE); free(f); set_text(g_status, "Couldn't start the lookup."); }
}

// ---------------------------------------------------------------------------
// Window
// ---------------------------------------------------------------------------

static LRESULT CALLBACK wnd_proc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
    case DM_GETDEFID:                    // lets Enter press "Get weather"
        return MAKELRESULT(ID_GO, DC_HASDEFID);
    case WM_CREATE: {
        make(hwnd, L"STATIC", "Weather Forecaster", SS_LEFT, 20, 12, 400, 30, 0, g_big);
        make(hwnd, L"STATIC", "Where are you? (city or country)", SS_LEFT, 20, 48, 400, 20, 0, g_font);
        g_place = make(hwnd, L"EDIT", "", WS_BORDER | WS_TABSTOP | ES_AUTOHSCROLL,
                       20, 70, 280, 26, ID_PLACE, g_font);
        g_go = make(hwnd, L"BUTTON", "Get weather", WS_TABSTOP | BS_DEFPUSHBUTTON,
                    310, 69, 110, 28, ID_GO, g_font);
        g_status = make(hwnd, L"STATIC", "Type a city or country and press Get weather.",
                        SS_LEFT, 20, 106, 400, 44, 0, g_font);

        make(hwnd, L"STATIC", "Conditions (you can edit these)", SS_LEFT, 20, 158, 400, 20, 0, g_font);
        const char *labels[3] = { "Temperature (" DEG "C)", "Humidity (%)", "Wind speed (km/h)" };
        const char *defaults[3] = { "23", "50", "10" };
        for (int i = 0; i < 3; i++) {
            int y = 182 + i * 32;
            make(hwnd, L"STATIC", labels[i], SS_LEFT, 20, y + 3, 170, 22, 0, g_font);
            g_edit[i] = make(hwnd, L"EDIT", defaults[i], WS_BORDER | WS_TABSTOP | ES_AUTOHSCROLL,
                             200, y, 150, 24, ID_TEMP + i, g_font);
        }
        g_wet = make(hwnd, L"BUTTON", "Raining or snowing", WS_TABSTOP | BS_AUTOCHECKBOX,
                     200, 278, 200, 22, ID_WET, g_font);

        make(hwnd, L"STATIC", "Tomorrow", SS_LEFT, 20, 312, 160, 20, 0, g_font);
        g_result = make(hwnd, L"STATIC", "--", SS_LEFT, 20, 332, 400, 36, 0, g_big);
        g_note = make(hwnd, L"STATIC", "", SS_LEFT, 20, 372, 400, 42, 0, g_font);

        make(hwnd, L"STATIC", "What to wear", SS_LEFT, 20, 420, 400, 20, 0, g_font);
        g_wear = make(hwnd, L"STATIC", "", SS_LEFT, 20, 440, 400, 106, 0, g_font);

        // How good is the model? Measured on the held-out days it never trained on.
        double ae = 0, se = 0, base = 0;
        for (int i = N_TRAIN; i < N_ALL; i++) {
            double e = forecast(&g_model, shuffled[i].temperature, shuffled[i].humidity,
                                shuffled[i].wind_speed) - shuffled[i].next_temp;
            double p = shuffled[i].next_temp - shuffled[i].temperature;
            ae += fabs(e); se += e * e; base += p * p;
        }
        char info[300];
        snprintf(info, sizeof info,
                 "Forecast model: trained on %d sample days, checked on %d held-out days "
                 "(avg error %.2f " DEG "C, %.0f%% better than \"tomorrow = today\"). "
                 "Clothing tips are rule-based.",
                 N_TRAIN, N_VAL, ae / N_VAL, base > 1e-12 ? 100.0 * (1.0 - se / base) : 0.0);
        make(hwnd, L"STATIC", info, SS_LEFT, 20, 552, 400, 44, 0, g_font);

        g_ready = 1;
        update_forecast();
        return 0;
    }
    case WM_COMMAND:
        if (!g_ready) return 0;
        if (LOWORD(wp) == ID_GO && HIWORD(wp) == BN_CLICKED) start_fetch(hwnd);
        else if (LOWORD(wp) == ID_WET && HIWORD(wp) == BN_CLICKED) update_forecast();
        else if (HIWORD(wp) == EN_CHANGE && LOWORD(wp) >= ID_TEMP && LOWORD(wp) <= ID_WIND) update_forecast();
        return 0;
    case WM_FETCHED: {
        Fetch *f = (Fetch *)lp;
        g_busy = 0;
        EnableWindow(g_go, TRUE);
        if (!f->ok) {
            set_text(g_status, f->err);
        } else {
            char s[400], v[32];
            snprintf(s, sizeof s, "Now in %s: %.1f " DEG "C, %s, humidity %.0f%%, wind %.0f km/h",
                     f->place, f->t, wmo_text(f->code), f->hum, f->wind);
            set_text(g_status, s);
            snprintf(v, sizeof v, "%.1f", f->t);    set_text(g_edit[0], v);
            snprintf(v, sizeof v, "%.0f", f->hum);  set_text(g_edit[1], v);
            snprintf(v, sizeof v, "%.0f", f->wind); set_text(g_edit[2], v);
            SendMessageW(g_wet, BM_SETCHECK, is_wet(f->code, f->precip) ? BST_CHECKED : BST_UNCHECKED, 0);
            update_forecast();
        }
        free(f);
        return 0;
    }
    case WM_DESTROY:
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(hwnd, msg, wp, lp);
}

int main(void) {
    FreeConsole();                       // we're a window app; don't keep a console open
    build_model(&g_model);               // trains with the same code as the console version

    g_train_min = g_train_max = ALL_DATA[0].temperature;
    for (int i = 1; i < N_ALL; i++) {
        if (ALL_DATA[i].temperature < g_train_min) g_train_min = ALL_DATA[i].temperature;
        if (ALL_DATA[i].temperature > g_train_max) g_train_max = ALL_DATA[i].temperature;
    }
    g_hum_min = g_hum_max = ALL_DATA[0].humidity;
    g_wind_min = g_wind_max = ALL_DATA[0].wind_speed;
    for (int i = 1; i < N_ALL; i++) {
        if (ALL_DATA[i].humidity < g_hum_min)    g_hum_min = ALL_DATA[i].humidity;
        if (ALL_DATA[i].humidity > g_hum_max)    g_hum_max = ALL_DATA[i].humidity;
        if (ALL_DATA[i].wind_speed < g_wind_min) g_wind_min = ALL_DATA[i].wind_speed;
        if (ALL_DATA[i].wind_speed > g_wind_max) g_wind_max = ALL_DATA[i].wind_speed;
    }

    // Fonts live in gdi32, which the default gcc link doesn't include. Loading the two
    // functions at run time keeps the plain `gcc -g *.c` VS Code build working.
    HMODULE gdi = LoadLibraryA("gdi32.dll");
    HGDIOBJ (WINAPI *p_stock)(int) = (HGDIOBJ (WINAPI *)(int))GetProcAddress(gdi, "GetStockObject");
    HFONT (WINAPI *p_font)(int, int, int, int, int, DWORD, DWORD, DWORD, DWORD, DWORD, DWORD,
                           DWORD, DWORD, LPCSTR) =
        (HFONT (WINAPI *)(int, int, int, int, int, DWORD, DWORD, DWORD, DWORD, DWORD, DWORD,
                          DWORD, DWORD, LPCSTR))GetProcAddress(gdi, "CreateFontA");

    g_font = (HFONT)p_stock(DEFAULT_GUI_FONT);
    g_big = p_font(-26, 0, 0, 0, FW_SEMIBOLD, FALSE, FALSE, FALSE, DEFAULT_CHARSET,
                   OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS, CLEARTYPE_QUALITY,
                   DEFAULT_PITCH | FF_DONTCARE, "Segoe UI");

    HINSTANCE inst = GetModuleHandleW(NULL);
    WNDCLASSW wc = {0};
    wc.lpfnWndProc = wnd_proc;
    wc.hInstance = inst;
    wc.hCursor = LoadCursor(NULL, IDC_ARROW);
    wc.hbrBackground = (HBRUSH)(COLOR_BTNFACE + 1);
    wc.lpszClassName = L"WeatherForecasterWnd";
    RegisterClassW(&wc);

    RECT r = { 0, 0, 440, 600 };
    DWORD style = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX;
    AdjustWindowRect(&r, style, FALSE);
    HWND hwnd = CreateWindowW(wc.lpszClassName, L"Weather Forecaster", style,
                              CW_USEDEFAULT, CW_USEDEFAULT, r.right - r.left, r.bottom - r.top,
                              NULL, NULL, inst, NULL);
    ShowWindow(hwnd, SW_SHOW);
    SetFocus(g_place);

    MSG m;
    while (GetMessageW(&m, NULL, 0, 0)) {
        if (!IsDialogMessageW(hwnd, &m)) {    // gives Tab / Enter keyboard handling
            TranslateMessage(&m);
            DispatchMessageW(&m);
        }
    }
    return (int)m.wParam;
}
