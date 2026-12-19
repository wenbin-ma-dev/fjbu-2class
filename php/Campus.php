<?php
/**
 * 校区解析（PHP 版），与 campus.py 同策略：
 *   1. 地址里显式写了校区名      → 直接命中（可能多个）
 *   2. 楼宇名命中学习到的映射表  → 例：诚信楼 → 连江
 *   3. 学院名命中学习到的映射表  → 兜底
 *   4. 都不中 → 空数组（进「未标注」桶，人工确认一次写回映射）
 */

declare(strict_types=1);

final class Campus
{
    public const CAMPUSES = ['连江', '马尾', '鼓楼', '仓山'];

    /** 人工确认过的楼宇映射，初始化映射表时写入 */
    public const BUILDING_SEED = [
        '青春礼堂' => '连江',
        '青春广场' => '连江',
    ];

    private const RE_BUILDING = '/([\x{4e00}-\x{9fa5}]{2,6}(?:楼|馆|场|厅|中心|广场|礼堂|教室))/u';

    /** 去掉校名前缀，避免「连江校区田径场」把「校区」当楼宇 */
    private static function stripCampus(string $text): string
    {
        $t = str_replace('福建商学院', '', $text);
        foreach (self::CAMPUSES as $c) {
            $t = str_replace($c . '校区', '', $t);
            $t = str_replace($c, '', $t);
        }
        return $t;
    }

    /**
     * 地址里显式出现的校区（可能多个，例：连江、马尾篮球场）
     *
     * @return string[]
     */
    public static function explicitCampuses(array $activity): array
    {
        $addr = (string) ($activity['addr'] ?? '');
        $hit = [];
        foreach (self::CAMPUSES as $c) {
            $pos = function_exists('mb_strpos') ? mb_strpos($addr, $c) : strpos($addr, $c);
            if ($pos !== false) {
                $hit[] = $c;
            }
        }
        return $hit;
    }

    public static function buildingOf(array $activity): ?string
    {
        $addr = self::stripCampus((string) ($activity['addr'] ?? ''));
        if (preg_match(self::RE_BUILDING, $addr, $m)) {
            return $m[1];
        }
        return null;
    }

    /**
     * @return array{0:string[],1:string} [校区列表, 依据]
     */
    public static function resolve(array $activity, array $buildingMap, array $deptMap): array
    {
        $cs = self::explicitCampuses($activity);
        if ($cs) {
            return [$cs, 'addr'];
        }

        $b = self::buildingOf($activity);
        if ($b !== null && isset($buildingMap[$b])) {
            return [[$buildingMap[$b]], '楼宇:' . $b];
        }

        $dept = (string) ($activity['departmentName'] ?? '');
        if ($dept !== '' && isset($deptMap[$dept])) {
            return [[$deptMap[$dept]], '学院:' . $dept];
        }

        return [[], '未标注'];
    }

    /**
     * 从带显式校区的样本里学习映射，返回是否有新知识。
     */
    public static function learn(array $activities, array &$buildingMap, array &$deptMap): bool
    {
        $changed = false;
        foreach ($activities as $a) {
            $cs = self::explicitCampuses($a);
            if (!$cs) {
                continue;
            }
            $b = self::buildingOf($a);
            if ($b !== null && ($buildingMap[$b] ?? null) !== $cs[0]) {
                $buildingMap[$b] = $cs[0];
                $changed = true;
            }
            $dept = (string) ($a['departmentName'] ?? '');
            if ($dept !== '' && count($cs) === 1 && ($deptMap[$dept] ?? null) !== $cs[0]) {
                $deptMap[$dept] = $cs[0];
                $changed = true;
            }
        }
        return $changed;
    }

    /**
     * 读映射表（JSON），不存在时用种子初始化。
     *
     * @return array{building:array<string,string>,dept:array<string,string>}
     */
    public static function loadMaps(string $file): array
    {
        $maps = ['building' => self::BUILDING_SEED, 'dept' => []];
        if (is_file($file)) {
            $raw = json_decode((string) file_get_contents($file), true);
            if (is_array($raw)) {
                $maps['building'] = array_merge($maps['building'], (array) ($raw['building'] ?? []));
                $maps['dept'] = (array) ($raw['dept'] ?? []);
            }
        }
        return $maps;
    }

    public static function saveMaps(string $file, array $maps): void
    {
        file_put_contents(
            $file,
            json_encode($maps, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT)
        );
    }
}