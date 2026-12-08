# 中国大陆 Apple Calendar：七分类 ICS 订阅

为 Apple 日历生成七个独立 ICS 文件，适用于 Mac、iPhone、iPad。

## 七个订阅源

| 文件 | 日历名称 | 建议颜色 |
|---|---|---|
| `holidays.ics` | 中国法定节假日 | 红色 |
| `workdays.ics` | 中国调休补班 | 橙色 |
| `traditional.ics` | 中国传统节日 | 蓝色 |
| `international.ics` | 国际纪念日 | 绿色 |
| `western.ics` | 西方节日 | 紫色 |
| `weekends.ics` | 周末 | 灰色 |
| `solar-terms.ics` | 二十四节气 | 青色 |

## 重要的数据规则

1. 法定放假和调休上班日期来自 `config/official_holidays.json`。
2. 项目不会猜测国务院尚未公布的年份。新通知发布后，按 JSON 结构添加年度数据。
3. 传统节日和节气由 `lunar-python` 计算；节气以北京时间对应的公历日期呈现。
4. 周末日历生成周六、周日，并排除 `workdays` 中的补班日期。
5. 周末与法定假期可以同时出现：它们表达的是不同维度（星期属性与官方放假安排）。
6. 国际纪念日与西方节日使用独立配置，方便按需修改。

## 目录

```text
china-calendar/
├── .github/workflows/build-calendar.yml
├── app/
│   ├── __init__.py
│   ├── calendar_builder.py
│   └── generate.py
├── config/
│   ├── fixed_days.json
│   └── official_holidays.json
├── public/
├── tests/
│   └── test_calendar_builder.py
├── requirements.txt
├── .gitignore
└── README.md
```

## 1. 创建 GitHub 仓库

1. 登录 GitHub，创建一个公开仓库，例如 `china-calendar`。
2. 将本项目所有文件上传到仓库根目录。
3. 默认分支使用 `main`。

也可以在本地执行：

```bash
git init
git branch -M main
git add .
git commit -m "Initial China Calendar"
git remote add origin https://github.com/你的用户名/china-calendar.git
git push -u origin main
```

## 2. 启用 GitHub Pages

进入仓库：

`Settings → Pages → Build and deployment → Source`

选择 **GitHub Actions**。

然后进入：

`Actions → Build and publish Apple calendars`

首次运行可以点击 `Run workflow`。成功后，Pages 会自动发布 `public/`。

仓库需要允许 Actions 写入 Pages：`Settings → Actions → General` 中检查 Workflow permissions；本工作流声明了 `pages: write` 和 `id-token: write`。

## 3. 订阅 URL

发布成功后，地址通常为：

```text
https://你的用户名.github.io/china-calendar/
```

七个地址：

```text
https://你的用户名.github.io/china-calendar/holidays.ics
https://你的用户名.github.io/china-calendar/workdays.ics
https://你的用户名.github.io/china-calendar/traditional.ics
https://你的用户名.github.io/china-calendar/international.ics
https://你的用户名.github.io/china-calendar/western.ics
https://你的用户名.github.io/china-calendar/weekends.ics
https://你的用户名.github.io/china-calendar/solar-terms.ics
```

以上是部署后的 URL 模板；将“你的用户名”替换为 GitHub 用户名。

## 4. 本地运行（可选）

需要 Python 3.10 或更高版本。

```bash
python -m venv .venv
# macOS / Linux
source .venv/bin/activate
# Windows PowerShell
# .venv\Scripts\Activate.ps1

pip install -r requirements.txt
python -m app.generate
python -m unittest discover -s tests -v
```

生成结果在 `public/` 目录。

若本地网络无法访问政府来源网页，可临时运行：

```bash
python -m app.calendar_builder --skip-url-check
```

CI 默认会检查政府来源网页是否可访问。临时网络故障会显示 WARNING，不会把链接暂时不可达误判为数据错误；JSON 日期一致性检查仍会执行。

## 5. 每年更新国务院放假安排

国务院办公厅公布新年度通知后，编辑 `config/official_holidays.json`，新增一个年份对象。

每年对象结构：

```json
{
  "2027": {
    "source_title": "国务院办公厅关于2027年部分节假日安排的通知",
    "document_no": "以正式通知为准",
    "published_at": "YYYY-MM-DD",
    "source_url": "https://正式政府网站上的通知地址",
    "holidays": [
      {"name": "元旦", "start": "YYYY-MM-DD", "end": "YYYY-MM-DD"}
    ],
    "workdays": [
      {"date": "YYYY-MM-DD", "name": "调休上班"}
    ]
  }
}
```

`end` 是放假最后一天（包含当天）。程序会自动转换为 ICS 的排他结束日期。

必须核对：
- 假期日期与国务院通知一致；
- 补班日期必须是周六或周日；
- 补班日期不能落入假期区间；
- 假期区间不能相互重叠；
- 来源链接必须为 HTTPS 政府网站，含正式文号和发布日期。

2026 年数据依据：国务院办公厅《国务院办公厅关于2026年部分节假日安排的通知》，国办发明电〔2025〕7号，2025-11-04。
官方转载页面：https://www.beijing.gov.cn/zhengce/zhengcefagui/202511/t20251104_4258873.html

## 6. 修改节日清单

编辑 `config/fixed_days.json`：

- `international`：国际纪念日；
- `western`：固定日期西方节日；
- `western_rules`：复活节、母亲节、父亲节、美国感恩节等浮动日期规则。

固定日期格式为月份 `month` 和日期 `day`。不要把具有地区差异的纪念日误标为中国法定节假日。

## 7. 自动更新机制

GitHub Actions 每天北京时间 04:20 执行一次，并在向 `main` 推送代码或手动运行时执行。

自动化包括：
1. 安装 Python 依赖；
2. 检查官方假期数据；
3. 生成七个 ICS；
4. 运行单元测试；
5. 发布到 GitHub Pages。

提醒：每天运行不代表国务院每天发布假期安排。官方年度通知仍需在公布后人工核对并录入。日历订阅客户端也会按自己的刷新策略拉取更新。

## 8. Mac / iPhone / iPad 订阅

建议先在 Mac 添加：

1. 打开「日历」App。
2. 菜单栏选择「文件 → 新建日历订阅」。
3. 粘贴某个 ICS URL。
4. 将位置选为 iCloud（如果系统提供该选项）。
5. 为该订阅设置名称和颜色。
6. 自动刷新选择可用的最短合适周期（例如每天）。
7. 对其余六个 ICS 重复操作。

建议颜色：
- 法定节假日：红色
- 调休补班：橙色
- 传统节日：蓝色
- 国际纪念日：绿色
- 西方节日：紫色
- 周末：灰色
- 二十四节气：青色

在 iPhone 和 iPad 上，使用同一 Apple 账户并开启 iCloud 日历同步。若订阅日历没有自动出现，可在设备上通过「日历 → 添加日历 → 添加订阅日历」单独添加对应 URL。

**注意：** Apple 对订阅日历的 iCloud 同步行为可能因系统版本和添加入口而不同。若订阅时没有 iCloud 位置选项，不要假设它一定会跨设备同步；在每台设备分别订阅相同 URL 即可。订阅日历一般是只读的，颜色设置由各设备日历界面管理。

## 9. 已知边界

- 2026 年国务院安排已录入；未来年份只有在官方通知公布并人工核对后才会成为法定假期数据。
- 农历节日与节气依赖 `lunar-python` 库版本；升级依赖前应检查测试和样例日期。
- 本项目中的国际纪念日/西方节日是常见清单，不代表全球所有国家、宗教或地区的公共假日。
- 节气事件记录为全天日期事件，精确交节时刻不在当前 ICS 中展示。
- 周末日历只排除官方补班日，不会排除普通周末落在法定假期区间的情况；因此月视图可能同时看到周末和法定假期两个日历事件。
