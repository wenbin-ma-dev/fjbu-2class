# 第二课堂活动监控（cezone 平台）

一个跑在本机的校园「第二课堂」活动监控器：**活动一发布就推送**，按校区归类，支持定时播报。

给同学用的形态是微信群速报，给自用的形态是本地看板。

```
拉取 51 条 → 校区归类（连江 42 / 马尾 7 / 仓山 2）→ 新增入库 → 微信推送
```

![面板](docs/panel.png)

## 为什么值得看

这不是一个「调 API 存数据」的 CRUD 项目。真正的工作量在四件事上：

**1. 鉴权签名是前端算的，而且是混淆过的**

平台每个请求都带一个 `Authorization`，格式是 `base64(时间戳:随机串:签名:token)`。签名算法藏在 9MB 的 webpack chunk 里，被 jsjiami 混淆过（字符串数组 + RC4 解混淆）。

从 96 个 chunk 里定位到签名函数，还原出：

```python
sign = md5("rndAgtFzYJpyKlRY" + 完整URL + 时间戳 + 随机串)
```

拿真实抓包回算，字节级吻合。**之后就不必依赖固定抓包，可以自己签任意请求。**

**2. 同一个接口，参数错一个字段就静默少数据**

学生端活动列表：

```
POST /activity/activity/page/for_sign/{userId}/class/{classId}
```

`classId=0`（不限班级）返回 51 条，但**把「待报名」全部过滤掉了**——看起来正常，其实丢掉了最关键的一类。

换成真实班级 id，那两条"还没开抢"的活动才出现。这类"不报错、只少数据"的坑，只能靠和 App 页面对账才能发现。

**3. 校区信息不在结构体里，在地址字符串里**

接口没有 campus 字段，只有 `addr`（"连江校区诚信楼205"）。18 条里只有 8 条带校区名，其余是"诚信楼201""青春广场"。

处理方式是三层 + 自学习：

| 层 | 规则 | 例 |
|---|---|---|
| 1 | 地址含校区名 | 连江校区诚信楼205 → 连江 |
| 2 | 楼宇→校区映射（从第 1 层学来的） | 诚信楼201 → 连江 |
| 3 | 学院→校区映射（兜底） | 信息工程学院 → 连江 |

命中率从 44% 提到 96%，剩下的进"未标注"桶人工确认，确认一次写回映射表永久生效。多校区活动（"连江、马尾篮球场"）会同时出现在两个校区。

**4. token 只有约 15 小时，服务必须"会说话"**

会话 token 平均 15 小时失效。一个只在新增时推送的采集器，断掉时和"今天没活动"长得一模一样——**这是最危险的失败模式**。

做成了三层可观测性：

- **定时播报**（07:30 / 11:30 / 18:00）——不依赖有没有新活动，证明系统活着
- **到期预警**——token 用满 14 小时就提醒，不等它挂
- **失效告警**——401 立刻推，并按 30 分钟 → 2 小时 → 6 小时 → 24 小时退避，不刷屏
- **补发**——机器睡过去错过播报，醒来 4 小时内补一次，只补最新那条

## 架构

```
                    ┌──────────────┐
   每 60s 轮询 ────▶ │  cezone.py   │  签名 + 请求
                    └──────┬───────┘
                           ▼
                    ┌──────────────┐
                    │  monitor.py  │  去重 / 心跳 / 告警 / 定时
                    └──┬────────┬──┘
                       ▼        ▼
              ┌────────────┐  ┌──────────────┐
              │  store.py  │  │ campus.py    │  三层+自学习
              │  SQLite    │  └──────────────┘
              └─────┬──────┘
          ┌─────────┴─────────┐
          ▼                   ▼
   ┌────────────┐      ┌──────────────┐
   │ panel.py   │      │ push_text.py │ → notifier.py → PushPlus/Server酱/邮件
   │ 本地看板   │      │ 群消息生成   │
   └────────────┘      └──────────────┘
```

**零第三方依赖。** 全部用 Python 3.8 标准库（urllib / sqlite3 / http.server / ctypes），没有 pip install，拷到任何机器就能跑。

## 快速开始

```bash
# 1. 配置
cp config.example.json config.json
#    填 token / userId / schoolId（抓包方式见 docs/capture.md）

# 2. 先验一次
python set_token.py "<Authorization 整串>"    # 自动校验 + 写入 + 60 秒热加载

# 3. 采集一次
python monitor.py

# 4. 起面板
python panel.py        # http://127.0.0.1:8765

# 5. 常驻
python -u monitor.py --loop

# 6. 生成群消息（自动复制到剪贴板）
python push_text.py
```

Windows 下双击 `start.bat` 一把起完，`start_silent.vbs` 无窗口运行。

### PHP 版

只需要 `php-curl`，无 composer：

```bash
cd php
cp config.example.php config.php     # 填 token / userId / schoolId / classId
php cli.php selftest                 # 校验签名算法（不需要 token）
php cli.php list --progress=3        # 待报名活动
```

```php
require 'CezoneClient.php';
$client = new CezoneClient($token, $userId, $schoolId, $classId);
$pending = $client->activityList(1, 50, 3);   // 3 = 待报名
```

详见 [php/README.md](php/README.md)。

## 目录

| 文件 | 作用 |
|---|---|
| `cezone.py` | API 客户端：签名算法、GET/POST 封装、401/408 抛 `AuthError` |
| `monitor.py` | 采集器：轮询、去重、心跳、token 到期预警、定时播报、补发、单实例锁 |
| `campus.py` | 校区判定：显式 → 楼宇表 → 学院表，三层 + 自学习 |
| `store.py` | SQLite 存储、映射表持久化、元信息 |
| `panel.py` | 本地看板：四校区 Tab、状态筛选、名额、倒计时、一键复制链接 |
| `push_text.py` | 生成可直接转发到微信群的速报，已满员自动过滤 |
| `notifier.py` | 推送通道：PushPlus / Server酱 / SMTP / 本地响铃气泡 |
| `set_token.py` | 换 token：粘贴即校验、写入、热加载 |
| `probe.py` | 通用 SPA 接口取证：抓 chunk、抽端点、按关键词打分 |
| `docs/api.md` | 接口文档：签名、字段、状态枚举 |
| `docs/capture.md` | 如何抓一次 Authorization |
| `php/` | **PHP 版接口客户端**（无 composer 依赖），见 [php/README.md](php/README.md) |

## 面板

- 四校区 Tab（连江 / 马尾 / 鼓楼 / 仓山），活动可同时属于多个校区
- 状态筛选：待报名 / 报名中 / 待开展，已结束默认隐藏
- 名额进度、报名倒计时、24 小时内新增标 NEW
- 一键复制活动链接

## 已知限制

- **token 约 15 小时失效**，需要定期重新抓包。响应头里没有可续期的令牌，短期绕不过。
- **学生端列表按班级过滤**，`classId` 不对会漏掉"待报名"。
- 推送依赖 PushPlus（需实名）或 Server酱 / SMTP。
- 只做提醒，不代抢——代抢会触发风控。

## 说明

代码中的 token 均为已失效的样本；`config.json` 与数据库已被 `.gitignore` 排除，不含任何真实凭据。