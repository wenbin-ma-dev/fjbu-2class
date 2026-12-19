<?php
/**
 * 复制成 config.php 后填真实值。
 * config.php 已在 .gitignore 中排除，不会被提交。
 */

return [
    // 抓包拿到的 token（32 位十六进制；粘贴整串 Authorization 也行，见 README）
    'token'    => 'REPLACE_WITH_TOKEN',

    // 学生 userId（活动列表接口路径里那段）
    'userId'   => 'REPLACE_WITH_USER_ID',

    'schoolId' => 'REPLACE_WITH_SCHOOL_ID',

    // 真实班级 id。留 '0' 会静默丢掉「待报名」活动
    'classId'  => '0',

    'timeout'  => 25,
];