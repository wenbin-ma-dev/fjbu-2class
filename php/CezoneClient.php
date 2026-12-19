<?php
/**
 * CezoneClient —— 第二课堂平台接口客户端（PHP 版）
 *
 * 与 Python 版 cezone.py 行为一致：
 *   sign = md5(SALT + 完整URL不含query + 时间戳 + 随机串)
 *   Authorization = base64("{ts}:{rnd}:{sign}:{token}")
 *
 * 依赖：php-curl、php-json（PHP 7.4+，无需 composer）
 */

declare(strict_types=1);

class CezoneAuthException extends RuntimeException
{
    /** @var int */
    public $status;
    /** @var string */
    public $path;

    public function __construct(int $status, string $path = '')
    {
        $this->status = $status;
        $this->path = $path;
        parent::__construct('授权失效 status=' . $status . ' path=' . $path);
    }
}

class CezoneHttpException extends RuntimeException
{
    /** @var int */
    public $status;
    /** @var string */
    public $body;

    public function __construct(int $status, string $body = '')
    {
        $this->status = $status;
        $this->body = $body;
        parent::__construct('请求失败 status=' . $status . ' body=' . (function_exists('mb_substr') ? mb_substr($body, 0, 200) : substr($body, 0, 200)));
    }
}

final class CezoneClient
{
    public const SALT = 'rndAgtFzYJpyKlRY';
    public const BASE = 'https://wxms.cezone.cn';
    public const UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
        . '(KHTML, like Gecko) Chrome/144.0.0.0 Safari/537.36 NetType/WIFI '
        . 'MicroMessenger/7.0.20.1781(0x6700143B) WindowsWechat(0x63090a13) '
        . 'UnifiedPCWindowsWechat(0xf254210b) XWEB/26318 Flue';

    /** @var string */
    private $token;
    /** @var string */
    private $userId;
    /** @var string */
    private $schoolId;
    /** @var string */
    private $classId;
    /** @var int */
    private $timeout;

    public function __construct(string $token, string $userId, string $schoolId = '', string $classId = '0', int $timeout = 25)
    {
        $this->token = $token;
        $this->userId = $userId;
        $this->schoolId = $schoolId;
        $this->classId = $classId;
        $this->timeout = $timeout;
    }

    /**
     * 从配置文件（config.php 返回数组）构造。
     */
    public static function fromConfig(array $cfg): self
    {
        foreach (['token', 'userId'] as $k) {
            if (empty($cfg[$k])) {
                throw new InvalidArgumentException("config 缺少 $k");
            }
        }
        return new self(
            (string) $cfg['token'],
            (string) $cfg['userId'],
            (string) ($cfg['schoolId'] ?? ''),
            (string) ($cfg['classId'] ?? '0'),
            (int) ($cfg['timeout'] ?? 25)
        );
    }

    public function tokenPrefix(): string
    {
        return substr($this->token, 0, 8);
    }

    public function userId(): string
    {
        return $this->userId;
    }

    public function schoolId(): string
    {
        return $this->schoolId;
    }

    public function classId(): string
    {
        return $this->classId;
    }

    // ---------------------------------------------------------------- 签名

    private function randomString(int $len = 16): string
    {
        $chars = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789';
        $max = strlen($chars) - 1;
        $out = '';
        for ($i = 0; $i < $len; $i++) {
            $out .= $chars[random_int(0, $max)];
        }
        return $out;
    }

    /**
     * 计算 sign（不含 query 的完整 URL）。
     */
    public static function sign(string $fullUrl, int $ts, string $rnd): string
    {
        $bare = explode('?', $fullUrl)[0];
        return md5(self::SALT . $bare . $ts . $rnd);
    }

    /**
     * 生成 Authorization 头。
     */
    public function authHeader(string $fullUrl, ?string $token = null): string
    {
        $ts = time();
        $rnd = $this->randomString(16);
        $sign = self::sign($fullUrl, $ts, $rnd);
        $raw = $ts . ':' . $rnd . ':' . $sign . ':' . ($token ?? $this->token);
        return base64_encode($raw);
    }

    // ---------------------------------------------------------------- 请求

    private function buildUrl(string $path, array $query = []): string
    {
        $url = self::BASE . $path;
        if ($query) {
            $url .= (strpos($url, '?') === false ? '?' : '&') . http_build_query($query);
        }
        return $url;
    }

    /**
     * @param  string     $method GET|POST
     * @param  string     $path   例 /activity/activity_cate/selectable
     * @param  array      $query  query 参数
     * @param  mixed|null $body   POST 请求体（数组会被 json_encode）
     * @return mixed      json_decode 后的结果
     */
    public function request(string $method, string $path, array $query = [], $body = null)
    {
        $url = $this->buildUrl($path, $query);

        $headers = [
            'Accept: application/json, text/plain, */*',
            'Accept-Language: zh-CN,zh;q=0.9',
            'Origin: https://wx.cezone.cn',
            'Referer: https://wx.cezone.cn/',
            'Authorization: ' . $this->authHeader($url),
        ];
        if ($body !== null) {
            $headers[] = 'Content-Type: application/json;charset=UTF-8';
        }

        $ch = curl_init($url);
        curl_setopt_array($ch, [
            CURLOPT_CUSTOMREQUEST  => strtoupper($method),
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_FOLLOWLOCATION => false,
            CURLOPT_ENCODING       => '',           // 自动接收 gzip/br
            CURLOPT_TIMEOUT        => $this->timeout,
            CURLOPT_CONNECTTIMEOUT => 10,
            CURLOPT_USERAGENT      => self::UA,
            CURLOPT_HTTPHEADER     => $headers,
        ]);
        if ($body !== null) {
            curl_setopt($ch, CURLOPT_POSTFIELDS, json_encode($body, JSON_UNESCAPED_UNICODE));
        }

        $raw = curl_exec($ch);
        if ($raw === false) {
            $err = curl_error($ch);
            curl_close($ch);
            throw new CezoneHttpException(0, 'curl error: ' . $err);
        }
        $status = (int) curl_getinfo($ch, CURLINFO_HTTP_CODE);
        curl_close($ch);

        if ($status === 401 || $status === 408) {
            throw new CezoneAuthException($status, $path);
        }
        if ($status < 200 || $status >= 300) {
            throw new CezoneHttpException($status, (string) $raw);
        }

        $data = json_decode((string) $raw, true);
        if ($data === null && trim((string) $raw) !== 'null') {
            throw new CezoneHttpException($status, 'JSON 解析失败: ' . substr((string) $raw, 0, 200));
        }
        return $data;
    }

    public function get(string $path, array $query = [])
    {
        return $this->request('GET', $path, $query);
    }

    public function post(string $path, array $query = [], $body = [])
    {
        return $this->request('POST', $path, $query, $body);
    }

    // ---------------------------------------------------------------- 业务封装

    /**
     * 分类（大爱/诚信/…）
     */
    public function activityCates(): array
    {
        return $this->get('/activity/activity_cate/selectable', ['schoolId' => $this->schoolId]) ?: [];
    }

    /**
     * 班级列表（含 departmentId / majorId / studentNum）
     */
    public function classes(): array
    {
        return $this->get('/basic/class_info/selectable', ['schoolId' => $this->schoolId]) ?: [];
    }

    public function schoolYearCurrent(): array
    {
        return $this->get('/basic/school_year/current', ['schoolId' => $this->schoolId]) ?: [];
    }

    public function termCurrent(): array
    {
        return $this->get('/basic/term/current', ['schoolId' => $this->schoolId]) ?: [];
    }

    /**
     * 学分明细
     */
    public function studentScore(): array
    {
        return $this->get('/sc_basic/student_score/user/' . $this->userId, ['schoolId' => $this->schoolId]) ?: [];
    }

    /**
     * 学生端活动列表。
     *
     * 注意：
     *  - classId=0 时接口会静默丢掉「待报名」的活动，务必传真实班级 id
     *  - rows 在 query 里，不是 size
     *  - $progress 传 null 表示不过滤；3=待报名 4=报名中 5=待开展 7=已结束
     */
    public function activityList(int $page = 1, int $rows = 50, ?int $progress = null, ?string $classId = null): array
    {
        $path = '/activity/activity/page/for_sign/' . $this->userId . '/class/' . ($classId ?? $this->classId);
        $body = $progress === null ? [] : ['progressState' => $progress];
        return $this->post($path, ['page' => $page, 'rows' => $rows], $body) ?: [];
    }

    /**
     * 拉取全部活动（自动翻页，按 id 去重）。
     *
     * @return array<string,array> id => activity
     */
    public function allActivities(int $pageSize = 50, int $maxPages = 10): array
    {
        $out = [];
        for ($page = 1; $page <= $maxPages; $page++) {
            $res = $this->activityList($page, $pageSize);
            $list = $res['list'] ?? [];
            if (!$list) {
                break;
            }
            foreach ($list as $a) {
                $out[$a['id']] = $a;
            }
            if (count($list) < $pageSize) {
                break;
            }
        }
        return $out;
    }

    /**
     * 按 progressState 过滤本地列表。
     */
    public static function filterByProgress(array $activities, int $progress): array
    {
        return array_values(array_filter($activities, static function ($a) use ($progress) {
            return (int) ($a['progressState'] ?? 0) === $progress;
        }));
    }
}