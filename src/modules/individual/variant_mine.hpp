#pragma once
// ============================================================================
// ВАРИАНТ: Система оценки кредитного портфеля банка (тема № 103, упрощённая).
//
// Модуль по итоговым показателям портфеля считает ожидаемые потери,
// концентрацию риска, стрессовые потери и достаточность капитала.
//
// Namespace остаётся TaskVariant - так работает task.hpp.
// Зависимости: только стандартная библиотека и json.hpp.
// ============================================================================

#include <string>
#include <vector>
#include <utility>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cctype>
#include <cstring>
#include "../../json.hpp"

namespace TaskVariant {

    // ------------------------------------------------------------------------
    // Входные данные. Соответствуют полям JSON-запроса.
    // ------------------------------------------------------------------------
    struct Input {
        double total_exposure;      // общий объём кредитного портфеля (EAD), руб.
        double avg_pd;              // средняя вероятность дефолта, %
        double avg_lgd;             // средняя доля потерь при дефолте, %
        double largest_loan;        // самый крупный кредит, руб.
        double capital;             // капитал банка под портфель, руб.
        double stress_multiplier;   // множитель стресс-сценария
    };

    // ------------------------------------------------------------------------
    // Выходные данные. Соответствуют полям JSON-ответа.
    // ------------------------------------------------------------------------
    struct Output {
        double      expected_loss;         // ожидаемые потери
        double      loss_rate_pct;         // ожидаемые потери в % от портфеля
        double      concentration_pct;     // доля самого крупного кредита, %
        std::string concentration_level;   // low / medium / high
        double      stress_loss;           // потери в стресс-сценарии
        double      capital_adequacy_pct;  // достаточность капитала, %
        std::string capital_status;        // sufficient / insufficient
    };

    // Границы уровней концентрации (в % портфеля) и допуск сравнения.
    constexpr double CONC_MEDIUM = 10.0;
    constexpr double CONC_HIGH   = 25.0;
    constexpr double EPS         = 1e-9;

    // ------------------------------------------------------------------------
    // Проверка входных данных.
    // Возвращает "" если всё в порядке, иначе текст ошибки.
    // ------------------------------------------------------------------------
    inline std::string validate(const Input& in) {
        const std::pair<const char*, double> fields[] = {
            {"total_exposure", in.total_exposure}, {"avg_pd", in.avg_pd},
            {"avg_lgd", in.avg_lgd},               {"largest_loan", in.largest_loan},
            {"capital", in.capital},               {"stress_multiplier", in.stress_multiplier}};
        for (const auto& f : fields)
            if (!std::isfinite(f.second))
                return std::string(f.first) + " is required and must be a number";

        if (in.total_exposure < 1000.0 || in.total_exposure > 1e12)
            return "total_exposure must be in [1000.0, 1e12]";
        if (in.avg_pd < 0.01 || in.avg_pd > 100.0)
            return "avg_pd must be in [0.01, 100.0] (percent)";
        if (in.avg_lgd < 1.0 || in.avg_lgd > 100.0)
            return "avg_lgd must be in [1.0, 100.0] (percent)";
        if (in.largest_loan <= 0.0 || in.largest_loan > in.total_exposure)
            return "largest_loan must be > 0 and <= total_exposure";
        if (in.capital < 0.0 || in.capital > 1e15)
            return "capital must be in [0.0, 1e15]";
        if (in.stress_multiplier < 1.0 || in.stress_multiplier > 10.0)
            return "stress_multiplier must be in [1.0, 10.0]";
        return "";
    }

    // ------------------------------------------------------------------------
    // Расчёт по формулам варианта.
    // ------------------------------------------------------------------------
    inline Output calculate(const Input& in) {
        Output out{};

        // EL = EAD * PD * LGD (проценты переводим в доли)
        out.expected_loss = in.total_exposure * (in.avg_pd / 100.0) * (in.avg_lgd / 100.0);

        // Ожидаемые потери в % от портфеля
        out.loss_rate_pct = out.expected_loss / in.total_exposure * 100.0;

        // Концентрация: доля самого крупного кредита в портфеле
        out.concentration_pct = in.largest_loan * 100.0 / in.total_exposure;
        if (out.concentration_pct + EPS >= CONC_HIGH)        out.concentration_level = "high";
        else if (out.concentration_pct + EPS >= CONC_MEDIUM) out.concentration_level = "medium";
        else                                                 out.concentration_level = "low";

        // Стресс-сценарий: ожидаемые потери умножаются на множитель
        out.stress_loss = out.expected_loss * in.stress_multiplier;

        // Достаточность = капитал / стрессовые потери * 100%
        out.capital_adequacy_pct = in.capital / out.stress_loss * 100.0;
        out.capital_status = (out.capital_adequacy_pct + EPS >= 100.0) ? "sufficient"
                                                                       : "insufficient";
        return out;
    }

    // ------------------------------------------------------------------------
    // Разбор JSON-тела запроса в Input.
    // Если поля нет или значение не число, в поле записывается NaN -
    // validate() сообщит об этом понятной ошибкой.
    // ------------------------------------------------------------------------
    inline Input parse(const std::string& body) {
        auto get_d = [&](const std::string& key) -> double {
            const double bad = std::nan("");
            auto p = body.find("\"" + key + "\"");
            if (p == std::string::npos) return bad;
            p = body.find(':', p + key.size() + 2);
            if (p == std::string::npos) return bad;
            const char* s = body.c_str() + p + 1;
            while (std::isspace((unsigned char)*s)) ++s;
            char* end = nullptr;
            double v = std::strtod(s, &end);
            if (end == s) return bad;
            for (const char* c = s; c < end; ++c)              // только цифры, + - . e E
                if (!std::strchr("0123456789+-.eE", *c)) return bad;
            while (std::isspace((unsigned char)*end)) ++end;
            if (*end != ',' && *end != '}') return bad;       // «12abc», строки и т.п.
            return v;
        };

        Input in{};
        in.total_exposure    = get_d("total_exposure");
        in.avg_pd            = get_d("avg_pd");
        in.avg_lgd           = get_d("avg_lgd");
        in.largest_loan      = get_d("largest_loan");
        in.capital           = get_d("capital");
        in.stress_multiplier = get_d("stress_multiplier");
        return in;
    }

    // ------------------------------------------------------------------------
    // Число без лишних нулей и без экспоненты: 9000, 222.2222, 0.9
    // ------------------------------------------------------------------------
    inline std::string fmt(double v) {
        char buf[64];
        std::snprintf(buf, sizeof buf, "%.4f", v);
        std::string s = buf;
        while (!s.empty() && s.back() == '0') s.pop_back();
        if (!s.empty() && s.back() == '.') s.pop_back();
        if (s == "-0") s = "0";
        return s;
    }

    // ------------------------------------------------------------------------
    // Формирование JSON-ответа из Output.
    // ------------------------------------------------------------------------
    inline std::string to_json(const Output& out) {
        JObj o;
        o.raw("expected_loss",        fmt(out.expected_loss));
        o.raw("loss_rate_pct",        fmt(out.loss_rate_pct));
        o.raw("concentration_pct",    fmt(out.concentration_pct));
        o.str("concentration_level",  out.concentration_level);
        o.raw("stress_loss",          fmt(out.stress_loss));
        o.raw("capital_adequacy_pct", fmt(out.capital_adequacy_pct));
        o.str("capital_status",       out.capital_status);
        return o.str();
    }

    // ========================================================================
    // Блок из 20 автотестов модуля (используется в /admin/run-tests-individual).
    // ========================================================================
    inline std::string make_body(double total, double pd, double lgd,
                                 double largest, double capital, double mult) {
        return "{\"total_exposure\":" + fmt(total) + ",\"avg_pd\":" + fmt(pd) +
               ",\"avg_lgd\":" + fmt(lgd) + ",\"largest_loan\":" + fmt(largest) +
               ",\"capital\":" + fmt(capital) + ",\"stress_multiplier\":" + fmt(mult) + "}";
    }

    inline bool is_near(double a, double b, double eps = 1e-3) { return std::fabs(a - b) < eps; }

    inline std::vector<std::pair<std::string, bool>> self_test() {
        // Контрольный пример: EL = 9000, концентрация 15 %, стресс 27000, достаточность 222.2222 %
        const std::string ctl = make_body(1000000, 2, 45, 150000, 60000, 3);
        Input in = parse(ctl);
        Output o = calculate(in);
        const Output b = calculate(parse(make_body(500000, 5, 60, 200000, 30000, 2)));

        auto rejected = [](const std::string& body) { return !validate(parse(body)).empty(); };

        return {
            {"parse reads all six fields",           is_near(in.total_exposure, 1000000) && is_near(in.avg_pd, 2) &&
                                                     is_near(in.avg_lgd, 45) && is_near(in.largest_loan, 150000) &&
                                                     is_near(in.capital, 60000) && is_near(in.stress_multiplier, 3)},
            {"control: expected_loss = 9000",        is_near(o.expected_loss, 9000.0)},
            {"control: loss_rate_pct = 0.9",         is_near(o.loss_rate_pct, 0.9)},
            {"control: concentration_pct = 15",      is_near(o.concentration_pct, 15.0)},
            {"control: level = medium",              o.concentration_level == "medium"},
            {"control: stress_loss = 27000",         is_near(o.stress_loss, 27000.0)},
            {"control: adequacy = 222.2222",         is_near(o.capital_adequacy_pct, 222.2222, 1e-3)},
            {"control: status sufficient in JSON",   to_json(o).find("\"capital_status\":\"sufficient\"") !=
                                                     std::string::npos},
            {"boundary: adequacy 100% is sufficient", is_near(b.capital_adequacy_pct, 100.0) && b.capital_status ==
                                                     "sufficient"},
            {"capital 20000 -> insufficient",        calculate(parse(make_body(500000, 5, 60, 200000, 20000,
                                                     2))).capital_status == "insufficient"},
            {"largest loan 5% -> low",               calculate(parse(make_body(1000000, 2, 45, 50000, 60000,
                                                     3))).concentration_level == "low"},
            {"boundary: concentration 10% -> medium", calculate(parse(make_body(1000000, 2, 45, 100000, 60000,
                                                     3))).concentration_level == "medium"},
            {"boundary: concentration 25% -> high",  calculate(parse(make_body(1000000, 2, 45, 250000, 60000,
                                                     3))).concentration_level == "high"},
            {"reject total_exposure < 1000",         rejected(make_body(999.99, 2, 45, 500, 60000, 3))},
            {"reject avg_pd = 0",                    rejected(make_body(1000000, 0, 45, 150000, 60000, 3))},
            {"accept avg_pd = 100",                  validate(parse(make_body(1000000, 100, 45, 150000, 60000,
                                                     3))).empty()},
            {"reject largest_loan > total_exposure", rejected(make_body(1000000, 2, 45, 1000001, 60000, 3))},
            {"reject negative capital",              rejected(make_body(1000000, 2, 45, 150000, -1, 3))},
            {"reject stress_multiplier = 11",        rejected(make_body(1000000, 2, 45, 150000, 60000, 11))},
            {"reject missing field and text value",  rejected("{}") &&
                                                     rejected("{\"total_exposure\":\"abc\",\"avg_pd\":2,\"avg_lgd\":45,"
                                                              "\"largest_loan\":1,\"capital\":1,\"stress_multiplier\":3}")},
        };
    }

} // namespace TaskVariant
