# 抓一次 Authorization

## 为什么必须手工抓

平台登录是**微信网页授权**：公众号菜单 → OAuth `code` → 学校后端换 openId → 下发 token。

「学号 + 身份证后 6 位」只是**学籍绑定**，不是密码。所以没有微信会话时，所有接口统一 `401`，包括登录接口本身。

必须从微信内置浏览器里抓一次。

## 要抓到的东西

打开微信 → 学校第二课堂服务号 → 点菜单进入 → 进「活动」页，然后抓包，找发往 `wxms.cezone.cn` 的请求，复制：

1. 请求头里的 **`Authorization`**（一长串 base64）
2. 顺手带一条活动列表的响应 JSON（用于确认字段）

抓到后：

```bash
python set_token.py "<Authorization>"
```

脚本会解出时间戳、验证接口、写配置，采集器 60 秒内热加载，**不用重启**。

## 安卓（推荐，不用电脑）

1. 装 **Reqable** 或 HttpCanary
2. 按 App 指引装证书（Android 7+ 需要装成系统证书，Reqable 有一键指引）
3. 开始抓包 → 回微信走一遍上面的路径
4. 筛 `cezone`，点开请求 → 复制 `Authorization`

## iPhone

用 **Stream** 或 **Thor**，同样筛 `cezone`，导出请求。

## Windows + 手机

1. 电脑装 **Reqable**，开「手机代理」，记下 IP:端口
2. 手机 Wi-Fi 设代理指向电脑
3. 手机浏览器访问 `reqable.pro/ssl` 装证书
4. 回微信走一遍，电脑上看请求

## 鸿蒙

- HarmonyOS 4.x 及以下（能装 APK）→ 手机直接装 Reqable
- HarmonyOS NEXT（5.x，装不了 APK）→ 走电脑代理；若提示证书不受信任，说明系统只信任系统证书，只能用电脑端抓（Windows 微信 PC 版的服务号菜单同为内置浏览器，证书链走 Windows，最容易成功）

## token 会过期

实测寿命 9–16 小时不等，**不是固定值**。

`monitor.py` 会在用满 14 小时时推「到期预警」，失效时推「已断开」。收到就重新抓一次，30 秒的事。

> 重抓时务必**重新进入一次二课页面**再复制。直接复制旧页面上的 `Authorization` 会拿到同一个会话，寿命不会延长。