# 接口文档（实测还原）

> 所有 ID / token 均为占位符。真实值请从自己的抓包里取。

Base: `https://wxms.cezone.cn`
学校代码: `{schoolNo}`，schoolId `{SCHOOL_ID}`

## 鉴权

每个请求带 `Authorization`：

```
ts   = 当前秒级时间戳
rnd  = 16 位随机字母数字
sign = md5("rndAgtFzYJpyKlRY" + 完整URL不含query + ts + rnd)
Authorization = base64( f"{ts}:{rnd}:{sign}:{token}" )
```

- 盐值 `rndAgtFzYJpyKlRY` 是写死在前端 JS 里的常量
- 时间戳过期 → 网关返回 `408`
- token 无效 → `401`（空 body，不是 JSON）

返回体是标准 REST JSON，分页格式：

```json
{"total": 51, "pageNum": 1, "pageSize": 10, "pages": 6, "list": [...], "isLastPage": false}
```

## 已验证可用的接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/activity/activity_cate/selectable?schoolId=` | 七大类活动分类 |
| GET | `/basic/class_info/selectable?schoolId=` | 全部班级（含 departmentId / majorId / studentNum） |
| GET | `/basic/school_year/current` | 当前学年 |
| GET | `/basic/term/current` | 当前学期 |
| GET | `/activity/activity/today_activity/list?schoolId=` | 今日活动 |
| POST | `/activity/activity/today_activity/page?schoolId=` | 今日活动（分页） |
| POST | `/activity/activity/page/for_sign/{userId}/class/{classId}` | **学生端活动列表**（核心） |
| POST | `/activity/activity/page/student_user/{userId}` | 我的活动 |
| GET | `/sc_basic/student_score/user/{userId}` | 学分明细（points / credit / honesty） |

### 学生端活动列表

```
POST /activity/activity/page/for_sign/{userId}/class/{classId}?page=1&rows=50
Content-Type: application/json

{}
```

- 请求体固定 `{}` 时返回全部状态；传 `{"progressState": 3}` 可只取待报名
- `rows` 在 query 里，**不是** `size`
- **`classId=0` 会丢掉「待报名」**，必须传真实班级 id

## 活动字段（真实样本，脱敏）

```json
{
  "id": "00000000000000000000000000000001",
  "name": "以诚应考，以信立身",
  "sponsor": "25级某某1班全体同学",
  "addr": "连江校区诚信楼205",
  "departmentName": "信息工程学院",
  "bigCateName": "诚信",
  "smallCateName": "诚信教育类班会、班级团日活动",
  "actBeginTime": "2026-12-13T11:00:00.000+0000",
  "actEndTime":   "2026-12-13T12:00:00.000+0000",
  "supBeginTime": "2026-12-12T11:00:00.000+0000",
  "supEndTime":   "2026-12-12T13:00:00.000+0000",
  "spmBeginTime": "2026-12-13T02:59:00.000+0000",
  "spmEndTime":   "2026-12-14T02:59:00.000+0000",
  "creTime":      "2026-12-09T02:32:14.000+0000",
  "progressState": 5,
  "signUpNum": 25,
  "signUpNumLimit": 55,
  "isNumLimit": 1,
  "activityLevel": {"name": "班级"}
}
```

- 时间都是 UTC（`+0000`），展示要转 `+08:00`
- `sup*` = 报名窗口，`spm*` = 补报名窗口，`creTime` = 发布时刻（监控用）
- `signUpNum` / `signUpNumLimit` 判断是否满员
- **没有 campus 字段**，校区只能从 `addr` 解析

### progressState 枚举

| 值 | 含义 |
|---|---|
| 1 | 待审核 |
| 3 | 待报名（报名未开始） |
| 4 | 报名中 |
| 5 | 待开展 |
| 6 | 进行中 |
| 7 | 已结束 |

## 其它线索

- `/activity/activity/page/staff_user` 是教师端，学生 token 调用返回 500
- 响应头 `Access-Control-Expose-Headers` 声明了 `x-verify-token`，但 200 响应里**从不出现**，无法用它续期
- 微信 JS-SDK 签名：`POST /basic/wechat/{appid}/signature?url=`