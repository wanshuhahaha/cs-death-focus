# CS 阵亡自动打开指定网页（默认示例：抖音）

一个基于 CS2 / CS:GO 官方 Game State Integration（GSI）的小插件：你在对局里阵亡的瞬间，自动打开（或切回）你配置的网页。默认配置以抖音为例，可以改成任意网址。

它不读取游戏内存、不改动游戏文件、不是外挂，只是让游戏把官方允许的实时状态（血量、是否在对局中）推给本机的一个小服务，因此不会触发 VAC 封号。

## 免责声明 / 合规说明

本项目仅供学习、研究与个人使用。

- 与 Valve、Counter-Strike 2、抖音 / 字节跳动均无任何关联，不构成任何官方背书。
- 本项目只使用 Valve 官方 Game State Integration（GSI）接口，不读取游戏内存、不注入代码、不修改游戏文件、不提供任何作弊功能。
- “抖音”只是 `config.json` 默认配置里的一个示例网址，可以改为任意网页；本项目不调用、不抓取、不绕过任何网站的接口或限制。
- 使用本项目可能受到 Steam 用户协议、游戏平台规则或所在地法律法规的约束，请自行确认并遵守。
- 因使用本项目产生的一切后果（包括但不限于账号问题、封禁、数据丢失、法律责任），由使用者自行承担，作者概不负责。

完整使用说明见 [使用手册.md](使用手册.md)。

## 文件说明

- `douyin_on_death.py`：主程序，本地监听 + 检测阵亡 + 打开抖音
- `gamestate_integration_douyin.cfg`：给 CS2 的 GSI 配置模板（实际文件由 `install.bat` 按 `config.json` 生成）
- `config.json`：端口、网址、冷却、窗口标题关键词都在这里改
- `install.bat` / `install.ps1`：按 `config.json` 生成 GSI 配置并复制到 CS2 目录
- `start.bat`：启动插件
- `test.bat` / `test.ps1`：模拟一次阵亡，验证“监听 + 打开/切回抖音”整条链路
- `manage.bat` / `manage.ps1`：查看并清理端口上残留的插件进程（多开或旧进程占用时用）
- `autostart.bat` / `autostart.ps1`：可选，添加开机自启
- `build.bat` / `开发与打包.md`：开发者用，打包成 exe 和分发的说明

## 安装（只需做一次）

1. 双击 `install.bat`。它会自动找到 Steam 和 CS2，按 `config.json` 里的端口生成 `gamestate_integration_douyin.cfg` 并复制进 `game\csgo\cfg`。
2. 完全退出 CS2，再重新启动游戏。游戏只有在启动时才会读取 GSI 配置，所以这一步必须重启。

## 使用

1. 双击 `start.bat`，看到“抖音监听已启动”后，保持这个黑色窗口开着。
2. 正常进游戏打。你阵亡的那一刻，浏览器会自动打开抖音。
3. 不想再让它开了，直接关掉那个窗口即可。

## 想改成打开别的网站

编辑 `config.json`：`port` 是插件监听的本地端口（改完要重新运行 `install.bat` 并重启 CS2），`url` 是打开的网址，`cooldown_seconds` 限制“重新打开浏览器”的最小间隔（秒，`0` 表示不限制，切回已有窗口不受影响），`focus_keyword` 用来识别“已经开着的窗口标题”，例如：

```json
{
  "port": 35577,
  "url": "https://www.bilibili.com/",
  "cooldown_seconds": 0,
  "focus_keyword": "哔哩哔哩",
  "switch_back_on_respawn": true,
  "pause_media_on_respawn": true
}
```

保存后重新运行 `start.bat` 生效。

## 开机自启（可选）

双击 `autostart.bat`，会在 Windows 启动文件夹里建一个快捷方式，开机后自动最小化启动插件。

不想自启了：按 `Win+R` 输入 `shell:startup` 回车，删掉里面的 `CS-Douyin.lnk` 即可。

## 测试

先双击 `start.bat` 把监听跑起来，再双击 `test.bat`，它会模拟一次“存活 -> 阵亡”，如果插件正常，就会真的打开（或切回）抖音。想只验证监听逻辑、不真的打开浏览器时，在命令行里运行：

```text
python douyin_on_death.py --dry-run
```

再双击 `test.bat`，窗口里出现“检测到阵亡”即说明配置生效。

## 日志

插件运行时会自动把关键事件（启动、收到游戏数据、检测到阵亡、打开/切回窗口、报错等）写入同目录下的 `log.txt`，并带时间戳。日志超过 2MB 会自动转成 `log.old.txt`。出问题时，把这个文件的内容发出来即可快速定位。

## 卸载

1. 删除 CS2 目录下 `game\csgo\cfg\gamestate_integration_douyin.cfg`。
2. 删除本文件夹；若添加过自启，再到 `shell:startup` 里删除 `CS-Douyin.lnk`。

## 常见问题

- 阵亡了但没打开抖音：确认先运行了 `start.bat` 且窗口没关。
- 重启游戏后没反应：确认 `install.bat` 复制成功，`game\csgo\cfg` 里有 `gamestate_integration_douyin.cfg`。
- 提示端口被占用：说明 35577 端口被别的程序用了。改 `config.json` 里的 `port` 为新数字，重新运行 `install.bat`，再完全重启 CS2 即可。
- 怀疑开了多个实例 / 有残留进程：双击 `manage.bat`，它会列出正在监听 35577 的进程（PID、启动时间、命令行），按提示输入 `y` 即可一键清理，然后再重新双击一次 `start.bat`。
