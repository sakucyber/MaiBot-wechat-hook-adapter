# WeChat-Hook 适配器

基于 [WeChat-Hook](https://github.com/aixed/WeChat-Hook) 的 PC 微信消息网关适配器，将微信接入 MaiBot。

## 功能

- **双向消息网关**：自动转发 MaiBot 回复到微信，接收微信消息注入 MaiBot
- **LLM 可调用工具**：发送文本、图片、查询数据库、获取资料等
- **自动获取机器人信息**：启动时自动获取并缓存微信 ID 和昵称

## 前置条件

1. 安装 [WeChat-Hook](https://github.com/aixed/WeChat-Hook) 并注入到 PC 微信
2. 微信版本：`4.1.10.27`
3. WeChat-Hook HTTP 服务默认监听 `127.0.0.1:30001`

## 安装

将插件目录放入 MaiBot 的 `plugins/` 文件夹：

```
MaiBot/
└── plugins/
    └── com.wechat-hook-adapter/
        ├── _manifest.json
        ├── plugin.py
        ├── config.py
        ├── transport.py
        ├── config.toml
        └── README.md
```

## 配置

编辑 `config.toml`：

```toml
[plugin]
enabled = true                          # 启用适配器
config_version = "1.0.0"

[wechat_server]
host = "127.0.0.1"                      # WeChat-Hook 所在地址
port = 30001                            # WeChat-Hook HTTP 端口
action_timeout_sec = 10.0               # 接口超时（秒）
reconnect_delay_sec = 5.0               # 重试间隔（秒）

[robot]
robot_id = ""                           # 留空自动获取
robot_nickname = ""                     # 留空自动获取

[chat]
enable_chat_list_filter = false         # 是否过滤聊天来源
group_list_type = "whitelist"
group_list = []
private_list_type = "whitelist"
private_list = []
ban_user_id = []

[filters]
ignore_self_message = true              # 忽略自身消息
```

## 启用插件

1. 启动 MaiBot，观察日志中是否出现 `WeChat-Hook 适配器网关已就绪`
2. 在 WebUI 插件管理中确认插件出现并可启用

## LLM 可用工具

| 工具名 | 说明 |
|--------|------|
| `wechat_send_text` | 向指定微信用户或群发送文本消息 |
| `wechat_send_image` | 向指定微信用户或群发送图片 |
| `wechat_get_profile` | 获取当前登录微信的个人资料 |
| `wechat_query_db` | 查询微信进程内数据库（仅 SELECT） |
| `wechat_get_db_list` | 获取微信可用数据库列表 |
| `wechat_get_status` | 查询微信登录状态 |

## 测试

### 1. 静态检查

```bash
cd plugins/com.wechat-hook-adapter
python -c "import plugin; print('plugin.py 语法正确')"
```

### 2. 启动 MaiBot

观察日志输出：
- `WeChat-Hook 适配器网关已就绪` — 网关注册成功
- `已自动获取机器人微信 ID: wxid_xxx` — 自动获取资料成功

### 3. 命令行测试

在 MaiBot 中发送消息给微信联系人，观察是否成功转发。

### 4. 工具测试

让 LLM 主动调用 `wechat_get_status` 等工具，确认返回结果可读。

## 注意事项

- WeChat-Hook 仅支持 Windows 平台
- 仅支持微信版本 `4.1.10.27`
- 数据库查询仅支持 SELECT 语句
- 不要提交微信登录凭据或敏感数据到代码仓库

## 参考

- [WeChat-Hook](https://github.com/aixed/WeChat-Hook)
- [MaiBot 插件开发文档](https://docs.mai-mai.org/plugin/)
- [MaiBot 适配器开发指南](https://docs.mai-mai.org/develop/adapter-dev/)
