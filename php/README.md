# PHP 版接口客户端

把整套接口封装成一个 PHP 类，**无 composer 依赖**，只要 `php-curl` + `php-json`（PHP 7.4+）。

```php
require 'CezoneClient.php';

$client = new CezoneClient($token, $userId, $schoolId, $classId);

// 全部活动（自动翻页、按 id 去重）
$all = $client->allActivities();

// 只要待报名
$pending = $client->activityList(1, 50, 3);
```

## 文件

| 文件 | 说明 |
|---|---|
| `CezoneClient.php` | 客户端：签名、GET/POST、401/408 抛 `CezoneAuthException`、业务封装 |
| `Campus.php` | 校区判定：显式 → 楼宇表 → 学院表，带自学习 |
| `cli.php` | 命令行：自检、分类、班级、活动、校区归类、学分 |
| `config.example.php` | 配置模板，复制成 `config.php` 后填 |

## 快速开始

```bash
cd php
cp config.example.php config.php     # 填 token / userId / schoolId / classId

php cli.php selftest                 # 校验签名算法，不需要 token
php cli.php list --progress=3        # 待报名活动
php cli.php campus                   # 全部活动 + 校区统计
```

`selftest` 用一组已知的 `(时间戳, 随机串, URL, 签名)` 回算，输出两个 `PASS` 说明签名算法移植正确：

```
sign  期望 39e2cd0c8af1f5937bb1553c84a9a88a
sign  实际 39e2cd0c8af1f5937bb1553c84a9a88a  PASS
auth  PASS
```

## 签名算法

```php
$sign = md5('rndAgtFzYJpyKlRY' . explode('?', $fullUrl)[0] . $ts . $rnd);
$auth = base64_encode("{$ts}:{$rnd}:{$sign}:{$token}");
```

- 盐值 `rndAgtFzYJpyKlRY` 是前端硬编码常量
- 待签的 URL **不含 query**
- `$ts` 是秒级时间戳，太长会被网关判定过期（返回 `408`，不是 `401`）

## 两个必踩的坑

**① `classId` 传 0 会静默丢数据**

```
POST /activity/activity/page/for_sign/{userId}/class/{classId}
```

`classId=0` 返回 51 条，但**「待报名」全被过滤掉**——HTTP 200、字段齐全，只是少了关键的一类。

必须传真实班级 id（`php cli.php classes --kw=数据` 可以查）。

**② 分页参数叫 `rows`，不是 `size`**

```php
$client->activityList(1, 50);   // → ?page=1&rows=50
```

传 `size` 服务器会用默认值 10，且不报错。

## 异常处理

```php
try {
    $all = $client->allActivities();
} catch (CezoneAuthException $e) {
    // 401/408：token 失效，需要重新抓包
    echo "需要重新授权：status={$e->status}\n";
} catch (CezoneHttpException $e) {
    // 其它 HTTP 错误 / 网络错误
    echo "请求失败：{$e->getMessage()}\n";
}
```

## 接入 Web 后端

```php
// api.php
header('Content-Type: application/json; charset=utf-8');
require 'CezoneClient.php';
require 'Campus.php';

try {
    $client = CezoneClient::fromConfig(require 'config.php');
    $all = $client->allActivities();
    $maps = Campus::loadMaps(__DIR__ . '/campus_map.json');
    Campus::learn($all, $maps['building'], $maps['dept']);
    Campus::saveMaps(__DIR__ . '/campus_map.json', $maps);

    $out = [];
    foreach ($all as $a) {
        [$campuses] = Campus::resolve($a, $maps['building'], $maps['dept']);
        $out[] = [
            'name'     => $a['name'],
            'campus'   => $campuses,
            'addr'     => $a['addr'],
            'state'    => $a['progressState'],
            'signUp'   => $a['signUpNum'],
            'limit'    => $a['signUpNumLimit'],
            'begin'    => $a['supBeginTime'],
        ];
    }
    echo json_encode($out, JSON_UNESCAPED_UNICODE);
} catch (CezoneAuthException $e) {
    http_response_code(503);
    echo json_encode(['error' => 'token 失效，请重新抓包'], JSON_UNESCAPED_UNICODE);
}
```

## 与 Python 版的差异

- 无内置定时任务：用 crontab / 计划任务调用 `cli.php`，或写个常驻脚本循环
- 无推送：`notifier` 部分没移植，需要就接你现有的推送服务
- `campus_map.json` 由 `cli.php campus` 自动生成并自学习

## 环境要求

```
PHP >= 7.4
ext-curl
ext-json
ext-mbstring（可选，缺失时代码会自动降级为 substr/strpos）
```