from __future__ import annotations

import json
import hashlib
import urllib.request
import urllib.error
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable

from lunar_python import Solar

ROOT = Path(__file__).resolve().parents[1]
OFFICIAL_FILE = ROOT / "config" / "official_holidays.json"
FIXED_FILE = ROOT / "config" / "fixed_days.json"

CALENDARS = {
    "holidays": ("中国官方放假安排", "国务院公布的放假日期"),
    "workdays": ("中国调休补班", "国务院公布的调休上班日期"),
    "traditional": ("中国传统节日", "按农历日期换算的传统节日"),
    "international": ("国际纪念日", "国际组织及公共纪念日"),
    "western": ("西方节日", "常见西方文化节日"),
    "weekends": ("周末", "周六、周日；已排除官方调休上班日"),
    "solar-terms": ("二十四节气", "按中国历法计算的二十四节气"),
}

@dataclass(frozen=True)
class Event:
    day: date
    name: str
    description: str = ""
    end_exclusive: date | None = None

def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))

def parse_day(value: str) -> date:
    return date.fromisoformat(value)

def event_uid(calendar_key: str, event: Event) -> str:
    raw = f"{calendar_key}|{event.day.isoformat()}|{event.name}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:32] + "@china-calendar"

def ical_escape(value: str) -> str:
    return (value.replace("\\", "\\\\").replace(";", r"\;")
                 .replace(",", r"\,").replace("\n", r"\n"))

def fold_ical_line(line: str) -> str:
    # RFC 5545: fold at 75 octets, continuation begins with one space.
    out, current, count = [], "", 0
    for ch in line:
        n = len(ch.encode("utf-8"))
        if count + n > 75:
            out.append(current)
            current, count = " " + ch, 1 + n
        else:
            current += ch
            count += n
    out.append(current)
    return "\r\n".join(out)

def make_ics(calendar_key: str, events: Iterable[Event]) -> str:
    name, description = CALENDARS[calendar_key]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//China Calendar//CN//",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{ical_escape(name)}",
        f"X-WR-CALDESC:{ical_escape(description)}",
        "X-WR-TIMEZONE:Asia/Shanghai",
    ]
    for event in sorted(events, key=lambda e: (e.day, e.name)):
        end = event.end_exclusive or (event.day + timedelta(days=1))
        lines.extend([
            "BEGIN:VEVENT",
            f"UID:{event_uid(calendar_key, event)}",
            f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{event.day.strftime('%Y%m%d')}",
            f"DTEND;VALUE=DATE:{end.strftime('%Y%m%d')}",
            f"SUMMARY:{ical_escape(event.name)}",
            f"DESCRIPTION:{ical_escape(event.description or description)}",
            "TRANSP:TRANSPARENT",
            "END:VEVENT",
        ])
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold_ical_line(x) for x in lines) + "\r\n"

def validate_official_data(data: dict, check_urls: bool = True) -> list[str]:
    errors = []
    seen_years = set()
    for year_text, block in data.items():
        year = int(year_text)
        if year in seen_years:
            errors.append(f"{year}: 年份重复")
        seen_years.add(year)
        source_url = block.get("source_url", "")
        if not source_url.startswith("https://") or ".gov.cn/" not in source_url:
            errors.append(f"{year}: source_url 必须是 HTTPS 的政府域名链接")
        if not block.get("document_no") or not block.get("published_at"):
            errors.append(f"{year}: 缺少文号或发布日期")
        ranges = []
        for item in block.get("holidays", []):
            try:
                start, end = parse_day(item["start"]), parse_day(item["end"])
                if start.year != year or end.year != year or end < start:
                    errors.append(f"{year}: 假期日期范围无效：{item}")
                ranges.append((start, end, item.get("name", "未命名")))
            except Exception as exc:
                errors.append(f"{year}: 假期日期格式错误：{item} ({exc})")
        for i, a in enumerate(ranges):
            for b in ranges[i+1:]:
                if max(a[0], b[0]) <= min(a[1], b[1]):
                    errors.append(f"{year}: 假期区间重叠：{a[2]} / {b[2]}")
        workdays = set()
        for item in block.get("workdays", []):
            try:
                d = parse_day(item["date"])
                if d.year != year:
                    errors.append(f"{year}: 补班日期不属于该年份：{item}")
                if d.weekday() < 5:
                    errors.append(f"{year}: 补班日期不是周末：{item}")
                if d in workdays:
                    errors.append(f"{year}: 补班日期重复：{item}")
                workdays.add(d)
            except Exception as exc:
                errors.append(f"{year}: 补班日期格式错误：{item} ({exc})")
        for d in workdays:
            if any(a <= d <= b for a, b, _ in ranges):
                errors.append(f"{year}: 补班日落入放假区间：{d}")
        if check_urls:
            try:
                req = urllib.request.Request(
                    source_url, headers={"User-Agent": "ChinaCalendar/1.0"}, method="GET"
                )
                with urllib.request.urlopen(req, timeout=12) as response:
                    if response.status >= 400:
                        errors.append(f"{year}: 官方来源链接 HTTP {response.status}")
                    else:
                        content_type = response.headers.get("Content-Type", "")
                        if "text" not in content_type and "html" not in content_type:
                            errors.append(f"{year}: 来源链接返回的不是网页内容")
            except Exception as exc:
                # 网络故障只警告，不将临时不可达误判为数据错误；CI 会在日志中显示。
                print(f"WARNING: {year} 官方来源链接暂时无法访问：{exc}")
    return errors

def official_events(data: dict, year_start: int, year_end: int):
    holidays, workdays, workday_events = [], set(), []
    for y in range(year_start, year_end + 1):
        block = data.get(str(y))
        if not block:
            continue
        source = f"来源：{block['source_title']}（{block['document_no']}）\n{block['source_url']}"
        for item in block.get("holidays", []):
            start, end_inclusive = parse_day(item["start"]), parse_day(item["end"])
            holidays.append(Event(start, f"{item['name']}放假安排", source,
                                  end_inclusive + timedelta(days=1)))
        for item in block.get("workdays", []):
            d = parse_day(item["date"])
            workdays.add(d)
            workday_events.append(Event(d, item["name"], source))
    return holidays, workdays, workday_events

def lunar_events(year_start: int, year_end: int):
    traditional, solar_terms = [], []
    lunar_festivals = {
        (1, 1): "春节",
        (1, 15): "元宵节",
        (5, 5): "端午节",
        (7, 7): "七夕节",
        (7, 15): "中元节",
        (8, 15): "中秋节",
        (9, 9): "重阳节",
        (12, 8): "腊八节",
        (12, 23): "北方小年",
    }
    jieqi_seen = set()
    day = date(year_start, 1, 1)
    last = date(year_end, 12, 31)
    while day <= last:
        solar = Solar.fromYmd(day.year, day.month, day.day)
        lunar = solar.getLunar()
        month, lunar_day = lunar.getMonth(), lunar.getDay()
        # lunar-python 用负月份表示闰月；传统节日只匹配普通月份。
        if month > 0 and (month, lunar_day) in lunar_festivals:
            traditional.append(Event(day, lunar_festivals[(month, lunar_day)],
                                     f"农历{month}月{lunar_day}日"))
        # 除夕：农历十二月最后一天，下一天进入正月初一。
        if month == 12:
            next_lunar = Solar.fromYmd(*(day + timedelta(days=1)).timetuple()[:3]).getLunar()
            if next_lunar.getMonth() == 1 and next_lunar.getDay() == 1:
                traditional.append(Event(day, "除夕", "农历年最后一天"))
        term = lunar.getJieQi()
        term_key = (day.year, term)
        if term and term_key not in jieqi_seen:
            solar_terms.append(Event(day, term, "二十四节气（北京时间日期）"))
            jieqi_seen.add(term_key)
        day += timedelta(days=1)
    return traditional, solar_terms

def nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    d = date(year, month, 1)
    d += timedelta(days=(weekday - d.weekday()) % 7 + 7 * (n - 1))
    return d

def easter_sunday(year: int) -> date:
    # Gregorian computus (Meeus/Jones/Butcher).
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return date(year, month, day)

def fixed_events(config: dict, year_start: int, year_end: int):
    result = {"international": [], "western": []}
    for year in range(year_start, year_end + 1):
        for key in ("international", "western"):
            for item in config.get(key, []):
                d = date(year, item["month"], item["day"])
                result[key].append(Event(d, item["name"]))
        for item in config.get("western_rules", []):
            rule = item["rule"]
            if rule == "easter_sunday":
                d = easter_sunday(year)
            elif rule == "second_sunday_may":
                d = nth_weekday(year, 5, 6, 2)
            elif rule == "third_sunday_june":
                d = nth_weekday(year, 6, 6, 3)
            elif rule == "fourth_thursday_november":
                d = nth_weekday(year, 11, 3, 4)
            else:
                continue
            result["western"].append(Event(d, item["name"]))
    return result

def build(output_dir: Path, check_urls: bool = True):
    official = read_json(OFFICIAL_FILE)
    fixed = read_json(FIXED_FILE)
    errors = validate_official_data(official, check_urls=check_urls)
    if errors:
        raise SystemExit("官方假期数据校验失败：\n- " + "\n- ".join(errors))

    today = date.today()
    year_start, year_end = today.year - 1, today.year + 3
    holiday_events, makeup_days, workday_events = official_events(official, year_start, year_end)
    traditional, solar_terms = lunar_events(year_start, year_end)
    fixed_result = fixed_events(fixed, year_start, year_end)

    weekends = []
    d = date(year_start, 1, 1)
    last = date(year_end, 12, 31)
    while d <= last:
        if d.weekday() >= 5 and d not in makeup_days:
            weekends.append(Event(d, "周六" if d.weekday() == 5 else "周日"))
        d += timedelta(days=1)

    calendars = {
        "holidays": holiday_events,
        "workdays": workday_events,
        "traditional": traditional,
        "international": fixed_result["international"],
        "western": fixed_result["western"],
        "weekends": weekends,
        "solar-terms": solar_terms,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    for key, events in calendars.items():
        (output_dir / f"{key}.ics").write_text(make_ics(key, events), encoding="utf-8", newline="")
        print(f"{key}.ics: {len(events)} events")

    links = "\n".join(
        f'<li><strong>{CALENDARS[k][0]}</strong> — <a href="{k}.ics">{k}.ics</a></li>'
        for k in CALENDARS
    )
    (output_dir / "index.html").write_text(f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>中国大陆 Apple Calendar 订阅</title>
<style>body{{font:16px system-ui;max-width:760px;margin:40px auto;padding:0 18px;line-height:1.7}}li{{margin:12px 0}}code{{background:#f2f2f2;padding:3px 6px}}</style>
<h1>中国大陆 Apple Calendar 订阅</h1>
<p>选择需要订阅的分类。请在 Apple 日历中分别添加，每个 ICS 可独立设置颜色。</p>
<ul>{links}</ul>
<p>数据说明：法定放假及调休仅使用已录入并通过校验的官方年度通知；未公布年度不会推测。</p>
<p>更新范围：{year_start}—{year_end}。生成时间：{datetime.now().astimezone().isoformat(timespec="seconds")}</p>
<p>项目源代码：<a href="https://github.com/">GitHub</a></p>
</html>""", encoding="utf-8")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="public")
    parser.add_argument("--skip-url-check", action="store_true")
    args = parser.parse_args()
    build(ROOT / args.output, check_urls=not args.skip_url_check)
