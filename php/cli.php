<?php
/**
 * 命令行入口。用法：
 *
 *   php cli.php selftest                     # 校验签名算法（不需要 token）
 *   php cli.php cate                         # 活动分类
 *   php cli.php classes                      # 班级列表
 *   php cli.php list                         # 全部活动
 *   php cli.php list --progress=3            # 只看待报名
 *   php cli.php campus                       # 全部活动 + 校区归类统计
 *   php cli.php score                        # 学分明细
 */

declare(strict_types=1);

require __DIR__ . '/CezoneClient.php';
require __DIR__ . '/Campus.php';

const CONFIG_FILE = __DIR__ . '/config.php';
const MAP_FILE = __DIR__ . '/campus_map.json';

$argv = $_SERVER['argv'];
$cmd = $argv[1] ?? 'help';

/** 解析 --key=value */
function opt(string $name, $default = null)
{
    global $argv;
    foreach ($argv as $a) {
        if (strpos($a, '--' . $name . '=') === 0) {
            return substr($a, strlen($name) + 3);
        }
    }
    return $default;
}


/** mbstring 不一定开启，这里做兜底 */
function cut(string $s, int $len): string
{
    return function_exists('mb_substr') ? mb_substr($s, 0, $len) : substr($s, 0, $len);
}

function has(string $hay, string $needle): bool
{
    return function_exists('mb_strpos')
        ? mb_strpos($hay, $needle) !== false
        : strpos($hay, $needle) !== false;
}

function client(): CezoneClient
{
    if (!is_file(CONFIG_FILE)) {
        fwrite(STDERR, "缺少 php/config.php，请先 cp config.example.php config.php 并填 token / userId\n");
        exit(2);
    }
    $cfg = require CONFIG_FILE;
    return CezoneClient::fromConfig((array) $cfg);
}

function stateName(int $p): string
{
    static $map = [1 => '待审核', 3 => '待报名', 4 => '报名中', 5 => '待开展', 6 => '进行中', 7 => '已结束'];
    return $map[$p] ?? ('状态' . $p);
}

function beijing(?string $iso): string
{
    if (!$iso) {
        return '-';
    }
    try {
        $dt = new DateTime($iso);
        $dt->setTimezone(new DateTimeZone('Asia/Shanghai'));
        return $dt->format('m-d H:i');
    } catch (Throwable $e) {
        return substr($iso, 5, 11);
    }
}

switch ($cmd) {
    // ------------------------------------------------------------ 签名自检
    case 'selftest':
        $ts = 1797099229;
        $rnd = 'P6yHmgtfH706TpnU';
        $url = 'https://wxms.cezone.cn/activity/activity_cate/selectable';
        $expect = '39e2cd0c8af1f5937bb1553c84a9a88a';
        $got = CezoneClient::sign($url, $ts, $rnd);
        $authExpect = 'MTc5NzA5OTIyOTpQNnlIbWd0Zkg3MDZUcG5VOjM5ZTJjZDBjOGFmMWY1OTM3YmIxNTUzYzg0YTlhODhhOmZhYmYwZmIyNWY1ZDQwOTNiZDE3MTQzYmU0OGMyOGFh';
        $authGot = base64_encode($ts . ':' . $rnd . ':' . $got . ':fabf0fb25f5d4093bd17143be48c28aa');

        printf("sign  期望 %s\n", $expect);
        printf("sign  实际 %s  %s\n", $got, $got === $expect ? 'PASS' : 'FAIL');
        printf("auth  %s\n", $authGot === $authExpect ? 'PASS' : 'FAIL (' . $authGot . ')');
        exit($got === $expect && $authGot === $authExpect ? 0 : 1);

    // ------------------------------------------------------------ 分类
    case 'cate':
        $list = client()->activityCates();
        foreach ($list as $c) {
            printf("%-34s %s\n", (string) ($c['name'] ?? ''), (string) ($c['id'] ?? ''));
        }
        printf("\n共 %d 条分类\n", count($list));
        break;

    // ------------------------------------------------------------ 班级
    case 'classes':
        $list = client()->classes();
        $kw = (string) opt('kw', '');
        $n = 0;
        foreach ($list as $c) {
            $name = (string) ($c['name'] ?? '');
            if ($kw !== '' && !has($name, $kw)) {
                continue;
            }
            printf("%-30s %-14s %3d人  %s\n", $name, (string) ($c['departmentName'] ?? ''), (int) ($c['studentNum'] ?? 0), (string) ($c['id'] ?? ''));
            if (++$n >= 30) {
                break;
            }
        }
        printf("\n共 %d 个班级（最多显示 30 个）\n", count($list));
        break;

    // ------------------------------------------------------------ 活动列表
    case 'list':
        $progress = opt('progress');
        $rows = (int) opt('rows', 50);
        $c = client();
        $res = $c->activityList(1, $rows, $progress === null ? null : (int) $progress);
        $list = $res['list'] ?? [];
        printf("total=%s  本页=%d\n\n", (string) ($res['total'] ?? '?'), count($list));
        foreach ($list as $a) {
            printf("[%s] %-40s %-22s 报名 %s → %s  %s/%s\n",
                stateName((int) ($a['progressState'] ?? 0)),
                cut((string) ($a['name'] ?? ''), 38),
                cut((string) ($a['addr'] ?? ''), 20),
                beijing($a['supBeginTime'] ?? null),
                beijing($a['supEndTime'] ?? null),
                (string) ($a['signUpNum'] ?? '-'),
                (string) ($a['signUpNumLimit'] ?? '-')
            );
        }
        break;

    // ------------------------------------------------------------ 校区归类
    case 'campus':
        $c = client();
        $all = $c->allActivities(50, 5);
        $maps = Campus::loadMaps(MAP_FILE);
        if (Campus::learn($all, $maps['building'], $maps['dept'])) {
            Campus::saveMaps(MAP_FILE, $maps);
            echo "映射表已更新\n";
        }

        $stat = [];
        $unknown = 0;
        foreach ($all as $a) {
            [$cs, $why] = Campus::resolve($a, $maps['building'], $maps['dept']);
            if (!$cs) {
                $unknown++;
                printf("[未标注] %-40s %s\n", cut((string) ($a['name'] ?? ''), 38), (string) ($a['addr'] ?? ''));
                continue;
            }
            foreach ($cs as $x) {
                $stat[$x] = ($stat[$x] ?? 0) + 1;
            }
        }
        printf("\n活动总数 %d，未标注 %d\n校区分布：%s\n", count($all), $unknown, json_encode($stat, JSON_UNESCAPED_UNICODE));
        break;

    // ------------------------------------------------------------ 学分
    case 'score':
        print_r(client()->studentScore());
        break;

    default:
        echo "用法：\n";
        echo "  php cli.php selftest           校验签名算法（无需 token）\n";
        echo "  php cli.php cate               活动分类\n";
        echo "  php cli.php classes [--kw=数据] 班级列表\n";
        echo "  php cli.php list [--progress=3] [--rows=50]\n";
        echo "  php cli.php campus             全部活动 + 校区归类\n";
        echo "  php cli.php score              学分明细\n";
}