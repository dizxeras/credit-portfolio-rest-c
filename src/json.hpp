#pragma once
// ============================================================================
// Сборка JSON-ответов.
//
// Две вещи:
//   1. jesc()  — экранирует строку, чтобы она безопасно вставилась в JSON.
//   2. JObj    — «умный» конструктор объекта: сам ставит запятые между
//                полями, сам оборачивает строки в кавычки.
//
// Пример:
//     JObj o;
//     o.str("name", "Alice");
//     o.int_("age", 30);
//     o.num("score", 4.5);
//     return o.str();  // {"name":"Alice","age":30,"score":4.5}
// ============================================================================

#include <string>
#include <sstream>
#include <cctype>
#include <cstddef>
#include <cstring>

// ---------------------------------------------------------------------------
// Экранирование строки для JSON.
//
// JSON требует экранировать: " \ \n \r \t
// (остальные управляющие символы на практике не встречаются в наших данных,
// поэтому их игнорируем — для учебного проекта этого достаточно).
// ---------------------------------------------------------------------------
inline std::string jesc(const std::string& s) {
    std::string out;
    out.reserve(s.size() + 8); // грубая оценка, чтобы избежать реаллокаций
    for (char c : s) {
        switch (c) {
            case '"':  out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\n': out += "\\n";  break;
            case '\r': out += "\\r";  break;
            case '\t': out += "\\t";  break;
            default:   out += c;      break;
        }
    }
    return out;
}

// ---------------------------------------------------------------------------
// Сборщик JSON-объекта.
//
// Использование:
//     JObj o;
//     o.str("error", "not found");   // строка →  "error":"not found"
//     o.num("price", 19.99);         // число →   "price":19.99
//     o.int_("count", 5);            // целое →   "count":5
//     o.raw("data", "[1,2,3]");      // вставить как есть (уже готовый JSON)
//
// Пустое значение в raw() превращается в null — удобно для необязательных
// полей (например, mode может отсутствовать).
// ---------------------------------------------------------------------------
struct JObj {
    std::string body;   // накапливаемое содержимое без внешних фигурных скобок

    // Ставит запятую между полями, если это не первое поле.
    void sep() { if (!body.empty()) body += ','; }

    // Строковое поле (значение экранируется).
    void str(const std::string& k, const std::string& v) {
        sep();
        body += "\"" + k + "\":\"" + jesc(v) + "\"";
    }

    // Дробное число. std::stringstream сам подберёт точность.
    void num(const std::string& k, double v) {
        sep();
        std::stringstream ss;
        ss << v;
        body += "\"" + k + "\":" + ss.str();
    }

    // Целое число (в т.ч. long long — для id, счётчиков).
    void int_(const std::string& k, long long v) {
        sep();
        body += "\"" + k + "\":" + std::to_string(v);
    }

    // Вставить готовый JSON как есть. Пустая строка → null.
    void raw(const std::string& k, const std::string& v) {
        sep();
        body += "\"" + k + "\":" + (v.empty() ? "null" : v);
    }

    // Явный null (когда нужно «поле есть, но пустое»).
    void null_(const std::string& k) {
        sep();
        body += "\"" + k + "\":null";
    }

    // Итоговая строка с фигурными скобками.
    std::string str() const { return "{" + body + "}"; }
};

// ---------------------------------------------------------------------------
// Хелпер для сборки массива из уже готовых элементов.
//
// Пример:
//     JArray a;
//     a.add(o1.str());
//     a.add(o2.str());
//     return a.str();  // [{...},{...}]
// ---------------------------------------------------------------------------
struct JArr {
    std::string body;

    void add(const std::string& element) {
        if (!body.empty()) body += ',';
        body += element;
    }

    std::string str() const { return "[" + body + "]"; }
};

// ---------------------------------------------------------------------------
// Проверка, что строка является корректным JSON-значением.
// Нужен, чтобы произвольное (в т.ч. битое) тело запроса не ломало
// JSON-ответы /history и /works/history.
// ---------------------------------------------------------------------------
namespace json_detail {
    inline void skip_ws(const std::string& s, size_t& i) {
        while (i < s.size() && (s[i] == ' ' || s[i] == '\t' || s[i] == '\n' || s[i] == '\r')) ++i;
    }

    inline bool value(const std::string& s, size_t& i, int depth = 0);

    inline bool quoted(const std::string& s, size_t& i) {
        if (i >= s.size() || s[i] != '"') return false;
        ++i;
        while (i < s.size()) {
            char c = s[i++];
            if (c == '"') return true;
            if (c == '\\') {
                if (i >= s.size()) return false;
                char e = s[i++];
                if (e == 'u') {
                    for (int k = 0; k < 4; ++k)
                        if (i >= s.size() || !std::isxdigit((unsigned char)s[i++])) return false;
                } else if (!std::strchr("\"\\/bfnrt", e)) return false;
            } else if ((unsigned char)c < 0x20) return false;
        }
        return false;
    }

    inline bool number(const std::string& s, size_t& i) {
        size_t start = i;
        if (i < s.size() && s[i] == '-') ++i;
        if (i >= s.size()) return false;
        if (s[i] == '0') ++i;
        else if (std::isdigit((unsigned char)s[i])) {
            while (i < s.size() && std::isdigit((unsigned char)s[i])) ++i;
        } else return false;
        if (i < s.size() && s[i] == '.') {
            ++i;
            if (i >= s.size() || !std::isdigit((unsigned char)s[i])) return false;
            while (i < s.size() && std::isdigit((unsigned char)s[i])) ++i;
        }
        if (i < s.size() && (s[i] == 'e' || s[i] == 'E')) {
            ++i;
            if (i < s.size() && (s[i] == '+' || s[i] == '-')) ++i;
            if (i >= s.size() || !std::isdigit((unsigned char)s[i])) return false;
            while (i < s.size() && std::isdigit((unsigned char)s[i])) ++i;
        }
        return i > start;
    }

    inline bool literal(const std::string& s, size_t& i, const char* lit) {
        size_t n = std::char_traits<char>::length(lit);
        if (s.compare(i, n, lit) != 0) return false;
        i += n;
        return true;
    }

    inline bool value(const std::string& s, size_t& i, int depth) {
        if (depth > 64) return false;
        skip_ws(s, i);
        if (i >= s.size()) return false;
        char c = s[i];
        if (c == '"') return quoted(s, i);
        if (c == '-' || std::isdigit((unsigned char)c)) return number(s, i);
        if (c == 't') return literal(s, i, "true");
        if (c == 'f') return literal(s, i, "false");
        if (c == 'n') return literal(s, i, "null");
        if (c == '{') {
            ++i; skip_ws(s, i);
            if (i < s.size() && s[i] == '}') { ++i; return true; }
            while (true) {
                skip_ws(s, i);
                if (!quoted(s, i)) return false;
                skip_ws(s, i);
                if (i >= s.size() || s[i] != ':') return false;
                ++i;
                if (!value(s, i, depth + 1)) return false;
                skip_ws(s, i);
                if (i < s.size() && s[i] == ',') { ++i; continue; }
                if (i < s.size() && s[i] == '}') { ++i; return true; }
                return false;
            }
        }
        if (c == '[') {
            ++i; skip_ws(s, i);
            if (i < s.size() && s[i] == ']') { ++i; return true; }
            while (true) {
                if (!value(s, i, depth + 1)) return false;
                skip_ws(s, i);
                if (i < s.size() && s[i] == ',') { ++i; continue; }
                if (i < s.size() && s[i] == ']') { ++i; return true; }
                return false;
            }
        }
        return false;
    }
}

inline bool json_valid(const std::string& s) {
    size_t i = 0;
    json_detail::skip_ws(s, i);
    if (!json_detail::value(s, i)) return false;
    json_detail::skip_ws(s, i);
    return i == s.size();
}

// Возвращает тело как есть, если это валидный JSON, иначе — как JSON-строку.
inline std::string json_or_string(const std::string& s) {
    return json_valid(s) ? s : ("\"" + jesc(s) + "\"");
}